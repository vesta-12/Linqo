# Backend quality audit and frontend readiness — B.4

Actual audit date: **December 10, 2026**, Asia/Almaty course calendar. Owner: **Sofiya Serbina / vesta-12 (Student A)**, with Codex assistance. No team meeting, review, earlier checkpoint or B/C contribution is reconstructed. This phase implements confirmed fixes and handoff documents; it adds no frontend/list/probe endpoint, Worker, production storage/function, monitoring or CI workflow.

## Repository and scope

The initial implementation was verified B.3 **87b40fddc206b2776ffc09364984e4cefbc18b0d**, origin `https://github.com/vesta-12/Linqo.git`, clean branch feature/analytics-reports-api. Fetch and inspection found PRs #1–#5 OPEN at the previously reported heads. Work uses **feature/backend-quality-audit**, stacked on that B.3 branch. The original PyCharm checkout and exact main.py content/index/staged/unstaged state are preserved; see the [security/preservation audit](../logs/audit/security-b4.json).

The authoritative contracts remain **5a995db64a124a10cfd1d22b7c571d5d1908ae12** (API 1.0.0/messages/function 1.0). User-confirmed agreement authorizes technical work; pending formal reviews/merge organization did not block it. No canonical contract was edited. All five resolved response snapshots and both message snapshots match the source exactly under the documented OpenAPI nullable/ref normalization, with source SHA-256 verification: [snapshot evidence](../logs/audit/contract-snapshots-clean.json), [reusable checker](../scripts/check_contract_snapshots.py). Missing shallow Git objects produce an explicit fetch instruction, never a skipped success.

## Seven-path contract audit

| Implemented path | Confirmed behavior / coverage |
|---|---|
| POST /api/v1/links | CreateLinkRequest -> 201 Link + Location; strict URI/code/field/size behavior, atomic _id insert and bounded collisions |
| GET /api/v1/links/{code} | 200 Link, valid unknown 404, malformed 422, dependency 503 |
| GET /r/{code} | 302 only after actual positive broker confirmation; correct Location/X-Served-By/no-store, no Location on failed/uncertain publication |
| GET /api/v1/links/{code}/analytics | 200 Analytics, including zero result; readonly coherent MongoDB snapshot, UTC dates and sum bounds |
| POST /api/v1/links/{code}/reports | Required CSV/key; durable job+original event, positive ACK and durable acceptance before 202 receipt/Location; conflict/replay semantics |
| GET /api/v1/reports/{job_id} | Exact four status variants; completed-only download information; sanitized errors/internal fields omitted |
| GET /api/v1/reports/{job_id}/download | Completed-only verified text/csv, UUID-derived filename, actual size/checksum/metadata validation and closed bounded S3 streams |

JSON fields/errors and served_by/X-Served-By match the pinned schemas. URLs preserve semantics except the agreed lowercase scheme. BSON timestamps retain milliseconds and serialize in UTC with Z. Validation 422 remains distinct from malformed JSON 400. Files/redirects retain their content format. The two POST paths now enforce their already-declared application/json media type; optional UTF-8 charset remains valid and an absent required body remains 422.

/healthz and /readyz are **not implemented**. Current API container TCP checks prove only process connectivity; nginx-healthz is only proxy liveness. The exact pending canonical probe boundary is documented for C/A in [team handoff](team_integration_handoff.md), including the current two-dependency schema and S3 observability gap.

## Confirmed defects and fixes

