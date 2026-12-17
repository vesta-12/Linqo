# Analytics and asynchronous reports API — Part B.3

Owner: **Sofiya Serbina / vesta-12 (Student A)**. Actual implementation and verification: **December 10, 2026** (Asia/Almaty course calendar). Codex assisted coding, test fixtures, Docker verification and documentation. No Student B/C implementation, review or meeting is credited.

## Repository and contracts

Branch `feature/analytics-reports-api` is stacked on verified B.2 `3b0ac308bcbc6e2d897eea2d20565ae4137d1366`, targeting `feature/url-shortening-redirects`. It preserves the original PyCharm checkout, main.py contents and exact staged/unstaged state. Formal reviews remain pending; Sofiya's explicit confirmation of team agreement authorizes implementation and is recorded separately from GitHub approvals/merges.

Authoritative contracts remain **5a995db64a124a10cfd1d22b7c571d5d1908ae12**, OpenAPI 1.0.0 and messages/function 1.0. They were read with git show; no contract files were silently changed. New tests use resolved source snapshots in tests/contracts. The missing B.2 PR was successfully created in this phase with one requested attempt: [PR #4](https://github.com/vesta-12/Linqo/pull/4), base feature/core-api. Earlier HTTP 500 records remain historical evidence; no merge/approval occurred.

## Implemented endpoints

| Method and path | Response / responsibility |
|---|---|
| GET /api/v1/links/{code}/analytics | 200 processed snapshot, 404 unknown link, 422 invalid code, 503 unavailable/incoherent data |
| POST /api/v1/links/{code}/reports | 202 durable acceptance receipt; required UUIDv4 Idempotency-Key and {format: csv}; 409 conflicting binding |
| GET /api/v1/reports/{job_id} | 200 exact pending/processing/completed/failed variant, 404 unknown job, 422 invalid UUID |
| GET /api/v1/reports/{job_id}/download | 200 text/csv attachment; 409 REPORT_NOT_READY or REPORT_FAILED; 503 missing/corrupt/unavailable storage |

The three B.2 create/retrieve/redirect endpoints remain intact, giving seven business paths. Specific analytics/report/download routes precede the validated catch-alls; malformed decoded slash identifiers still fail validation. JSON responses include served_by; X-Served-By is preserved for JSON/file responses. PUBLIC_BASE_URL chooses public status/download URLs, never an inbound Host or storage endpoint.

Existing error conventions remain: malformed JSON 400 MALFORMED_JSON; invalid fields/identifiers/header/media 422 INVALID_REQUEST; 404 LINK_NOT_FOUND/REPORT_NOT_FOUND; 409 IDEMPOTENCY_CONFLICT/REPORT_NOT_READY/REPORT_FAILED; 503 DEPENDENCY_UNAVAILABLE; generic 500 INTERNAL_ERROR. No dependency diagnostics/credentials/input echo are returned. Proxy-generated errors can occur before the API, as documented in B.2.

## Analytics and eventual consistency

MongoBusinessRepository reuses the API's real async MongoDB client. It reads link_totals and daily_counts in **one readonly snapshot transaction**, using primary reads and majority commit, bounded by one second. The API validates unique ascending UTC dates, nonnegative integer counts, the 10000-day limit and equality of the daily sum and total. It does not return a torn or silently truncated snapshot. No processed data yields total_clicks 0, daily_clicks [] and last_processed_at null for an existing link.

Analytics return code, total_clicks, daily_clicks, as_of, last_processed_at and served_by. They are eventually consistent with queued clicks, with no bounded freshness SLA. as_of records API observation time; last_processed_at comes from the committed read model. The API does not consume clicks or update counters. Actual aggregation and transactional deduplication remain B's work.

## Durable acceptance and idempotency

The required key is a canonical lowercase UUIDv4, globally bound to canonical (code, csv). The [data integration proposal](data_integration_contract.md) makes the minimal storage choice explicit: **job_id = _id = Idempotency-Key**. The contract does not require a distinct server UUID; built-in _id uniqueness atomically protects both key and job identity. No API index-administration subsystem is introduced.

The API inserts a pending report_jobs document with a canonical request fingerprint and original event together, using majority durability. An atomic duplicate insert resolves to the winner; conflicting content returns 409. It publishes the stored event, requires mandatory routing and positive publisher ACK, then conditionally saves accepted_at with majority durability. Only after those steps does it return 202 with job_id, code, status_url, served_by and Location=status_url. A receipt is not a report completion state.

Accepted equivalent replays return the same receipt without another publication, even if the job is now completed/failed or the broker is unavailable. Initial concurrent requests can publish identical copies; they still share one logical job and exactly the same original event. There is no distributed publication lock or exactly-once messaging claim.

The DB-before-publish/confirm-before-acceptance windows are recoverable. On error/uncertainty return 503, keep the document and tell clients to reuse the same key. Do not delete the job or create another ID. Retries retain event_id/job_id/occurred_at/correlation_id/payload. Acceptance updates only accepted_at while null, never status or updated_at; Worker progress cannot be rolled back. The API does not claim MongoDB/RabbitMQ atomicity.

B owns pending -> processing -> completed | failed, leases/fencing, frozen snapshot, retries/quarantine and pending-job reconciliation. The API implements none of that processing. B's future reconciler must republish the original stored envelope and use the contract's startup/10-second scan and 30-second pending threshold. See the explicit shared data interface for those pending integration requirements.

## Report publisher

The existing RabbitClickPublisher now shares one internal confirmed-publish path for click and report events, rather than introducing a separate architecture. Reports use durable exchange linqo.events.v1, routing key report.requested and durable queue linqo.reports.v1, already declared by the B.2 initializer. No topology names changed.

ReportRequested is exact schema 1.0 with event_type report.requested, event_id=payload.job_id and occurred_at=payload.requested_at. The job stores that envelope. AMQP delivery mode is 2, content_type application/json, message_id is event_id and correlation_id matches the envelope. Mandatory returns, NACK, missing ACK, timeout/disconnection are failures. The two-second bounded publisher opens a fresh connection per attempt; no unbounded or hidden publication retry exists. Future Worker deduplication/fencing is required for repeated deliveries.

## Status and CSV download

Status exposes only the fields allowed by its contract variant. Only completed status includes deterministic object_key and public download_url; failed status preserves an allowed failure code with a fixed sanitized public message. Event/fingerprint/acceptance/lease/storage credential fields remain internal. Status/download never advance the lifecycle.

S3ReportStorage uses **aiobotocore 3.10.0**, locked with botocore **1.43.117** and aiohttp **3.14.5**, alongside the unchanged pinned API/Mongo/AMQP dependencies. It uses explicit credentials/endpoint/region, path-style S3 addressing, no environment proxy and one total SDK attempt. It does not fall back to ambient AWS credentials or metadata-service discovery.

Bucket is server-configured REPORT_BUCKET (default linqo-reports); object key must exactly equal reports/{canonical-job_id}.csv. Client query/header/path values cannot select another bucket/key. The API verifies the job's content_type/positive size/SHA-256 against actual S3 ContentLength/ContentType and bytes. Missing/unavailable/corrupt objects fail as 503, with no file response headers.

A maximum 4 MiB is buffered within two seconds, with bounded one-second connection/read timeouts. Stream/client async contexts close before HTTP headers; unit tests verify closure for success, checksum/read failure and cancellation. Only verified data is emitted in 64 KiB HTTP chunks with text/csv, Content-Length, no-store and filename linqo-report-{job_id}.csv. This bounded-buffer design allows clean 503 responses before streaming and covers the agreed 10000-row prototype CSV; it is not arbitrary-size streaming. The API neither generates CSV nor marks jobs completed.

## Configuration and production-intended startup

Retained variables: LINQO_INSTANCE_ID, LINQO_ENVIRONMENT, PUBLIC_BASE_URL, MONGODB_URI, MONGODB_DATABASE, MONGODB_LINKS_COLLECTION, RABBITMQ_URL. New optional storage integration variables:

| Variable | Meaning |
|---|---|
| S3_ENDPOINT | Explicit HTTP(S) S3 origin, no path/query/fragment/userinfo |
| S3_ACCESS_KEY_ID | Secret credential |
| S3_SECRET_ACCESS_KEY | Secret credential |
| S3_REGION | Default us-east-1 |
| REPORT_BUCKET | Default linqo-reports |

All three endpoint/credential fields may be absent until B supplies storage; downloads then fail closed with 503, while other API operations remain available. Partial configuration fails startup with sanitized field errors. Empty S3 placeholders from Compose are treated as absent. SecretStr hides credentials from representations. .env.api.example contains blank placeholders; real .env/.env.api remain ignored. No production in-memory data/object fallback exists; tests inject explicit doubles only.

After B supplies the real replica set and storage in the same project/network, update the ignored env files and run the established API overlay:

```sh
# Existing files must be preserved; prepare only missing env files and edit locally.
python3 scripts/init_local_env.py
# .env.api.example documents new S3 names; supply actual URIs/credentials privately.
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml up --build -d --wait
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml ps --all
docker compose --env-file .env --env-file .env.api -f docker-compose.broker.yml -f docker-compose.api.yml down
```

MongoDB must support snapshot transactions: a standalone server is insufficient for analytics. B owns the actual three-member deployment and production MinIO/function. The B.3 broker-only base is now docker-compose.broker.yml. The [current default](../docker-compose.yml) starts the complete integrated stack. Normal shutdown preserves named data volumes. API containers still run UID/GID 10001, read-only with tmpfs/capabilities dropped. Nginx is unchanged and still disables unsafe retries for every method.

## Test-only Docker environment

The fixture reuses base + API + B.2 integration overlays and adds **docker-compose.reports-test.yml**. It uses one authenticated MongoDB replica member purely for real snapshot reads, a random replica key, isolated named volumes, random mode-0600 temporary credentials and random loopback ports. It runs two real APIs/nginx/RabbitMQ and actual MinIO, with no Worker/function/monitoring service. Project-specific teardown removes only its own containers/networks/volumes.

Official minio/minio tags tested on Docker Hub and Quay were unavailable (authorization/not-found errors). The fixture uses the reviewed [Coollabs source-build project](https://github.com/coollabsio/minio), **not an official vendor image**:

```text
ghcr.io/coollabsio/minio:RELEASE.2025-04-22T22-12-26Z@sha256:a4938f37f1be1841b8e7b627ad0207b265345fd0d063e42d7410c78af0e63e68
```

Its manifest includes ARM64/AMD64; native ARM64 execution reported RELEASE.2025-04-22T22-12-26Z / go1.24.9, commit-id DEVELOPMENT.GOGET. This is a historical, digest-pinned community build for local testing, not a current patched production recommendation or proven source attestation. B chooses production storage deployment separately. The minimal image has bash/mc but no curl; its test health script queries the real MinIO readiness endpoint using bash. Mongo's test startup writes a private key then uses the official entrypoint; the initializer waits for authenticated final replSet mode before initiating one member. No production replica configuration is supplied.

Limits remain appropriate for roughly 4 GiB Docker memory: Mongo 768 MiB, RabbitMQ 768 MiB, MinIO 512 MiB, two APIs 256 MiB each. Backend ports are exposed only on random loopback ports in the test overlays; no MinIO console port is published. No system Docker settings were changed.

## Actual verification and demonstration

```sh
# Python 3.12 environment; host python3 is 3.9.6 on this Mac, so choose 3.12 explicitly.
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python -m pytest -q --junitxml=logs/api/pytest-all-b3.xml
.venv/bin/python -m pip --no-cache-dir check
# Integration fixture built this actual image; the alias is local, not a registry deployment.
docker tag linqo-b3-8678d64112:test linqo-api:b3
.venv/bin/python tests/api/verify_container.py --image linqo-api:b3
.venv/bin/python tests/infrastructure/verify.py
git diff --check
```

Use `pytest tests/api -q` for isolated unit checks or `pytest tests/integration -q` to build/start/verify/clean a fresh real environment. Full pytest runs both. On this host the local environment uses bundled Python 3.12.14; containers use 3.12.16. Docker Engine 29.9.2 and Compose 5.6.1 were available; native ARM64 tested, AMD64 execution unverified.

| Category | Actual result | Evidence |
|---|---|---|
| Full pytest | **125 passed**, 0 failures/errors/skips, 67.127 s: **113 unit + 12 real integration** | [JUnit](../logs/api/pytest-all-b3.xml) |
| API process/image checks | **5/5 PASS**, 5.899 s | [Container evidence](../logs/api/20261210T173910Z_container_2e105909b0.json) |
| Original B.0 regression | **18/18 PASS**, 61.890 s | [Regression evidence](../logs/infrastructure/20261210T174009Z_2ec9c077d8.json) |
| Dependency consistency | PASS: No broken requirements found | pip check above |
| Original-copy/scope/secret review | See completed audit evidence | [Security audit](../logs/api/security-b3.json) |

Script checks are not counted as pytest. Old coverage was preserved: 63 prior API unit cases and seven B.2 real integration tests still execute, alongside 50 new unit cases and five new report integrations.

Successful real project **linqo-b3-8678d64112** used nginx **http://127.0.0.1:57971** (now cleaned up):

1. Created link **ytCDdSRQ** with 201.
2. Its real analytics returned 0/[]/null before seeded processed data.
3. Explicitly seeded UTC dates 2026-12-09=2 and 2026-12-10=3; API returned total 5 and a schema-valid snapshot. No Worker processed these fixtures.
4. POST report returned **202**, job **b1c6606e-8f9a-460f-a6e3-4ba90f834705**, Location/status URL and api-2 identity.
5. Read the actual durable MongoDB job and consumed its persistent RabbitMQ report.requested event. Its event_id equals job_id and timestamps/envelope properties match the stored original.
6. GET status returned pending. Equivalent replay returned the same ID without another event; after both APIs restarted, the same durable job remained available.
7. Explicitly seeded completed metadata/frozen snapshot and a known CSV object into MinIO. Download returned **200**, exact fixture bytes and SHA-256 **4ee685eb685209d60736894aa97bee8a1fdd5adc2b7963bb54d26202c224d345**. **No Serverless Function executed or generated this file.**
8. Repeated requests observed both api-1/api-2.
9. Sixteen concurrent requests directly split across both APIs created **one logical job**, returned one ID and produced **eight identical copies** of its original event. Worker deduplication/fencing remains necessary.
10. Actual unroutable/broker failures returned 503 with durable recoverable jobs; retry reused the original envelope and preserved a test-seeded processing state. Accepted replay worked during broker outage. Missing object/storage outage produced 503, then download recovered after MinIO restart.

Actual commands, HTTP responses/events, seeded provenance, safe logs and cleanup are in [successful integration evidence](../logs/api/linqo-b3-8678d64112-integration.json). Fixtures never consume unrelated projects' messages. Existing privacy canaries and unchanged infrastructure no-replay/failover/durability smoke checks passed. These are not C's final F6 API/primary failure experiments.

### Retained initial failures

- [Initial setup run](../logs/api/linqo-b3-fd43f4a90e-integration.json), [JUnit](../logs/api/pytest-integration-b3-initial.xml): **12 setup errors**, 89.09 s. Diagnostic inspection found Mongo getCmdLineOpts uses replication.replSet (not replSetName), and the minimal MinIO image lacks curl. The fixture initializer/readiness check was corrected, not weakened.
- [Second run](../logs/api/linqo-b3-5d430caf6e-integration.json), [JUnit](../logs/api/pytest-all-b3-before-fixture-fix.xml): **122 passed, 1 failed**, 55.21 s. Repeated fixture bucket creation returned BucketAlreadyOwnedByYou. The seed helper now tolerates only that exact same-owner result; storage outage/missing-object assertions remain intact.
- Final full run above passed all 125 cases. Trailing whitespace in retained failure XML may be normalized for git diff --check without changing values/outcomes; no failed result is presented as a pass.

## Actual task / integration record and limits

December 10: Student A integrated its API against isolated MongoDB/RabbitMQ/MinIO/nginx fixtures with Codex assistance. The seeded analytics/completed-job/object steps are controlled fixtures, not joint team processing or serverless integration.

| Task reference | Delivered here | Still pending |
|---|---|---|
| A07 | Analytics, durable idempotent report request, status and verified download API | Actual B Worker/function processing and joint integration |
| A05 | Report producer extends existing confirmed click path | B's consumers/deduplication/reconciliation |
| A10 | New S3 settings and test-only overlay, reused two APIs/network | B/C full production-intended component assembly |
| A11/A12 | Functional/negative/concurrency/schema/unit and real integration evidence/docs | Final full-stack and clean-clone rehearsal |
| A08 | Existing process/configuration controls retained | Public health/readiness and C coordination |
| A13/A14 | No reviews credited | Two substantive reviews of other students' actual PRs |

No worker, production three-node replica set/MinIO, report function, monitoring, CI, final failure experiment or frontend was implemented. No formal team review/merge is claimed. Public health/readiness, complete-team-stack one-command startup, actual generated CSV, F6/CAP evidence, GitHub CI/packaging/rules and final documentation/release remain pending. This phase stops before B.4/frontend.

References for the implemented mechanisms: [MongoDB snapshot read concern](https://www.mongodb.com/docs/v8.0/reference/read-concern-snapshot/), [aiobotocore async body lifecycle](https://aiobotocore.aio-libs.org/en/latest/examples/s3/basic_usage.html), [RabbitMQ confirmations](https://www.rabbitmq.com/docs/confirms). These references describe mechanisms, not evidence of local tests.
