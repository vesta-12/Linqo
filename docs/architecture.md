# Proposed architecture — Linqo

Version 0.1, December 10, 2026. **This is the design written before implementation.** For what was built and checked, see the [README](../README.md), [monitoring](monitoring.md), [failure experiments](failure_experiments.md) and [review](adversarial_review.md). Public contract: [OpenAPI 1.0.0](../api/openapi.yaml). Broker/function contract: [messages 1.0](../api/messages.md). The latter is authoritative for field names, retries, leases and idempotency. Local cloud-equivalent variant; no Kubernetes, Kafka, authentication platform or paid cloud service.

## Component diagram

```mermaid
flowchart LR
    U[User] --> N[nginx — A]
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
    CI[GitHub Actions — C] -. tests then packaging .-> SRC[Reviewed repository]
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
    W->>D: Fenced majority completed update
    W->>Q: ACK
    U->>A: GET status then download
    A->>D: Read completed job
    A->>O: Read private object
    A-->>U: CSV + X-Served-By
    Note over D,Q: No cross-system transaction; pending-job reconciliation repairs publication gaps
```

## Responsibilities and orchestration

A owns stateless API instances, producer/broker integration, nginx and the shared Compose orchestration. B owns actual worker/data/function/MinIO implementations and their Dockerfiles; C owns independent monitoring and CI/reliability implementation. [Team contract](team_contract.md) assigns shared files; [tasks](tasks.md) assigns all implementation/tests/docs. Each service has its own Dockerfile in the final repository. No runtime files are created in Part A.

`docker compose up` must perform builds, database replica initialization, idempotent indexes/queues/bucket initialization and dependency-aware startup without manual shell setup. Readiness, not only container start order, controls usability. Persist MongoDB, RabbitMQ and MinIO data in named volumes; the API/worker/function keep no durable state in container filesystems. Temporary CSV buffers are ephemeral. Never require host Python packages for the container demo.

## API and nginx

Two API instances share external state and expose a configured instance ID in every application JSON response (`served_by`), plus `X-Served-By` for redirects/CSV (also on JSON). Use nginx round-robin; demonstrate with repeated nonredirect metadata requests. Plan passive detection of an unavailable upstream and bounded connection timeouts. Do not blindly replay a submitted POST or a redirect GET after an ambiguous upstream result: redirects have click side effects, and link creation is not idempotent. A new public link request may intentionally create another code for the same destination.

Public endpoints and errors are fully specified in OpenAPI. Invalid JSON is 400; syntactically parseable requests with invalid fields/IDs/headers are 422. Unrecognized valid IDs are 404; idempotency conflicts/not-ready or failed downloads are 409; required dependency failure/uncertainty is 503. Framework default error bodies must be adapted. The reverse proxy may produce a transport-level error (for example 413/502) before an API instance is reached; it must not invent an API served_by value. Bound application bodies to 8 KiB and the overall API request to five seconds; nginx's proposed upstream response allowance is six seconds. These are design budgets, not measured latency.

Generate short codes with cryptographic randomness and a MongoDB uniqueness constraint. Validate absolute HTTP(S) URLs/host/port and reject credentials, control characters and invalid escapes. Do not fetch destination URLs. Compose renders the OpenAPI public server and all generated URLs from PUBLIC_BASE_URL. Redirects use no-store caching. MongoDB and RabbitMQ are required on redirect; publisher confirmations trade redirect availability/latency for visibility of publication failure. An uncertain confirm/HTTP response can still yield a click and a retry can create another click; exactly-once HTTP click counting is not promised.

## Broker and worker

Durable direct v1 exchanges, separate click/report queues, persistent messages, mandatory routing and publisher confirms; see the exact topology in messages.md. One RabbitMQ node is a documented single point of failure. Analytics worker uses manual ACK only after durable completion. One worker service may run separate click/report consumers; keep AMQP heartbeats responsive during slow reports. No extra microservice is needed for reconciliation.

