# Student B — Worker, storage and serverless handoff

This records the original delivery. For the integrated service use [current startup](../README.md), [delivery policy 1.1](../api/messages.md) and [release results](release_readiness.md).

Owner: Darya Ivaikina (`nastoikazhenshen`). Repository: `vesta-12/Linqo`.
Base: `d3808fd1aaea55a5bc64d9785492a464ccbcfd06` (Student A frontend). Delivery branch: [feature/report-worker-serverless](https://github.com/vesta-12/Linqo/tree/feature/report-worker-serverless), which includes `feature/analytics-worker-storage`. Student C performs full team integration and branch merges. This document supersedes preliminary runtime status in the phase-specific documents. AI assistance (ChatGPT) was used for code, tests and documentation; local execution and commits were performed by Student B.

## Architecture and contracts

- Public API OpenAPI 1.1.0; AMQP/function wire version 1.0, operating policy 1.1. Existing API and frontend are A-owned; monitoring/CI are C-owned. No AWS deployment.
- Three authenticated voting MongoDB data members (`linqo-rs`) on distinct named volumes, private Docker network, keyfile auth, majority writes and snapshot transactions. Database `linqo`. `mongo-init` validates topology and creates users/collections/index; A's `api-indexes` owns pagination indexes. API and worker separate database-level readWrite identities; collection-level least privilege is still a hardening opportunity.
- MinIO: private `linqo-reports` bucket, named volume, scoped reader/writer accounts, no public port. Pinned community image from A's test configuration; runtime compatibility established, independent upstream security/support certification not established. Override `LINQO_MINIO_IMAGE` only with a reviewed compatible digest. TCP health is liveness; initializer and actual S3 operations verify readiness.
- Click queue `linqo.clicks.v1`, prefetch 10; one transaction inserts `processed_clicks` (`_id=event_id`) and updates `link_totals` (`_id=code`) and `daily_counts` (unique code/date). UTC calendar days; duplicates compare immutable canonical content; conflicts are quarantined. Driver retries transaction conflicts; no external effect inside transaction. ACK after majority durability or confirmed DLQ transfer. Up to three attempts per delivery with 1/2-second delays when a primary is available. On loss of a writable primary, reconnect without ACK or quarantine. An unconfirmed DLQ transfer leaves delivery unacknowledged. At-least-once delivery, not exactly-once transport.
- Report queue `linqo.reports.v1`, prefetch 1. Job `_id=job_id=Idempotency-Key`, original event preserved. `pending -> processing -> completed|failed`. 60s lease, renew every 20s, unique fencing token and expiry predicate on writes. Fields: `lease_token`, `lease_expires_at`, `claim_count`, `processing_attempts`, `lease_recoveries`, snapshot/hash and timestamps. Expired leases reset to pending without replacing snapshot. Reconciler runs at startup/every 10s, scans up to 100 pending jobs older than 30s and republishes original events. Confirmed republication sets a five-minute cooldown on still-pending jobs. Six attempts per report claim with delays of 1, 5, 15, 30 and 60 seconds. See [message revision 1.1](../api/messages.md) for classification. Reconciliation does not update `accepted_at` (A owns acceptance). Duplicate publishes expected, terminal state protected. Scan fairness/index optimization remains possible.
- Generator receives `report.generate` at private `POST /invoke`; no database/broker credentials. Deterministic CSV LF, UTF-8, key `reports/{job_id}.csv`, snapshot SHA-256. Verified quality improvement: conditional create-only PUT (`If-None-Match: *`), existing object verified on 412; conflict returns 422, ambiguous storage errors retryable. Live compatibility confirmed by five generator tests. Worker independently reconstructs expected bytes, checks response, reads and compares S3 bytes, size and SHA-256 before fenced majority completion. No cross-store transaction. Function is local event-driven emulation, not managed FaaS; no autoscaling/cold-start claim.

## Startup and integration instructions for C

From repository root on delivery branch, Docker Engine/Compose with `!override`, Python 3.12. Generate ignored `.env` using `python scripts/init_local_env.py` if absent; then `python scripts/init_storage_env.py`. Preserve existing files/volumes and never share secrets. Local run used ~3.82 GiB Docker RAM; avoid parallel heavy suites. For fresh isolated test choose an unused project name and free loopback ports; do not run alongside the old stack on the same host ports.

```sh
bash scripts/report_compose.sh -p linqo-b1 config --quiet
bash scripts/report_compose.sh -p linqo-b1 up -d --build worker nginx
bash scripts/report_compose.sh -p linqo-b1 ps -a
curl -fsS http://localhost:8080/readyz
```

The script combines base, API, storage, worker and report overlays, in that order. For the existing frontend append `-f docker-compose.frontend.yml` to the wrapper arguments before `up`, e.g. `bash scripts/report_compose.sh -p linqo-b1 -f docker-compose.frontend.yml up -d --build nginx`. Do not use the disposable frontend preview or seeded fixtures as B evidence. The current default Compose model includes the monitor and both consumers. Use the [README](../README.md) for the full launch. Keep health checks and dependencies; do not expose private backend services. `down` without `-v` preserves named volumes. Real frontend integration verified by B. The measurements below describe the earlier B build. The three-attempt report failures and outage DLQ behavior predate e368448.

## Reproducible checks (run sequentially)

```sh
bash scripts/report_compose.sh -p linqo-b1 run --rm --no-deps storage-check
bash scripts/report_compose.sh -p linqo-b1 run --rm --no-deps worker-check
bash scripts/report_compose.sh -p linqo-b1 run --rm --no-deps --entrypoint python worker-check /checks/check_reports.py
bash scripts/report_compose.sh -p linqo-b1 run --rm --no-deps generator-check
```

Run only after initializers succeeded and images built. `--no-deps` prevents re-running completed initializers during tests. Generator tests intentionally create uniquely named objects in the test bucket; do not use production data. C should run on isolated volumes. For diagnosis use `ps -a`, `logs worker report-generator`, `docker exec linqo-b1-mongo1-1 mongosh --quiet --eval 'db.hello()'`, and `docker exec linqo-b1-rabbitmq-1 rabbitmqctl list_queues -p linqo name messages_ready messages_unacknowledged consumers`. Discover current primary before stopping it; restore every stopped service. Never purge DLQ blindly. For generator readiness use internal `/readyz`, liveness `/healthz`; API `/readyz` tests MongoDB/RabbitMQ, not S3.

## Observed local evidence (December 11 Almaty; logs use UTC December 10)

| Scenario | Observed outcome | Evidence |
|---|---|---|
| Storage | 1 PRIMARY / 2 SECONDARY; majority transaction, all-member replication, unique index, S3 bytes/type/size/SHA and reader write denial PASS | `logs/storage-b1/`, `logs/final-acceptance/storage.txt` |
| Clicks | 10 HTTP 302, 10 processed, 1.111s polling latency after redirects; duplicate no-op; invalid DLQ | `logs/worker-b2/` |
| DB failover | mongo3 stopped; mongo1 elected; restored three-member topology; majority loss caused three retries + DLQ; recovery preserved 10 clicks, next click 11 | `logs/storage-b1/`, `logs/worker-b2/` |
| E2E CSV | job `1d02a14c-44de-4304-b02c-b1103188858d`, 11 clicks, 137 bytes, 5.34s, SHA-256 `c6d2a0b147576464549e61622d003d9d78fa666310fdc9773eda03ee2ee8bd79` | `logs/report-b4/e2e-report.*` |
| MinIO restart | initial 503 during startup; subsequent download identical SHA and bytes | `logs/report-b4/persistence-check.txt` |
| Concurrent requests | ten HTTP 202, same job, one claim/completion, four terminal duplicate deliveries | `logs/report-b4/concurrent-reports.txt`, `crash-recovery.txt` |
| Worker crash | job `2856feb6-3e44-4e5c-bc93-d0b6ef55a580`, lease recovered, claim count 1→2, identical snapshot hash, downloaded CSV 11 clicks; 68.402s creation to completion | `logs/report-b4/before-crash.txt`, `after-crash.txt`, `crash-recovery.txt`, `recovered-report.csv` |
| RabbitMQ outage | POST 503, pending durable job with accepted_at null; original event republished without another POST, completed after 77.679s | `logs/report-b4/reconcile-before.txt`, `reconcile-after.json` |
| Generator outage | POST 202; retries 1–3, DLQ, durable failed/REPORT_RETRY_EXHAUSTED, download 409; new job completed after restore in 3.529s, 11 clicks | `logs/report-b4/function-failure.json`, `logs/final-acceptance/recovery-report.*` |
| Regression | 9 click + 9 report store + 3 generator = 21/21 before quality patch, plus storage smoke | `logs/final-acceptance/` |

Actual commits: [storage](https://github.com/vesta-12/Linqo/commit/630c58855785ed380d32bb3eb49affdb777ca786), [analytics](https://github.com/vesta-12/Linqo/commit/430ab5e687a6446c99eb467773faa96349c89830), [report integration](https://github.com/vesta-12/Linqo/commit/ff373bd), [evidence HEAD before quality patch](https://github.com/vesta-12/Linqo/commit/01a2ee3692958c2c526f8f10b81e9e3c5d408402). No final team integration, CI, clean-clone results or reviews claimed here.

## Task record

Canonical IDs: [foundation tasks](https://github.com/vesta-12/Linqo/blob/docs/foundation-contract-pr/docs/tasks.md). Owner for B items: Darya Ivaikina. B02/B03/B04/B05/B06/B07/B08 local evidence above; B06/B08 quality additions passed live tests. B01 formal contract approval pending evidence. B09 review A's report API PR #5 pending actual submission. B10 review C CI/integration PR pending availability. B11 local failure smoke passed; final joint experiment pending C. B12 technical handoff finalized; defense rehearsal pending. Deadlines: B02/B03/B06 Dec 11; B04/B05/B07 Dec 12; B08/B09 Dec 13; B10/B11 Dec 14; B12 Dec 15. Own PR/issue URLs pending creation; do not invent links. PR should target verified A technical base if still unmerged, without performing merge. C handles team integration.

## Limits and security

F2/F4/F7 locally demonstrated; F3 overlay works but C full stack pending; F6 local smoke, joint experiment pending; F8 23 B tests and 152 API regression tests passed; CI pending C; F9 validation/private services/ignored secrets implemented, basic secret-pattern scan and live conflict tests passed; F10 phase docs/evidence published, final team README and reviews pending. Single-host replica set cannot tolerate host failure; single RabbitMQ classic broker and single MinIO are not HA. MongoDB majority favors consistency over writes without quorum. No user authentication/tenant isolation, no public deployment. No claim of exactly-once delivery; immutable idempotent results are the goal. Deduplication records retained indefinitely; 10,000-day and 4 MiB report limits. Scaling: partition workloads carefully, index reconciler queries, horizontally scale consumers with fencing, review broker/object-store HA, rotate credentials and enforce narrower permissions. Never expose credentials or use seeded frontend fixtures as real B proof.


## Final local acceptance — December 11, 2026

- Student B automated tests: 23/23 passed.
- Student A API regression: 152/152 passed in 45.20 seconds.
- Combined test count: 175 passed, zero failures.
- Conditional S3 writes: conflicting and concurrent snapshots tested.
- Full local restart: all services restored, 11 clicks preserved.
- Frontend E2E: real redirects, analytics, report creation and CSV download.
- Frontend report QVjXNPff contained 14 clicks.
- MinIO outage: HTTP 202, three attempts, lease renewal,
  confirmed quarantine and durable REPORT_RETRY_EXHAUSTED.
- MinIO failure duration: 21.317 seconds.
- After recovery, the existing CSV remained downloadable.
  A new report also downloaded successfully (manual verification).
- Git ignored both real environment files.
- Basic private-key, AWS-key and GitHub-token pattern scan:
  no matches in Student B commit range.
- Git whitespace validation passed after log cleanup.

Evidence commit: c513ca6.
Evidence directory: logs/final-acceptance/.

Local Student B technical acceptance is complete.
Full team integration, CI/CD, monitoring and final team
failure experiments remain Student C responsibilities.
Formal PR reviews and defense rehearsal remain separate.
