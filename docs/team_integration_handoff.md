# Team integration handoff

December 16 update. The B and C components below have been integrated in [PR #10](https://github.com/vesta-12/Linqo/pull/10). The candidate uses `docker compose up`, [message revision 1.1](../api/messages.md), [monitoring](monitoring.md) and [CI](ci.md). Use [current instructions](../README.md) and [verification](release_readiness.md) for release work. See the December 17 [agreement](team_contract.md#agreement-register), [reviews](abet_evidence.md) and [main rule](ci.md#required-check). The earlier handoff below records historical responsibilities.

## Historical B.5 handoff

The following assignments and future-tense instructions reflect the original handoff only.

Prepared December 10, 2026 by Student A (Sofiya / vesta-12), with Codex assistance. This is a technical handoff, not a meeting/review record or completed B/C task. Original API/message/function source revision (current additive API 1.1.0 is tracked separately): **5a995db64a124a10cfd1d22b7c571d5d1908ae12**. User-confirmed agreement permits implementation; formal reviews/merges remain separate.

## Actual component boundary

| Component / interface | Actual state / owner |
|---|---|
| api-1:8000, api-2:8000 | Real stateless API, Student A; 10 public paths / 11 operations including lists/probes |
| nginx:8080 | Real shared entry, round robin/private upstreams, A |
| rabbitmq:5672 / management:15672 | Real broker; contract topology initializer rabbitmq-topology, A |
| linqo_internal | Existing project-scoped private Compose network, shared by supplied overlays |
| mongodb-test / minio-test | Isolated test fixtures only; not B's final deployment |
| worker, three-member MongoDB, production MinIO/function | Student B; not implemented by A |
| independent monitoring / GitHub CI / final experiments | Student C; not implemented by A |

Use the same Compose project/network when adding B/C overlays; do not accidentally create an unrelated fixed network/volume. Proposed architecture names mongo1/mongo2/mongo3/minio are future integration interfaces, not running production services. messages.md specifies private function POST /invoke on report-generator; coordinate the final service/alias rather than silently rename that contract.

## Student B — implementation entry points

The authoritative internal proposal is [data_integration_contract.md](data_integration_contract.md); it specifies actual API field names, identity, indexes, snapshots, object metadata and ownership. Read actual code in [repository.py](../services/api/app/repository.py), [business_repository.py](../services/api/app/business_repository.py), [reports.py](../services/api/app/reports.py), [messaging.py](../services/api/app/messaging.py), [object_storage.py](../services/api/app/object_storage.py) and source messages.md from the pinned Git revision.

Deliver these integration results in B's own code/tests/docs/PRs:

1. Supply the authenticated three-member MongoDB URI, binary code collation, normal collections and required unique indexes. Preserve B.2 links; confirm the explicit report `_id=job_id=Idempotency-Key` storage proposal before joint deployment. Snapshot transactions are mandatory; standalone MongoDB cannot support the analytics contract.
2. Consume exact click envelopes; in one transaction insert immutable processed_clicks, update link_totals/daily_counts and commit majority before ACK. Duplicate equal event => durable no-op; same ID/different content => confirmed quarantine. No bounded event-ID array or TTL deletion.
3. Consume original report envelopes with event_id=job_id and equal occurred_at/requested_at. One logical job can have multiple identical broker deliveries (B.3 observed 8 copies from 16 requests); that is not eight generated reports. Fence concurrent execution, not API publication.
4. Own lifecycle, 60-second renewable lease/unique token, 20-second renewals, expired-lease compare-and-set recovery, frozen snapshot/hash and deterministic function input. All completion/progress writes require the current token. A acceptance only sets accepted_at and must not be overwritten/reset.
5. Reconcile at startup/every ten seconds: republish pending jobs older than 30 seconds using stored event unchanged; recover expired processing leases without changing snapshot. Unknown publication outcomes remain retryable and must not delete jobs.
6. Invoke the real function with the existing 20-second deadline. Save only deterministic reports/{job_id}.csv in configured private REPORT_BUCKET. Verify snapshot hash/key/Content-Type/positive size/SHA-256/object availability before majority completed; ACK only after required durable state. Implement bounded retries and confirmed dead-letter transfer per messages.md.
7. Supply real storage endpoint/read credentials for A. The API buffers at most 4 MiB, verifies bytes and closes streams before HTTP headers; CSV follows the existing 10000-day ASCII/int64 contract bound. No fake or seeded file is a real function result.

Environment names: MONGODB_URI, MONGODB_DATABASE (linqo), MONGODB_LINKS_COLLECTION (links), RABBITMQ_URL, S3_ENDPOINT, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_REGION (us-east-1), REPORT_BUCKET (linqo-reports), PUBLIC_BASE_URL. URI-encode credentials; use ignored env files and least-privilege accounts. Do not publish backend ports or commit real secrets. A's root credentials in fixtures are random test-only credentials, not production roles.

Required B integration tests: duplicate/concurrent click equality/conflict and crash-after-commit-before-ACK; totals/daily snapshot agreement at UTC boundary; concurrent same report deliveries; API 503/unknown confirm followed by same-key recovery; accepted_at/state advancement race; expired/stale lease tokens; immutable snapshot reuse after crash; function timeout after possible write; deterministic object/checksum; completed/failed duplicate no-op; confirmed quarantine failure retaining the original message. Replace explicitly seeded fixtures only with separately evidenced real Worker/function results. Existing [test_reports_flow.py](../tests/integration/test_reports_flow.py) and [test_url_flow.py](../tests/integration/test_url_flow.py) define working API interfaces, not B's implementation.

## Student C — health, monitoring and CI

B.5 implements A-owned /healthz and /readyz. Container TCP checks remain process-only; nginx /nginx-healthz is proxy-process liveness. Read [frontend_readiness.md](frontend_readiness.md) for the exact bounded majority-write/ephemeral-broker probes and required privileges. C owns independent per-instance/system monitoring, schema, tests and documentation.

Canonical public probe contract: /healthz => 200 `{status: alive, served_by}` independent of dependencies. /readyz => 200 ready or 503 not_ready, dependencies exactly mongodb/rabbitmq, each with status up/down/unknown and UTC checked_at; unknown is not ready. Include served_by/X-Served-By. Make bounded real MongoDB primary/majority-write and RabbitMQ connectivity/topology/publication checks; never consume business queues for readiness. B.5 uses a private exclusive auto-delete probe queue per request, never business queues or C’s shared probe queue; coordinate privileges and any future change explicitly.

The existing readiness schema forbids extra fields and names only MongoDB/RabbitMQ. Storage/download readiness and monitor-specific payloads need explicit coordination/extension or a separate C-owned observation contract; do not silently append S3 fields or claim that core readiness proves completed-object availability. System UI must use actual monitor data once integrated.

Monitor actual instance availability, process vs dependency state, RabbitMQ connection/confirm/queue/backlog/error observations, MongoDB current primary/majority/elections and storage/function readiness after B delivers them. Keep IDs/timelines/statuses, omit credentials/destination/request contents. Nginx disables every automatic upstream retry; first failures may reach clients as 502/504, followed by passive exclusion/recovery (3 seconds). Do not enable POST/redirect replay to make experiments look error-free.

### Exact test categories for future CI

Use Python 3.12 and Docker/Compose compatible with the pinned images/!override syntax. Install only the committed hash-locked requirements:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python -m pip --no-cache-dir check
# Ensure pinned canonical objects exist; required for a shallow checkout.
git fetch origin 5a995db64a124a10cfd1d22b7c571d5d1908ae12
.venv/bin/python scripts/check_contract_snapshots.py
# No Docker Engine needed; includes two Docker-free runner regressions.
.venv/bin/python -m pytest -m 'not integration' -q --junitxml=unit.xml
# Real isolated services, seeded provenance, teardown of only that project's resources.
.venv/bin/python -m pytest -m integration -q --junitxml=integration.xml
# Or run both categories in one session:
.venv/bin/python -m pytest -q --junitxml=all.xml
# Separate script checks, not pytest cases:
docker build -t linqo-api:verify services/api
.venv/bin/python tests/api/verify_container.py --image linqo-api:verify
.venv/bin/python tests/infrastructure/verify.py
```

Integration fixtures build their own image; do not require existing .env or development credentials. Runner now pins the test database/collection even when host values are exported, and attempts Compose teardown despite evidence-log capture errors. A separate 10-second condition waits for both identities after API restart; it does not relax the requirement or change nginx behavior. Do not run multiple full Docker suites in parallel on a roughly 4 GiB engine.

C's future workflow must run checks on every push, fail required checks on failure, and package only after successful applicable tests. A test image built to run integration tests is not a release artifact or proof of a packaging gate. Publish/export a release package only after test jobs succeed, retain sanitized JUnit/evidence, and configure real repository required checks before claiming merge prevention. No workflow/rules were implemented here.

### Final F6 experiments — still C's work

- API failure: establish baseline identities/health, stop one **real API**, observe bounded initial 502/504 possibilities and survivor continuity, restore and verify both identities. B.0 fixtures and B.4 startup smoke checks are not this final experiment.
- MongoDB failure: query the **current** primary (do not assume mongo1), stop it, observe ready/write failures and actual election, identify the new primary, verify majority writes and previous data/job integrity, restore the member. Majority unavailable means consistency is prioritized over write availability; election can temporarily remove write availability. Measure actual times rather than inserting example values.
- Record UTC wall time plus monotonic elapsed timeline, exact sanitized actions, participants/own contribution, instance/primary identities, HTTP statuses/served_by, check states, queue/backlog/job data, recovery verification and source PR/commit. Separate expected CAP reasoning from observed behavior. Retain failed attempts and do not backdate checkpoints.

## Startup / coordination

For current production-intended API integration after B supplies storage, use the documented [B.3 startup commands](analytics_reports_api.md#configuration-and-production-intended-startup) with base + API + B/C supplied overlays in one project. `docker compose up` on the base alone still starts only RabbitMQ. Full final-system one-command startup/clean-clone rehearsal remains pending.

B/C supply their own substantive code/tests/docs/issue/PR links. Every student still needs at least two substantive foreign-PR reviews; no review is manufactured by this handoff. Shared interface changes need coordination and versioned contracts; formal merge organization remains separate from this technical work.

## B.5 addition — frontend and index integration

A supplies the real React frontend and docker-compose.frontend.yml; browser code uses same-origin APIs and no credentials. The public frontend nginx config is separate from the unchanged B.0/B.4 nginx fixture config. Combine overlays in one project/network. Canonical OpenAPI is explicitly extended to 1.1.0; original message/function schemas and revision provenance remain unchanged, formal extension review pending.

A's one-shot api-indexes adds only the three list query indexes, simple collation. B must coordinate deployment/rights and collection names; optionally supply MONGODB_INDEX_URI for separate migration rights. Core readiness needs api_probes read/majority-write and isolated ephemeral Rabbit queue rights. It does not execute a snapshot transaction or prove S3 readiness. B's replica/Worker/data-processing ownership is unchanged.

Current System UI receives only actual core probe data. The unconfigured MonitoringAdapter has no hardcoded endpoint; C supplies an agreed observation interface before connection. Browser tests seed analytics/completed CSV explicitly and preserve their origin; new accepted reports stay pending without B's Worker. Neither the browser outage checks nor earlier smoke tests satisfy C's final F6 experiments.

For future CI, additionally run npm ci/typecheck/build/test in frontend and scripts/verify_frontend.py with installed Playwright Chromium. Do not implement release packaging before applicable jobs pass. Actual results are in logs/frontend/validation.md. No CI workflow or merge protection is introduced by A.