Three bounded processing attempts per delivery (six for reports), then explicit confirmed dead-letter transfer. A click is not dead-lettered while MongoDB has no writable primary: it stays in the queue; if that transfer or required report-state save fails, keep the original delivery. Reconnect/back off instead of a hot requeue loop. A crash can lead to more deliveries. Dead letters are evidence for investigation, not business success. A return to the queue after a committed click is safe because its deduplication record and counters were committed together.

## MongoDB replica set and data design

Three data-bearing voting members (`mongo1`, `mongo2`, `mongo3` proposed), no arbiter, one replica set (`linqo-rs` proposed), persistent volumes, private authenticated access. Every client URI lists all members and replicaSet; reconnect through the driver, never pin a host as permanent primary. Exact server image/driver pins are pending compatibility and platform checks. B owns initialization, shared key/credentials outside Git and schema/index bootstrapping.

| Collection | Key/index | Writer and purpose |
|---|---|---|
| links | Unique `_id=code` | A inserts immutable destination/created_at; short-code collision is retried |
| processed_clicks | Unique `_id=event_id`; immutable payload/hash | B records deduplication in the same transaction as increments; no TTL in this prototype |
| link_totals | Unique `_id=code` | B increments total/last_processed_at |
| daily_counts | Unique compound `(code, date)` | B increments UTC daily aggregates |
| report_jobs | Unique `_id=job_id`, unique idempotency_key; index `(status, updated_at)` and lease expiry | A creates stable job/fingerprint/original event and acceptance marker; B claims/progresses/freezes snapshot/completes or fails with fencing |
| readiness_probes | Per-instance bounded sentinel document | Each service's majority-write readiness probe; do not mix with business analytics |