| Finding | Observed before fix | Actual change / retained assertion |
|---|---|---|
| Malformed UTF-8 had wrong error code | 400 INVALID_REQUEST with an irrelevant route message, on both POSTs | Route-level strict JSON transport check returns 400 MALFORMED_JSON |
| Nonfinite JSON was misclassified | NaN produced 422 despite being invalid JSON | Strict parse_constant rejection returns 400 before persistence/publication |
| Unsupported +json media accepted | application/vnd.example+json created a link/job with 201/202 | Only contracted application/json is accepted; unsupported media returns 422 |
| Test namespace inherited host environment | Exported MONGODB_DATABASE/COLLECTION survived into Compose while seed helpers used linqo/links | Explicitly pin and clear both variables in the isolated runner |
| Evidence error skipped teardown | Injected log-capture failure prevented Compose down | Capture log errors separately and still attempt scoped teardown; cleanup success requires no remaining containers |
| Post-restart balancing assertion was timing-dependent | Clean checkout: 135 passed/1 failed, ten fast requests saw only api-1 | Wait up to ten seconds for **both** identities across the documented 3-second passive exclusion window; unexpected application statuses still fail |

The production nginx no-replay/round-robin/timeouts were not changed. The final balancing assertion still requires exactly api-1 and api-2; no identity, persistence, integrity or error assertion was removed to obtain a pass. No distributed producer lock, API aggregation or background report processing was introduced.

Before-fix HTTP observations: [initial probes](../logs/audit/initial-http-probes.json). Targeted red run: [8 failed/2 passed](../logs/audit/pytest-confirmed-defects-before-fix.xml). Fixture assertions were written to report safe booleans/canaries rather than dump process environments or generated env file contents; the retained red artifact is the safe rerun. The preceding unsafe diagnostic assertion output was not committed. Failure XML trailing whitespace is normalized only for git diff --check, without changing outcome/value metadata.

## Reliability conclusions and boundaries

- URL uniqueness remains a majority insert protected by unique _id, at most five collision attempts, bounded real MongoDB operations and no production memory fallback. Both APIs read the same persistent data after restart.
- Click/report messages remain persistent and mandatory, and success requires Basic.Ack. A socket write is insufficient. Timeout/NACK/return is failed or uncertain; there is no unlimited retry or unsafe nginx replay.
- Analytics reads totals/days from one snapshot and validates zero/nonnegative/date/sum/10000-day constraints. It remains eventually consistent; this audit proves neither freshness SLA nor real Worker processing.
- Reports keep globally unique key/job identity and immutable original envelope. Acceptance changes only accepted_at, never Worker-owned status/updated_at. Real concurrent requests still produce one logical job; final run again observed eight identical event copies from sixteen requests. B must deduplicate/fence those copies; they are not eight generated reports.
- CSV is verified before file headers, with a 4 MiB guard, bounded async network reads and stream/client closure. Missing/corrupt/unavailable objects produce 503. Test completion/CSV data are explicitly seeded; the API neither generates a report nor marks it completed.

No MongoDB/RabbitMQ transaction or exactly-once delivery is claimed. Final three-node failover/CAP experiments and whole-system recovery remain C/B work.

## Clean-checkout reproducibility and actual results

Native host: macOS ARM64; Python 3.12.14 selected explicitly from the available bundled runtime (system python3 is 3.9.6). Containers use Python 3.12.16. Docker Engine 29.9.2/aarch64 and Compose 5.6.1 were available. Docker memory was **4106604544 bytes**, approximately 4 GB; no settings/resource limits were increased.

