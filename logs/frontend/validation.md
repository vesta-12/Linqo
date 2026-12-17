# B.5 validation and boundaries

Final evidence assembled December 11, 2026 (Asia/Almaty). Commands ran December 10 UTC; every artifact retains its actual timestamp. Student A / Sofiya / vesta-12, with Codex assistance. No joint meeting, approval, Worker/function execution or completed B/C task is claimed.

## Actual results

| Check / actual command | Result | Evidence |
|---|---|---|
| `.venv/bin/python -m pytest -q --junitxml=logs/api/pytest-b5-all.xml` | **163 passed**, 79.05s | [JUnit](../api/pytest-b5-all.xml) |
| `.venv/bin/python -m pytest -m 'not integration' -q --junitxml=logs/api/pytest-b5-unit.xml` | **147 passed**, 16 deselected | [JUnit](../api/pytest-b5-unit.xml) |
| Real integration subset in the full run | **16 passed**, actual MongoDB query plans/indexes and broker/database stop/recovery included | [Final backend run](../api/linqo-b4-21ae2d6096-integration.json), pytest JUnit |
| `.venv/bin/python tests/infrastructure/verify.py` | **18/18 PASS**, script checks, not pytest cases | [Evidence](../infrastructure/20261210T185148Z_1465a11653.json) |
| `docker build -t linqo-api:b5 services/api` and `.venv/bin/python tests/api/verify_container.py --image linqo-api:b5` | **5/5 PASS**, native ARM64/nonroot/readonly/lifecycle/log privacy | [Evidence](../api/20261210T185154Z_container_a573c95c88.json) |
| `.venv/bin/python scripts/check_contract_snapshots.py` | **11/11 PASS**, original source + current tracked hashes verified | [Parity](contract-parity.json) |
| Available isolated `openapi-spec-validator api/openapi.yaml`, plus structural comparison with original Git source | **PASS**, validator 0.9.0, OpenAPI 3.0.3 / API 1.1.0; all original operations/schemas unchanged | [Validation](openapi-validation.json) |
| `npm ci --ignore-scripts --prefix frontend` | **PASS**, committed lockfile, no global install | package-lock.json; npm audit |
| `npm run typecheck --prefix frontend` and `npm run build --prefix frontend` | **PASS**, also built inside pinned Linux ARM64 Node image | [Build output](build.txt) |
| `npm test --prefix frontend -- --reporter=default --reporter=junit --outputFile=../logs/frontend/unit.xml` | **6/6 PASS** | [JUnit](unit.xml) |
| `PLAYWRIGHT_BROWSERS_PATH=<local-cache> .venv/bin/python scripts/verify_frontend.py` | **9/9 PASS**, retries=0, no skipped/flaky tests, no critical console errors in main journey | browser-empty.json, browser-journey-responsive.json, browser-broker-down.json, browser-database-down.json |
| `npm audit --prefix frontend --json` | **0 reported vulnerabilities** at check time | [Audit](npm-audit.json) |
| `.venv/bin/python -m pip check` | **No broken requirements found** | [Output](python-dependencies.txt) |
| Targeted signature/source review, `git check-ignore`, `git diff --check`, `git diff --cached --check` | **PASS**; 18 original-copy files plus main.py/index/staged/unstaged state preserved; original backend dependency locks unchanged | [Security](security.json) |
| Live empty preview HTTP checks, including both identities | **PASS**, http://127.0.0.1:8080 | [Preview observation](preview-verification.json) |

No fresh Python vulnerability audit is claimed in B.5; the previously audited hash-locked Python requirements are unchanged. npm audit is a point-in-time database result, not a universal security guarantee. Native ARM64 was executed; AMD64 build-image support was checked through its actual manifest, not executed on this host.

## Browser coverage and fixture provenance

