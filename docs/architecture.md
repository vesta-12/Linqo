# Linqo architecture

Integrated local deployment, December 16, 2026. [OpenAPI 1.1.0](../api/openapi.yaml), [message policy 1.1 and wire version 1.0](../api/messages.md), [monitoring 1.0.0](../api/monitoring.yaml). [Delivery policy agreement](team_contract.md#agreement-register) was confirmed on December 17. See [release evidence](release_readiness.md).

## Component diagram

```mermaid
flowchart LR
    U[User] --> N[nginx — A]
    N --> UI[React frontend]
    N -->|status| M
    N --> A1[API instance 1 — A]
    N --> A2[API instance 2 — A]
    A1 --> Q[RabbitMQ — A]
    A2 --> Q
    A1 --> RS[MongoDB replica set — B]
    A2 --> RS
    Q --> W[Analytics and report worker — B]
    W --> RS
    W --> F[Local report function — B]
    F --> O[MinIO — B]
    A1 --> O
    A2 --> O
    M[Independent monitoring — C] -. probes .-> A1
    M -. probes .-> A2
    M -. probes .-> Q
    M -. probes .-> RS
    M -. probes .-> W
    M -. probes .-> F
    M -. probes .-> O
    M -. probes .-> N
    P[Prometheus] -. scrapes .-> M
    P -. scrapes .-> Q
    G[Grafana] --> P
    SRC[GitHub push or PR] --> CI[Five test jobs]
    CI --> Gate[All tests passed]
    Gate -->|push only| Images[Five image artifacts in one archive]
```

## Data flow

```mermaid
flowchart TD
    Create[POST link] --> Mapping[Majority-durable mapping]
    Redirect[GET short URL] --> Lookup[Primary mapping lookup]
    Lookup --> Publish[Confirmed click publication]
    Publish --> Browser[302 to destination]
    Publish --> Consume[Worker consumes event]
    Consume --> TX[Transaction: dedup + total + UTC day]
    TX --> Analytics[Snapshot-consistent analytics read]
    Report[POST report + Idempotency-Key] --> Job[Durable job + original message]
    Job --> Accepted[Confirm publication then 202]
    Accepted --> Claim[Worker claims fenced lease]
    Analytics --> Snapshot[Frozen report snapshot]
    Claim --> Snapshot
    Snapshot --> Invoke[Function event]
    Invoke --> Object[Deterministic CSV in MinIO]
    Object --> Complete[Majority-durable completed job]
    Complete --> Download[API streams completed CSV]
```

## Click sequence

```mermaid
sequenceDiagram
    participant U as User
    participant A as API via nginx
    participant D as MongoDB replica set
    participant Q as RabbitMQ
    participant W as Worker
    U->>A: GET /r/{code}
    A->>D: Read mapping from primary
    D-->>A: Destination
    A->>Q: Persistent mandatory click.recorded
    alt routed and confirmed
        Q-->>A: Publisher confirm
        A-->>U: 302 + Location + X-Served-By
        Q->>W: At-least-once delivery
        W->>D: Transaction: unique event + counters
        D-->>W: Majority commit or existing identical event
        W->>Q: ACK after durable effect
    else unavailable or unknown publication outcome
        A-->>U: 503; no Location
    end
```

## Report sequence

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant D as MongoDB
    participant Q as RabbitMQ
    participant W as Worker and reconciler
    participant F as Local function
    participant O as MinIO
    U->>A: POST report + Idempotency-Key
    A->>D: Create/reuse durable job and original event
    A->>Q: Publish stable report.requested
    Q-->>A: Confirm
    A->>D: Record acceptance without resetting lifecycle
    A-->>U: 202 + job_id + status URL
    Q->>W: Deliver job
    W->>D: Claim lease; save immutable analytics snapshot
    W->>F: POST /invoke with frozen snapshot/hash
    F->>O: PUT reports/{job_id}.csv
    O-->>F: Stored
    F-->>W: Key, size, checksums
    W->>O: Read and verify object bytes
    W->>D: Fenced majority completed update
    W->>Q: ACK
    U->>A: GET status then download
    A->>D: Read completed job
    A->>O: Read private object
    A-->>U: CSV + X-Served-By
    Note over D,Q: No cross-system transaction; pending-job reconciliation repairs publication gaps
```

## Runtime and data ownership

The [default Compose file](../docker-compose.yml) includes the broker, API, storage, worker, report, frontend and monitoring fragments as one model. Both ignored environment files supply interpolation. Four one-shot jobs establish the authenticated replica and users (`mongo-init`), private bucket and policies (`minio-init`), indexes (`api-indexes`) and exchanges/bindings (`rabbitmq-topology`). The API waits for those results. nginx waits for the two APIs and static frontend. A listening socket alone is insufficient for application readiness. Monitoring waits for initializers but can start while observed services are unavailable. Five named volumes preserve core data.

| Boundary | Actual implementation | Owner |
|---|---|---|
| Browser → nginx | React/TypeScript workspace, same-origin static assets, `nginx/nginx.frontend.conf` for the complete system | A |
| Gateway → API | Two stateless FastAPI processes. Dynamic DNS, round robin, three-second passive exclusion after failure, `proxy_next_upstream off`. JSON has `served_by` and application responses carry `X-Served-By`. Gateway-generated errors may lack both. | A |
| API → transport | Durable direct `linqo.events.v1`, persistent mandatory routing with confirms to `linqo.clicks.v1` and `linqo.reports.v1`. Dedicated dead-letter and probe paths. | A |
| State | Authenticated `linqo-rs`, three voting data members, primary reads, majority commits. API owns link and initial job writes. Worker owns aggregates and progress. | B with A adapters |
| Consumers | One private worker process with independent click and report consumers, separate connections, reconciliation and a health endpoint. Prefetch 10 and 1 respectively. | B |
| Function | [Handler](../services/report_generator/handler.py) and private HTTP adapter at `report-generator:8080/invoke`. Only the generator has runtime object write rights. API and worker verify saved objects through read-only access. | B |
| Operations | Independent monitoring, optional Prometheus/Grafana, failure harness and CI gates | C |

## Request and consistency choices

- A valid HTTP(S) destination is stored without fetching it. The API issues case-sensitive eight-character codes. A unique MongoDB key arbitrates collisions. JSON syntax errors return 400, semantic errors 422, absent resources 404 and report conflicts 409. Collections use cursor pagination.
- An HTTP redirect waits for routing confirmation but does not wait for analytics. A failed or uncertain confirm yields 503. A timeout can still mean a delivered click. Another HTTP request is a new click. nginx never automatically replays a side-effecting redirect or a POST.
- Each click transaction inserts a unique `processed_clicks` marker and updates `link_totals` and UTC `daily_counts` together. An identical redelivery is harmless. Conflicting identities go to confirmed quarantine. Reads use a coherent snapshot but can lag behind redirects. The consumer retries three times per delivery including the first attempt, with 1/2 s waits when storage is writable. Losing the primary causes a reconnect without an ACK.
- Reports use a UUIDv4 `Idempotency-Key` as job ID. A conflicting fingerprint returns 409. The API saves the original event before publishing. A 202 receipt means accepted, and a 503 can leave a durable job. A client reuses the same key. Every reconciliation pass can recover expired claims and republish old pending envelopes. Confirmed republication has a five-minute cooldown. Publication and MongoDB writes have no common transaction.
- Reports acquire a 60 s fenced lease renewed every 20 s. A frozen snapshot survives a crash. Six attempts per claim have waits of 1, 5, 15, 30 and 60 s. The generator conditionally creates `reports/{job_id}.csv`, verifies a prior object on replay and rejects conflicting content. The worker verifies output metadata, bytes and SHA-256 before a fenced majority completion. Only completed objects can be downloaded.
- ACK follows durable processing, a durable permanent report failure or confirmed quarantine as applicable. Exhaustion requires a durable failure for a valid report plus confirmed DLQ transfer. A crash after transfer can duplicate the dead letter. See [message policy 1.1](../api/messages.md) for exact retry scope and wire version 1.0.

## Monitoring and CI

The System page requests `/api/v1/status` every five seconds. Each independent probe has a one-second budget. Observations older than 15 seconds become unknown. Monitor readiness asks whether every observation is fresh, even when a component is down. API readiness instead tests MongoDB and a RabbitMQ round trip. API liveness is dependency-free. The worker reports both consumer flags and MongoDB. The service probes the function, private bucket, queue depths, MongoDB member roles and majority writes, and checks nginx routes to the API and UI. If monitoring is unavailable, the UI falls back to current gateway/API probes and marks unobserved components unknown.

Prometheus optionally scrapes monitoring and RabbitMQ. Grafana provides a loopback viewer. History is bounded and neither service gates normal startup. [CI](ci.md) runs five test jobs on branch pushes and PRs. Their aggregate gates push-only packaging of five images. Protection of main is a separate repository control.

## Failure analysis and CAP

A process crash is a fail-stop test. A partition would leave processes alive but unable to communicate. In a three-member replica set two votes can elect a primary and satisfy majority writes. Elections can briefly stop writes. Without a majority the system sacrifices write availability to avoid acknowledging divergent majority histories. This says nothing about linearizability of every read, synchronous analytics or exactly-once transport. An API failure is handled at the proxy, independently of database consensus. See [measured results](release_readiness.md) and [earlier timelines](failure_experiments.md).

## Boundaries and scaling

- The application trusts the local operator. Only loopback HTTP, the broker console and optional Grafana are published. Secrets come from private files and remain visible to Docker administrators. API and worker MongoDB users have broader database privileges than a collection-level policy. The monitor uses a restricted probe user. RabbitMQ uses shared application credentials. Avoid publishing container environments, request bodies or full logs.
- Client URLs are untrusted. There is no public safety screening, authentication, rate limit or TLS. Request and storage deadlines, strict identifiers, bounded message sizes and fixed object paths limit work. Report snapshots are bounded to 10,000 days and CSV verification to 4 MiB.
- One machine, one broker and one object-store node limit failure independence. Local HTTP function emulation provides an event interface without managed scaling. If load grows, measure queue depth and latency first. Add stateless APIs and consumers while preserving unique markers and leases. Partition hot aggregates only with new transaction tests. For stronger availability, separate failure domains, replicate the broker and object store, and test restores. Deduplication records and reports need an explicit retention policy before unbounded use.

## Requirements

| Requirement | Primary path |
|---|---|
| F1 / F2 | REST, confirmed messages, durable jobs, separate worker |
| F3 / F4 | Default Compose, automatic setup, three-member database, MinIO |
| F5 / F6 | Two replicas, nginx and controlled failure timelines |
| F7 / F8 | Invoked generator and gated CI artifacts |
| F9 / F10 | Validation, secret boundaries, project and team records |
| Three-person addition | Separate observer with liveness, readiness and dependency checks |

The [release matrix](release_readiness.md) lists each test, owner, evidence and open gate. The [original design](https://github.com/vesta-12/Linqo/blob/5a995db/docs/architecture.md) remains in history.