1. Created a clean isolated B.4 checkout at B.3 and freshly installed the hash-locked test requirements. Existing full suite passed **125/125** in 76.379 s: [baseline JUnit](../logs/api/pytest-b4-baseline.xml), [baseline real integration](../logs/api/linqo-b3-648207d668-integration.json).
2. Reproduced the targeted defects (8 failures), applied fixes and passed **123 Docker-free cases** in 0.800 s: [unit evidence](../logs/audit/pytest-unit-b4.xml).
3. Created another clean, detached worktree from committed fix 07b4076 with a fresh hash-installed venv. Deliberately exported conflicting MongoDB namespace canaries. That real run found the restart timing defect: **135 passed/1 failed**, 78.520 s. [Manifest](../logs/audit/repro-initial-clean-checkout.json), [JUnit](../logs/audit/repro-initial-pytest-clean-b4.xml); its actual logs/event/cleanup evidence is retained alongside these files.
4. Committed the timing correction as **ce0a7fe7dbbc5f6fd65d8e004ab847f2dbd722da**, preserved the initial artifacts, switched the verification checkout to that commit and confirmed an empty initial Git status. The unchanged freshly installed dependency lock was reused. Full run with the same poisoned host variables passed **136/136** in **62.399 s**, 0 failures/errors/skips: **123 Docker-free + 13 real integration cases**. [Clean manifest](../logs/audit/clean-checkout-final.json), [final JUnit](../logs/audit/pytest-clean-b4.xml), [real integration/cleanup evidence](../logs/api/linqo-b4-fe09f89141-integration.json).
5. API container verification passed **5/5**, **5.312 s**; original B.0 infrastructure runner passed **18/18**, **61.613 s**. [Container evidence](../logs/api/20261210T180742Z_container_9be20bfd82.json), [infrastructure evidence](../logs/infrastructure/20261210T180844Z_4b2d24488b.json). Script checks are not pytest counts.
6. Canonical snapshot parity and pip check passed in the clean checkout. [pip check](../logs/audit/pip-check.txt). No failed evidence was replaced with an invented passing result.

The extra eleven pytest cases cover confirmed transport defects, preserved valid/missing-body behavior, the two runner defects and actual JSON errors through nginx. Existing 125 cases remain. Clean checkout means clean Git source and a verified fresh dependency installation, **not** a cold Docker cache, AMD64 execution, final B/C deployment or a complete-system clean-clone rehearsal.

Actual final commands included:

```sh
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
MONGODB_DATABASE=foreign_database_canary MONGODB_LINKS_COLLECTION=foreign_collection_canary .venv/bin/python -m pytest -q --junitxml=logs/audit/pytest-clean-b4.xml
.venv/bin/python scripts/check_contract_snapshots.py
.venv/bin/python -m pip --no-cache-dir check
docker tag linqo-b4-fe09f89141:test linqo-api:b4
.venv/bin/python tests/api/verify_container.py --image linqo-api:b4
.venv/bin/python tests/infrastructure/verify.py
git diff --check
```

Student C's portable category commands and canonical-object fetch are in [team_integration_handoff.md](team_integration_handoff.md#exact-test-categories-for-future-ci). No Actions workflow or required check was configured.

## Infrastructure / security findings

Base/smoke/production-intended API overlays, image pins, service names, network/volume scoping and nginx policy are unchanged. Real tests validate configuration, startup, status/health, shutdown/restart, persistence, loopback-only test ports and cleanup. APIs remain UID/GID 10001, read-only with tmpfs/capabilities dropped. Production API ports are private; fixture-only random loopback ports do not imply public exposure. Roughly 4 GiB runs are kept sequential rather than overlapping full MongoDB/MinIO suites.