The real browser creates a link through HTTP 201, sees it in Mongo-backed history, copies the returned URL, opens details, reads actual analytics, submits a report through HTTP 202, observes a genuine pending job, downloads a completed CSV and checks its exact SHA-256/filename. The main journey asserts zero console/page errors and JSON routing for unknown API/redirect paths. Separate stages stop real RabbitMQ and MongoDB, check honest UI failures and recover them. These are UI/core smoke checks, **not final F6 experiments**.

Responsive tests cover all four pages at 1920×1080, 1440×900, 1280×800, 1024×768 and 390×844, document-width overflow assertions, usable mobile identity width, sidebar navigation/current-page closing, and fitting dialogs. Screenshots were visually inspected; the SVG's mobile coordinate space was adjusted after axis labels proved too small. [Capture manifest](screenshots.json) contains actual dimensions/hashes. The final curated eight views are links.png, create-dialog.png, link-details.png, analytics.png, reports.png, system.png, empty.png and mobile.png, plus mobile-dialog.png and viewport captures.

**Analytics (261 clicks over 14 UTC days) and the one completed report are explicitly test-seeded.** [fixture.json](fixture.json) records their code/job/checksum. The report fixture is a distinct five-click snapshot, not the live 261-click chart. No Worker or Serverless Function ran. The final [real browser stack evidence](../api/linqo-b5-18ab3fa020-integration.json) records native static nginx UID 101, both nginx configuration checks, actual requests, fixture origin and successful scoped cleanup. The separate final preview starts with an empty database and has no seeded analytics/report.

## Failed attempts and actual fixes

[attempts.json](attempts.json) indexes actual errors, evidence and resolutions. They include read-only nginx temp-path startup, one incorrectly applied repair working directory, test-stage grep/selector mistakes, pytest module-name collision, a new test's wrong failure enum, nested report form warnings, and an actual mobile current-page menu-close defect. The first full pytest attempt is retained as [one failed / 162 passed](../api/pytest-b5-all-first.xml); after fixing the fixture enum, the full rerun passed 163. The failed mobile browser report is retained under failures/. Failed/partial startup logs remain in logs/api; none are counted as successful runs.

Rendered refinements fixed squeezed mobile link identities, wrapped lookup controls, low-contrast secondary labels and unreadably scaled mobile SVG axes. Final screenshots show the repaired rendering. Tests use explicit fixtures rather than fake production data.

## Requirement status at this phase

| Requirement | Verified A-owned scope | Remaining team scope |
|---|---|---|
| F1 | Versioned OpenAPI 1.1.0, preserved queue/function contracts, original schema parity | Real review/merge of additive extension |
| F2 | Durable API acceptance, confirmed messages, real 202/job IDs, UI polling | B's actual asynchronous processing/ACK results |
| F3 | One-command disposable frontend/API preview and scoped shutdown | Final all-component clean-clone deployment |
| F4 | Real test replica snapshot reads and MinIO verified CSV download | B's final three-node replica set/storage deployment |
| F5 | Existing real two-API nginx tests retained; preview observed api-1/api-2 | Final demonstration/evidence consolidation |
| F6 | Previous smoke regressions + UI dependency-outage checks | C's final actual-API/current-primary experiments/timelines |
| F7 | Original function interface preserved; browser downloads a seeded object | B's real end-to-end function invocation |
| F8 | 163 backend tests, 6 frontend unit tests, 9 browser tests; no release gate claimed | C's push CI, packaging dependencies and repository required checks |
| F9 | Authoritative backend validation, no destination fetch, scoped credentials, nonroot readonly static frontend, targeted no-secret review | Final security review of integrated B/C components |
| F10 | Current README/frontend/readiness/data/handoff docs and actual evidence | Final unified team docs/presentation/submission |
| Extra monitoring | A-owned dependency-independent health and bounded real core readiness; honest System unknowns | C's independent service/contracts/checks/tests/docs |

All B.5 technical acceptance items are PASS within the explicitly documented test-dependency scope. Formal team reviews, B/C implementation and final integration remain PENDING. No CI/merge-protection claim, grade guarantee, final F6 credit or serverless completion is made. Publication status is recorded by the actual GitHub feature-branch PR; no PR is merged by this phase.
