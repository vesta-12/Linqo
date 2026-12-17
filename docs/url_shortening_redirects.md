# URL shortening, retrieval and confirmed click publication

> B.2 scope record. Additional B.3 business endpoints are now documented in [Analytics and reports API](analytics_reports_api.md).

Owner: **Sofiya Serbina / vesta-12 (Student A)**. Implementation date: **December 10, 2026**, using the course calendar in Asia/Almaty. Codex assisted implementation, dependency resolution, tests, Docker verification and documentation. This record credits no work, approval or review to Students B/C.

## Authorization and exact contract reference

Sofiya explicitly confirmed in the B.1 completion/B.2 request that the team had agreed on the proposed contracts and authorized dependent API implementation. This is the user's confirmation, not a fabricated GitHub review, meeting or merge. The audited GitHub state of PRs [#1](https://github.com/vesta-12/Linqo/pull/1), [#2](https://github.com/vesta-12/Linqo/pull/2) and [#3](https://github.com/vesta-12/Linqo/pull/3) was OPEN and unmerged, with no reviews. Formal individual review evidence remains pending.

Contract source: `docs/foundation-contract-pr`, exact revision **5a995db64a124a10cfd1d22b7c571d5d1908ae12**, OpenAPI 1.0.0/message schema 1.0. Read without copying or changing the shared contracts:

```sh
git show 5a995db64a124a10cfd1d22b7c571d5d1908ae12:api/openapi.yaml
git show 5a995db64a124a10cfd1d22b7c571d5d1908ae12:api/messages.md
```

`tests/contracts/reference.json` records source SHA-256 values; the other three files are resolved test snapshots of Link, Error and click.recorded schemas. They do not replace the authoritative source or approve a new contract version.

The branch `feature/url-shortening-redirects` starts at verified API foundation **5a1a405ad673eeeff7ce96818172100c31f35f94**. Its PR targets `feature/core-api`, forming a stack over #3/#2. Shared README/tasks/integration files still live in the contract PR; this separate document avoids overwriting or duplicating them. The earlier B.0/B.1 documents retain historical results, with pointers to this current scope.

## Implemented API

| Method and path | Success | Behavior |
|---|---|---|
| POST /api/v1/links | 201 | Strict original_url request; atomic stored mapping; absolute metadata Location |
| GET /api/v1/links/{code} | 200 | Read shared stored mapping |
| GET /r/{code} | 302 | Read mapping, publish persistent click, wait for positive broker ACK, then return Location |

Link JSON has exactly `code`, `original_url`, `short_url`, `created_at`, `served_by`. PUBLIC_BASE_URL supplies short URLs and creation Location; inbound Host/forwarded headers never choose the public domain. Each process has its own immutable instance ID, also emitted as X-Served-By. Successful redirects send Cache-Control: no-store. The server does not retrieve, resolve or scan destination websites.

Codes contain exactly eight case-sensitive ASCII alphanumeric characters. `secrets.choice` generates them without an existence precheck. Insert is attempted at most five times; only an atomic _id collision permits another generated code. Exhaustion produces 503 DEPENDENCY_UNAVAILABLE rather than overwriting an existing link.

Malformed JSON produces 400 MALFORMED_JSON. Missing/extra/wrong-type fields, invalid URIs, malformed codes and the API's 8192-byte body limit produce 422 INVALID_REQUEST. Unknown valid codes produce 404 LINK_NOT_FOUND. Storage or publication failure/uncertainty produces 503 DEPENDENCY_UNAVAILABLE with Retry-After: 2. Unexpected errors return a generic 500 INTERNAL_ERROR. Error JSON always has `error: {code, message}` and `served_by`; diagnostics, input values and credentials are omitted. Unsupported paths/methods retain their framework status using the same sanitized error envelope. No analytics, report or public health/readiness endpoint is implemented in this phase.

The path converter deliberately captures malformed codes containing a decoded slash so validation rejects them. Future analytics/report subroutes must be registered ahead of this catch-all or the matcher must be narrowed with equivalent malformed-identifier coverage during B.3. Do not append those endpoints behind it without integration tests.

### URL validation and URI clarification

