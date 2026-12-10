# Opt-in demo data and visual preview — B.6

Prepared December 11, 2026 (Asia/Almaty), Student A / Sofiya / vesta-12, with Codex assistance. This is a local visual fixture tool, not a Worker or Serverless Function. Existing backend/message contracts and the approved Dub × Linear neutral design are preserved.

## Scope and provenance

`scripts/seed_demo_data.py` adds 25 explicitly owned short links, 24 aggregate documents, 549 daily records over an anchored 30-day UTC window, and 12 report fixtures (three each pending/processing/completed/failed). The last link is new with genuinely empty analytics. Patterns include growth, stable traffic, spikes, quiet days and low activity. One growth link totals 4,117 clicks; a low-activity link totals eight.

The recipe writes labeled MongoDB snapshots directly because the public API intentionally has no custom-code, historical-timestamp, aggregate-import or lifecycle-mutation endpoint. It verifies the resulting records through the **real** link/list/analytics/report/download APIs. It publishes no synthetic RabbitMQ events, invokes no function and advances no user job. It must never be imported or run by normal application startup.

All records use `_demo.owner=linqo.visual-demo.b6.v1`, immutable content digests, dedicated `Dm6A0001`–`Dm6A0025` codes and deterministic canonical UUIDv4 report IDs. `_linqo_demo_registry` retains the UTC anchor so repeat runs do not shift dates/IDs. Daily totals exactly match their aggregate and report snapshot; last_processed_at precedes snapshot_at and completion. Fixtures are explicitly labeled as manually seeded, not Worker-calculated results.

Completed CSVs use the existing contract: UTF-8, no BOM, LF including the final newline, exact header, ascending UTC days, deterministic reports/{job_id}.csv, actual byte length/SHA-256 and canonical snapshot hash. Three objects are created in the existing private test MinIO bucket. The normal API checks and serves their real bytes. Their concrete local identifiers/checksums belong in private local output, not Git.

## Explicit environment guards

The operator must supply the running preview's Compose project. The script refuses a non-preview project name, non-loopback URL, wrong gateway port, different checkout provenance, missing integration/reports-test/frontend overlays, unmarked MongoDB/MinIO, unexpected storage names, or a replica set other than writable `linqo-test`.

Credentials are read from the selected test containers into memory; no credential argument, tracked env file or credentials in output is required. Docker Engine and the committed Python test dependencies must already be available. Driver errors are sanitized. Existing S3 reads are bounded to 4 MiB.

Find the project corresponding to the local gateway; choose the explicit value printed for your preview:

```sh
docker ps --filter publish=8080 --filter label=com.docker.compose.service=nginx --format '{{.Label "com.docker.compose.project"}}'
```

From the repository root, replacing `PREVIEW_PROJECT` with that exact project:

```sh
.venv/bin/python scripts/seed_demo_data.py inspect --project PREVIEW_PROJECT
.venv/bin/python scripts/seed_demo_data.py seed --project PREVIEW_PROJECT
.venv/bin/python scripts/seed_demo_data.py verify --project PREVIEW_PROJECT
```

Open http://127.0.0.1:8080. Refresh an already-open browser tab once to load the updated frontend assets. Useful demo routes are `/analytics?code=Dm6A0001`, `/analytics?code=Dm6A0004` and `/analytics?code=Dm6A0025`. Reports shows actual mixed states. System continues using real core checks and honest unknowns.

## Repeat and safe cleanup

A repeat seed returns `created: {}`. Reserved IDs occupied by foreign or modified data cause refusal, not adoption/overwrite. New object writes use If-None-Match; existing objects must have matching owner/checksum. MongoDB inserts occur in a majority-committed transaction. No atomic transaction across MongoDB and MinIO is claimed: a failure after object creation can leave an owned object for safe retry/cleanup.

```sh
.venv/bin/python scripts/seed_demo_data.py cleanup --project PREVIEW_PROJECT
```