Use primary read preference, majority durable writes and bounded timeouts. Totals/daily counters and deduplication need a multi-document replica-set transaction; a unique deduplication insert alone would not make a later increment atomic. Read related analytics fields in one snapshot transaction; apply majority commit concern to writes. Handle duplicate keys, transaction retries and unknown commit results explicitly. A majority read is not a general claim of linearizability or zero staleness. The [MongoDB transaction documentation](https://www.mongodb.com/docs/manual/core/transactions/) supports this mechanism; runtime correctness still requires tests.

## Reports, function and MinIO

The API stores the report job before confirming its message; a crash between systems is repaired by a stable job ID, a unique request key, idempotent retries and worker reconciliation every ten seconds. Pending jobs older than 30 seconds and expired leases are recoverable. Keep original envelope/snapshot immutable. Fenced job transitions prevent a stale worker from recording completion. Function timeout is 20 seconds; lease is 60 seconds, renewed every 20 seconds. All are proposals for review.

The worker freezes a consistent analytics snapshot durably before an event-driven invocation. The stateless local function actually generates a deterministic CSV and writes the private MinIO object `reports/{job_id}.csv`. It does not read analytics or update the job; the worker verifies key/hash/object and records completion before ACK. Duplicate invocations reuse identical input/bytes/key; a timeout may have already written the object. API downloads stream only completed jobs and preserve CSV format with X-Served-By. MinIO single-node object storage with a volume is durable across normal container restarts, not replicated HA. Filesystem/object storage and MongoDB are not one transaction.

The function is a documented local educational emulation with a real event input and per-invocation stateless handler. It is not a claim of AWS Lambda deployment, autoscaling or measured cold starts. See the request/result schemas, byte-level CSV rules and failure behavior in messages.md.

## Independent monitoring — Student C

Plan one separate monitoring service, not a static page or hardcoded healthy endpoint. C owns its internal API contract and tests; final monitoring endpoint schemas require coordinated review before C implements them. Proposed private endpoints: GET /healthz, /readyz and /api/v1/status. Public API probe schemas are already included in OpenAPI; A implements its own probes to C's agreed observation requirements.

| Observed component | Real observation | Proposed readiness meaning |
|---|---|---|
| Each API, separately | Its /healthz and /readyz | Liveness ignores dependencies; core readiness requires a bounded majority-write MongoDB sentinel and isolated confirmed RabbitMQ routing check |
| nginx | Request via nginx and upstream identities | Can route a metadata/probe request to a ready API; probe does not create a business click |
| RabbitMQ | AMQP connection/topology/confirmed isolated probe | Broker and agreed routing are available; no business queues polluted |
| MongoDB | Driver topology, current primary, majority-write result | Majority-durable operations can complete; a mere ping is insufficient |
| Worker | Internal process probes and recent consumer/heartbeat observations | MongoDB and RabbitMQ usable; full report readiness additionally requires function/MinIO path; expose click/report degradation separately if C's reviewed contract supports it |
| Function | Internal process probes and MinIO/bucket access | Process alive independent of dependencies; ready only when configured object storage can be accessed |
| MinIO | S3-compatible bucket access and bounded startup write/read test | Bucket available; do not infer write permission from a plain TCP connection |

Propose polling every five seconds, one-second per-dependency timeouts, concurrent checks and stale/unknown after 15 seconds. Public API readiness caches at most two seconds. Record checked_at/status and sanitized errors, never credentials. Monitoring's own liveness is independent; its readiness means it can gather fresh observations, not that all observed services are healthy. Represent aggregate system degradation in its status response. Avoid circular probe dependencies and recursive /readyz calls. Observe both APIs individually so load balancing cannot mask one failed instance. C must test unavailable, timed-out, malformed and stale observations.

## Consistency, CAP and failure experiments

Links/jobs and processed click effects use majority durability. Analytics are **eventually consistent with accepted events** because the queue is asynchronous; one analytics/report snapshot is internally consistent. Under a partition without a MongoDB majority, majority writes prioritize consistency/durability over write availability. During primary election, writes are temporarily unavailable until a new primary is selected; primary-only reads can also fail. This describes the configured MongoDB path, not an oversimplified label for every component. See [MongoDB elections](https://www.mongodb.com/docs/manual/core/replica-set-elections/). No observed election duration is available.

| Experiment owned by C | Planned procedure | Required evidence and acceptance |
|---|---|---|
| Stop one API | Establish two served_by values, run repeated nonmutating requests through nginx, stop exactly one API, observe surviving instance, restart and observe readiness | Timestamped request/status/served_by timeline, bounded transient errors explained, no total sustained outage, recovery observations |
| Stop current MongoDB primary | Discover live primary immediately before stop, capture replica status and majority-acknowledged data, stop discovered member, observe election/API/worker/readiness, recover node and verify data | Actual primary identity, stop/election/recovery timestamps, 503/queue behavior, new primary, preserved acknowledged data, deduplication correctness and CAP explanation |

Do not hardcode mongo1 as the primary. Do not change election configuration simply to manufacture results. Keep logs under versioned logs/ with secrets removed; screenshots alone do not prove reproducibility. A supplies API/nginx diagnosis, B supplies data/election diagnosis, C owns the experiments/evidence and all participants record their personal actions. Failure logs are planned, not created in Part A.

## Security and limitations

No secrets in Git; .env, keys, virtual environments and IDE files are ignored, while future logs/presentation remain trackable. Use least-privilege local credentials, private networks and localhost exposure; do not publish broker/database/MinIO admin interfaces to all networks. Validate decoded identifiers, strict schemas, body sizes, HTTP(S) destinations and function inputs. Do not make server-side destination requests. No arbitrary storage paths. No authentication/rate limiting means this is a laptop demonstration and susceptible to enumeration/abuse if exposed publicly. No private browsing data is collected. Avoid CSV injection by generating rows only from validated IDs/timestamps/counts. Sanitize diagnostic logs.

Other limits: one laptop/shared failure domain, single broker and MinIO, no cross-store atomicity, unbounded eventual lag during outages, growing dedup history, a 10,000-day report bound, classic-queue durability without broker replication, possible extra click from a new HTTP retry, and no verified image/resource/latency budget. The six-day schedule and B's transaction/function scope are risks. No frontend, deletion, custom aliases, accounts, user tracking, Kubernetes or Kafka in the baseline.

For larger load: measure first; scale stateless APIs and consumer concurrency, partition click work by code while preserving deduplication, monitor queue age, optimize batched/transactional aggregates, add cache only with documented staleness, move to replicated broker/object storage and a real function platform, apply retention/replay rules and bounded reporting ranges, then shard data if measurements justify it. Future improvements do not count as implemented requirements.

## Planned test strategy

At least eight tests on **every push**, also on PRs; proposed baseline below has more than eight distinct behaviors, including API, worker, function and monitoring. C owns CI/integration tests; A/B own their component tests. Build/package jobs depend on successful tests. Once rules exist, the agreed test status must be required to merge; no branch rule or green run exists in Part A.

| Owner | Planned meaningful tests |
|---|---|
| A | Link 201/schema/served_by; malformed JSON 400; invalid scheme/host/code/UUID and boundaries 422; missing mapping 404; report 202/key replay/conflict; confirm failure 503 without redirect; two API identities |
| B | Duplicate event and concurrent duplicate increment once; crash before/after transaction commit; storage failure does not ACK; frozen-snapshot report retry; function valid CSV checksum/object; invalid function event; MinIO failure; majority durability/recovery |
| C | Healthy/down/timeout/stale monitoring; liveness independent of dependencies; readiness reflects real dependency failure; clean-start E2E report/CSV; API failover; MongoDB primary failure and recovery |

Contract validation checks do not count as eight implemented runtime tests. Live failure experiments and automated tests produce different evidence and both are required.

## Requirement traceability

Every row below is **PLANNED RUNTIME COVERAGE**; only the documentation/contracts have been prepared. Nothing in this matrix proves implementation or a successful experiment.

| Requirement | Planned component/behavior | Accountable owner(s) | Planned verification |
|---|---|---|---|
| F1 | Versioned OpenAPI plus queue/function contract; real three-person contract PR | A editorial; B/C agreement | Static validation, resolved reviews and actual approved PR before dependent code |
| F2 | RabbitMQ, separate worker, report acceptance 202/job_id | A producer/API; B worker | E2E 202 -> queued job -> CSV; client retry retains job |
| F3 | One-command dependency-aware docker compose up | A orchestration; B/C component definitions | Clean-clone timed startup and integration check |
| F4 | Three-node MongoDB replica set, majority durability, MinIO files | B; A clients | Replica state, transactional/durability tests and real object |
| F5 | Two APIs behind nginx; served_by/header | A | Repeated metadata responses show both instances |
| F6 | API and discovered MongoDB primary failures; CAP timeline | C experiments; A/B diagnosis | Versioned sanitized logs/timing/recovery and live reproduction |
| F7 | Worker invokes actual CSV function; object saved in shared scenario | B; A download API | Report snapshot/event/function/object/status/CSV verification |
| F8 | GitHub Actions each push/PR; >=8 tests; gated packaging; required merge check once configured | C | Actual workflow runs, failed-test gate and repository rules |
| F9 | Input/ID validation; environment/secrets; private paths/networks | A API/config; B data/function; C checks | Negative/boundary tests, secret review, least-privilege configuration |
| F10 | README, architecture, tasks, integration log, presentation, failure evidence | A documentation coordination; B own docs; C log/slides/evidence consolidation | Real complete files, links, rehearsed README and defense |
| Monitoring (three-person) | Independent service and real health/readiness/dependency observations | C; A/B expose component probes | Monitoring negative/timeout/stale tests and failure visibility |

## Decisions requiring real team agreement

Confirm B/C identities, role feasibility, all proposed versions/timeouts/limits, required global Idempotency-Key, publication-before-redirect availability trade-off, MongoDB transaction/deduplication design, pending-job reconciliation and leases, deterministic function contract, monitoring interface details and failure-test acceptance. Exact dependency/image versions, runner resources and clean-start duration remain unverified. Instructor access, a valid PR base and actual approvals are organizational blockers, not runtime features.