Validation accepts absolute HTTP/HTTPS URIs up to 2048 characters, requires a syntactically valid host and port 1–65535, and rejects userinfo, whitespace/control characters, bad percent escapes and unsupported schemes. RFC3986 syntax validation precedes hostname/port checks. Only scheme case is normalized. Host case, path dot segments, percent-escape case, query ordering and fragments remain as submitted. Loopback/private destinations are allowed because no server-side fetch occurs; this is a local educational shortener, not a public abuse-protected deployment.

The existing OpenAPI declares `format: uri` rather than `iri`. The implementation accepts ASCII URIs: international hosts must be supplied as punycode and non-ASCII path/query characters must be percent-encoded. It rejects raw Unicode IRIs instead of silently rewriting them. **Proposed clarification for a separate contract change/review:** explicitly describe this URI encoding rule, or agree on an IRI-to-URI conversion policy and update schemas/tests together. The shared contract has not been silently edited.

## Stateless persistence and Student B integration proposal

`LinkRepository` separates the three use cases from storage. The shipping factory creates `MongoLinkRepository`; missing URI configuration fails startup. No production in-memory fallback exists. The in-memory repository is confined to tests outside the image context.

Database defaults to `linqo`; collection defaults to `links`. The minimum link document proposal for Student B is:

```text
_id           string: the exact eight-character code; built-in unique _id index
original_url  string: immutable validated destination URI
created_at    BSON Date: immutable UTC timestamp with millisecond precision
```

Creation returns millisecond precision (formatted as UTC RFC3339 with trailing Z) because BSON Date persists milliseconds. This makes creation and subsequent reads identical, including after API restart. No API-side upsert or index/replica-set administrator is implemented. Student B must confirm a normal collection, simple/binary collation for case-sensitive identifiers, document compatibility, least-privilege credentials, durability settings and the final three-member deployment. Collection/schema/index changes require coordination; do not replace the _id constraint with an application existence check.

The real adapter uses PyMongo's async client, primary reads and majority writes with one-second client/server-selection/connect/socket/operation budgets. It disables driver retryReads/retryWrites to bound unexpected replay and latency; pool size is 20 per process. MongoDB's atomic insert rejects concurrent identical codes. A failed/uncertain database write is surfaced as 503; a client retry of create may produce another mapping because creation has no contract idempotency key. No cross-system transaction is claimed. Majority write availability and primary-election behavior must be tested against Student B's actual replica set; the standalone test proves neither elections nor CAP behavior.

## RabbitMQ producer and topology

A one-shot `python -m app.topology` initializer declares the existing contract without Management UI setup:

| Direct durable exchange | Durable classic queue | Binding keys |
|---|---|---|
| linqo.events.v1 | linqo.clicks.v1 | click.recorded |
| linqo.events.v1 | linqo.reports.v1 | report.requested |
| linqo.dead.v1 | linqo.dead.v1 | invalid, conflict, retry_exhausted |
| linqo.probes.v1 | linqo.probes.v1 | probe |

Declaring the report queue does not implement report production or a worker. Per contract, worker-side confirmed transfer to quarantine is future work; no automatic DLX/requeue/retry loop is invented here. Identical redeclaration is safe. Mismatched pre-existing declarations fail initialization rather than silently change topology.

Each redirect generates one UUIDv4 event_id and a UUIDv4 correlation_id. The exact envelope is `schema_version: "1.0"`, `event_type: "click.recorded"`, event_id, occurred_at, correlation_id, and `payload: {code, clicked_at}`. Both timestamps are equal UTC timestamps. The event carries no original URL, IP, user agent or request headers. AMQP content_type is application/json, delivery_mode is 2, message_id is event_id, and the AMQP correlation_id matches the envelope.

The publisher uses mandatory routing, publisher confirms and positive Basic.Ack verification. Returned/unroutable messages, NACK, missing confirmation, connection failures and the two-second publication budget all produce 503 with no Location. A redirect is not returned merely after a socket write. There is no wait for worker processing.

The simple implementation opens/closes a connection per redirect within bounded deadlines; a later request can reconnect after recovery. This is appropriate for the course load, with connection overhead as a known scaling limit. There is no automatic publication retry inside an operation. A missing confirmation may mean that a message already reached the broker: delivery is not exactly once, and 503 does not prove no message exists. Student B's transactional event_id deduplication remains mandatory. A new client request receives a new event_id; deduplication does not collapse separate redirect attempts.