Cleanup deletes only recipe-owned, intact records and matching objects; S3 deletion is conditional on the observed ETag. Exact document predicates avoid deleting a changed document. Modified/foreign records are retained. If a user report refers to a demo link, that link and its analytics are retained. The small registry anchor remains for reproducible reseeding. The tool never drops a database/bucket, purges queues, clears volumes, stops a service or changes an existing user report. Ordinary clicks can still queue real events; cleanup does not purge these or any user messages.

Foreign business records present at the start of each operation are fingerprinted in memory and checked afterward. Their contents/fingerprints are not printed or saved. Concurrent user changes are reported without rollback. Before the actual local seed, the preview contained two existing links and one existing pending report; the real cleanup rehearsal preserved them and restored the demo dataset afterward.

## Targeted UI refinements

- Links rows are slightly more compact while retaining readable identity/date/actions and mobile targets.
- A reusable neutral custom Select replaces the native link picker. It supports combobox/listbox ARIA, arrows, Home/End, typeahead, Enter/Space, Escape, Tab, outside dismissal and focus retention.
- Report dialogs wrap their controls within the available width. Selected reports display actual link/request/snapshot/completion metadata.
- Existing chart labels/grid/tooltip/scale, long destinations, report states and matching contextual headers were checked on populated data. No redesign or new palette was introduced.
- Only the static frontend container was recreated to serve the new assets. The running gateway, both APIs, broker, MongoDB and MinIO containers/volumes were preserved.

## Actual verification and private screenshots

- Safe seed → repeat → cleanup → inspect → seed was executed against the real isolated preview. Repeat added zero records; cleanup removed only owned fixtures and three owned objects. Pre-existing records were preserved.
- All 25 link responses, 25 analytics responses, paginated history, 12 report states and three downloaded CSV checksums were verified through the real API. Ownership/object metadata were checked separately.
- **154 Docker-free pytest tests passed**: the previous 147 plus seven new recipe/CSV/ownership/cleanup safety tests. The 16 existing Docker integration cases were not rerun in B.6; backend/runtime contracts are unchanged.
- **9 frontend unit tests passed**, including three custom dropdown interaction tests.
- **10 live populated-preview Playwright tests passed**, with no skipped/flaky cases and no console/page errors. Desktop 1440×900, 1024×768 and mobile 390×844 cover the four pages.
- TypeScript/production build, pip consistency, unchanged contract snapshots and diff checks passed. The first browser attempt hit a test-helper Load more timing race; the helper now waits for row growth, and the rerun passed.

The opt-in browser suite requires private output and the local seeder result; it refuses output under the Git checkout. It reads existing data and does not submit new links/reports or stop dependencies:

```sh
# Save seeder output to a PRIVATE absolute path OUTSIDE the repository.
.venv/bin/python scripts/seed_demo_data.py seed --project PREVIEW_PROJECT > /private/path/demo-manifest.json
cd frontend
LINQO_DEMO_MANIFEST=/private/path/demo-manifest.json \
LINQO_DEMO_OUTPUT=/private/path/visual-evidence \
npm run test:e2e -- --config playwright.demo.config.ts
```

Install pinned Playwright Chromium once if needed; a custom PLAYWRIGHT_BROWSERS_PATH must be set consistently for install/run. Curated filenames: links-populated.png, analytics-high.png, analytics-low.png, analytics-empty.png, reports-mixed.png, completed-report.png, system.png and mobile.png. Additional dropdown/dialog/long-link captures help inspect the refinements.

Actual screenshots, browser JSON, local IDs/checksums and local manifest remain outside Git because the running workspace also contains user data. Only code, fixture recipes, tests and documentation are published. B.5's historical evidence is unchanged.

## Remaining boundaries

Aggregates/report states are frozen manual fixtures. New user reports still need Student B's Worker/function and are never completed by a browser timer or this seeder. Student C's independent monitor is not implemented; unknown states remain unknown. No final team integration, CI or F6 credit is claimed. The current preview stays running; the seeder is never an automatic production/startup hook.