The digest-pinned [Coollabs MinIO source build](https://github.com/coollabsio/minio) remains **test-only**, RELEASE.2025-04-22T22-12-26Z, digest a4938f37f1be1841b8e7b627ad0207b265345fd0d063e42d7410c78af0e63e68, native ARM64 verified. B.3 recorded DEVELOPMENT.GOGET commit metadata and unavailable official historical tags. No current patch/source-attestation or production-security claim follows from the tag/digest. B owns production storage/version review. No final three-node MongoDB or production MinIO was created.

`pip-audit 2.10.1` was installed in a separate temporary tooling environment outside the repository. PyPI advisory scans of both **complete pinned lock files** reported **0 known vulnerabilities, 0 skipped packages**: [36 runtime dependencies](../logs/audit/runtime-vulnerabilities.json), [51 test dependencies](../logs/audit/test-vulnerabilities.json). No dependency bump was required. Exact commands used `pip-audit --disable-pip --no-deps --strict -r <lock> -f json -o <output> --progress-spinner off`. The CLI emitted a generic --no-deps/hash recommendation; actual lock files contain hashes, and pip installation independently enforced --require-hashes. This is advisory lookup of these Python versions, **not** a scan of container OS/Go/MinIO, local pip/tooling, every source-code flaw or all supply-chain risk. trivy/bandit/ruff were not installed; no result from them is claimed.

Source/privacy review verifies ignored env/IDE/venv files, no committed real credentials/common secret signatures, safe error envelopes, preserved no-destination-fetch behavior, typed MongoDB query values, fixed S3 bucket/key/UUID checks, bounded operations and no unsafe replay/cache bypass. API/nginx privacy and exception/invalid-configuration canaries still pass. The [final audit](../logs/audit/security-b4.json) records actual scope/limitations and original-copy preservation. Signature checks alone do not prove absence of vulnerabilities.

The provided broker foundation uses one environment-configured local account; it does not define separate least-privilege topology/producer/Worker/probe policies. Management remains loopback-only and AMQP private. Separate scoped credentials/permissions are a production integration requirement, not a change made by this audit.

This remains a local educational application. Before public exposure, define access policy for global links/reports, TLS, abuse/rate/size/concurrency controls, least-privilege DB/broker/S3 permissions, secret rotation/management, supported patched image review and retained security/availability monitoring. No auth platform or such production deployment was added in B.4.

## Frontend and team readiness

[frontend_readiness.md](frontend_readiness.md) fixes the approved Dub/Linear neutral direction and maps real capabilities/gaps for Links/Analytics/Reports/System. The two paginated GET list extensions remain explicit proposals, with schemas/cursors/order/validation/index/test requirements; canonical OpenAPI still contains only the existing operations. No frontend/localStorage database or unsupported analytics were introduced.

[data_integration_contract.md](data_integration_contract.md) preserves B.3 data choices and adds click/repeated-message evidence requirements. [team_integration_handoff.md](team_integration_handoff.md) gives B actual data/lease/object integration steps and C probes/CI/packaging/F6/evidence instructions. Shared tasks on the contract branch were not copied or falsely marked complete. A07/A11/A12 backend scope is audited; A08 public probes, A13/A14 real reviews and full joint A15 integration remain pending.

B.5 can build real create/known-link/known-job flows when explicitly requested. Full Links/Reports workspaces need the two proposed list extensions; System needs C's actual monitor. Formal team reviews, production Worker/storage/function, public probes, complete-stack startup, CI/packaging/rules, final failure evidence and release remain pending. There is no project-completion percentage or claim that B/C components already exist.

## B.4 acceptance

PASS: preserved repository/user state; seven-path/snapshot audit; confirmed fixes with red/green evidence; clean-checkout full tests; script regressions; Python dependency advisory scan with explicit limits; separate test fixtures; concrete B/C handoff; approved design/readiness mapping; two unimplemented backward-compatible list proposals. Final branch/PR publication is recorded in GitHub and the completion report. PENDING outside B.4: real team reviews, B/C integration and complete frontend data/monitoring prerequisites. Stop before B.5.

## Requirement coverage after audit

| Requirement | Actual scope / remaining boundary |
|---|---|
| F1 | Seven business paths and both message snapshots audited; public probes and proposed lists remain unimplemented |
| F2 | Durable 202/report events verified; actual Worker processing remains B's work |
| F3 | Clean implemented checkout/test startup verified; final full-stack one-command startup pending B/C |
| F4 | Real API adapters and isolated storage tests; production three-member/storage deployment pending B |
| F5 | Both real API identities behind nginx verified, including bounded recovery |
| F6 | Final API/current-primary experiments and CAP evidence pending C/B |
| F7 | Actual integrated Serverless Function pending B; seeded CSV is not that result |
| F8 | 136 local pytest cases plus separate script checks; Actions/packaging/required rules pending C |
| F9 | Confirmed validation fixes, source/privacy checks and scoped Python advisory scan; public deployment controls remain |
| F10 | Audit/readiness/shared data/handoff docs and actual evidence delivered; final team docs/release pending |
| Monitoring | TCP/proxy process checks only; canonical public probes and independent monitor still pending |