Publisher guarantees follow the [RabbitMQ confirms/mandatory-routing documentation](https://www.rabbitmq.com/docs/confirms). The uniqueness mechanism follows [MongoDB's _id insertion constraint](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/insert/).

## Configuration and startup

Runtime: Python 3.12; retained FastAPI 0.166.0/Uvicorn 0.56.0/Pydantic 2.14.4/Starlette 1.10.0. Added exact direct dependencies: PyMongo 4.20.2, aio-pika 10.2.3, pamqp 6.0.0 and rfc3986-validator 0.1.1. Both lock files pin every resolved package with hashes. API image, RabbitMQ and nginx retain their B.0/B.1 version+digest pins. The MongoDB fixture is **mongo:8.0.40-noble@sha256:0383db8ebb6859be8b9e6bcfebb36b1e312cdcc12253fe2f66113d150d7dee00**; its manifest supports ARM64/AMD64, while only native ARM64 execution was verified.

| Variable | Purpose |
|---|---|
| LINQO_INSTANCE_ID | Nonsecret process identity; Compose sets api-1 / api-2 |
| LINQO_ENVIRONMENT | local / test / production |
| PUBLIC_BASE_URL | Absolute HTTP(S) public prefix; no query/fragment; default http://localhost:8080 |
| MONGODB_URI | Required real database connection URI; secret |
| MONGODB_DATABASE / MONGODB_LINKS_COLLECTION | Default linqo / links |
| RABBITMQ_URL | Required encoded AMQP URI; secret |
| LINQO_HTTP_PORT | Compose loopback entry port, default 8080 |
| LINQO_API_IMAGE | Local built image name, default linqo-api:local |

Settings use SecretStr and sanitize startup errors. Configuration is loaded when create_app runs, without global cache or implicit .env parsing. URL-encode URI credentials/vhost. Never print the env file or put passwords in CLI arguments. Actual URI values are supplied only through ignored local env files; `.env.api.example` has intentionally blank required URIs.

Production-intended integration, **after Student B supplies a reachable three-member MongoDB deployment on linqo_internal**, uses the existing broker credentials helper and a private API env file:

```sh
python3 scripts/init_local_env.py
umask 077
cp .env.api.example .env.api
# Edit .env.api locally: set actual MONGODB_URI and RABBITMQ_URL.
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml up --build -d --wait
# Inspect actual process state; this does not prove dependency readiness.
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml ps --all
# Shutdown preserves broker data. Do not use --volumes for normal shared development.
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml down
```

Do not overwrite an existing .env.api when preparing a different environment. The helper already refuses to overwrite .env. No real local credential files were committed or required for the isolated test run.

Base docker-compose.broker.yml remains broker-only. docker-compose.api.yml adds real api-1/api-2, the one-shot topology initializer and nginx; it has no fake production database. The shared linqo_internal network is reused, API ports are not published, the proxy binds loopback only. Compose API health checks are TCP process checks, explicitly **not dependency readiness**. Student C's checks/independent monitoring remain pending. Student B should provide an overlay in the same Compose project/network and adjust Mongo dependency startup coordination; no fixed external network name is imposed on unrelated projects.

Nginx retains round robin, Docker DNS refresh, one-second connection/five-second send/six-second read timeouts and `proxy_next_upstream off` for every method. Disabling replay protects both POST and side-effecting redirect GETs; a newly failed upstream can cause a transient 502/504. No zero-error failover or final F6 completion is claimed. Gateway errors and the proxy's oversized-body rejection can be generated before the API and are not API JSON responses.

Access logs now allow only time/method/status/duration; per-request upstream error logs are suppressed at crit to avoid raw request-target leakage. This reduces proxy diagnostic detail; use safe metrics/status checks, not URL-bearing logs. The API retains its allowlisted JSON logger, disables Uvicorn access logs and never emits exception text/tracebacks or sensitive request values. Containers keep nonroot execution, read-only filesystems, tmpfs, dropped capabilities and no-new-privileges. This local setup has no public TLS/authentication/abuse controls and should remain local.

## Reproducible verification

Install only in a local virtual environment, using Python 3.12:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python -m pip --no-cache-dir check
.venv/bin/python -m pytest tests/api -q
.venv/bin/python -m pytest tests/integration -q
.venv/bin/python -m pytest -q --junitxml=logs/api/pytest-all-b2.xml
```

Integration tests automatically build a fresh image and run base + API + docker-compose.integration.yml in a unique Compose project. They generate a temporary mode-0600 env file, random credentials and loopback ports; clear inherited overrides; use a separate standalone authenticated MongoDB volume; start real RabbitMQ/topology/two APIs/nginx; record HTTP responses/events/commands; and remove only their own containers/networks/volumes in teardown. No development queue/data is consumed. This requires running Docker Engine/Compose, about 4 GiB Docker memory and cached or downloadable pinned images. The test overlay is not part of the final MongoDB architecture.

Test dependencies add pika 1.3.2, jsonschema 4.26.0, PyYAML 6.0.4 and RFC format checkers, hash-locked with the runtime. Unit tests use explicit in-memory test doubles; integration tests use real adapters. Both schema snapshots and actual consumed messages are checked. Container verification additionally checks nonroot/read-only execution, independent identities, safe logs, graceful SIGTERM and invalid configuration. Its isolated process checks use explicitly unreachable loopback dependency URIs, not an in-memory repository or a claim of working data dependencies.

Actual final results and the demonstration are listed in [B.2 verification results](b2_verification.md). That file distinguishes pytest, real infrastructure tests and script checks, and retains the initial failure record.

## Student A task and integration record

This is a solo Student A implementation/integration activity with Codex assistance; no joint team meeting or integration is reconstructed. A02's user-confirmed agreement and pending formal review status are distinguished above. No B/C task or review is marked complete.

| Task reference | Actual delivered result | Remaining work |
|---|---|---|
| A03 | Compatible pinned Mongo/AMQP/URI dependencies and real image | Review and final clean-clone verification |
| A04 | URL create/retrieve, strict validation, bounded collision handling, real adapter | B02 final shared schema/replica-set integration confirmation |
| A05 | Durable full topology and confirmed click producer | Report producer remains A07/B.3 |
| A06 | Confirmed redirect with 404/422/503 behaviors | Final team integration/review |
| A08 | PUBLIC_BASE_URL, identity and timeout configuration | API public liveness/readiness and C integration |
| A09/A12 | Both real API identities through nginx and shared persistent links | C-owned final F6 experiments |
| A10 | Runnable API integration overlay and isolated test fixture | B/C production components and complete-stack startup |
| A11 | URL/create/retrieve/redirect unit, boundary, negative and real integration coverage | Analytics/report cases remain B.3 |
| A13/A14 | No review activity credited | Two substantive reviews of other students' real PRs |
| A15 | Actual solo API/Mongo fixture/broker/nginx integration | Joint integration with real B/C components |

Integration entry, December 10: Sofiya's API code integrated with isolated MongoDB, RabbitMQ and real nginx/API containers. The first real run exposed BSON timestamp precision loss; creation now uses persisted millisecond precision and repeated persistence verification checks equality. A dependency import used the wrong module for Basic.Ack and was corrected to the pinned pamqp API before final validation. FastAPI's current included-router representation required updating the obsolete route-inspection assertion to compare public OpenAPI paths/methods; unrelated factory/privacy/lifecycle coverage remains. See evidence for executed tests and outcomes. No database atomicity or broker delivery guarantee was weakened to obtain a pass.

## Remaining team integration

Student B owns replica-set deployment, data administration/aggregates, idempotent worker, acknowledgments/retry/quarantine, MinIO and the actual report function. Student C owns independent monitoring, dependency readiness coordination, CI/packaging gates, integration expansion and final API/primary failure experiments. Student A has not implemented those independent areas. More than eight local tests exist, but no GitHub CI/merge protection result is implied.

Analytics/report endpoints, report idempotency and pending-job reconciliation are B.3 and not started. Real three-node failover, clean-clone full-system startup, report function/storage, monitoring, team reviews and release remain pending. Retarget the stacked PR only when prerequisites merge, using real review without force-push. User authorization is required before B.3.
