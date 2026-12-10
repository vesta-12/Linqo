# Product frontend — B.5

Implemented by Student A (Sofiya / vesta-12), with Codex assistance, December 10, 2026. This document describes actual A-owned functionality. Formal extension/PR review remains pending.

## Design and architecture

The approved direction is **Dub UX + Dub neutral palette + Linear refinement + macOS precision**. Public [Dub Links](https://dub.co/links), [the redesigned links dashboard](https://dub.co/blog/new-links-dashboard), [sidebar announcement](https://dub.co/changelog/new-sidebar-nav) and [Linear](https://linear.app/) were inspected. Public product details informed compact rows, a quiet persistent sidebar, contextual actions and a restrained dialog. No proprietary assets, logos, account/billing model or unsupported analytics were copied.

Original monochrome chain mark/wordmark and SVG favicon; Lucide line icons; system sans-serif; 220px desktop sidebar; maximum content width 1420px; white surfaces on #fafafa; graphite #242427 actions; #e7e7e9 borders; 7–13px radii; restrained shadows. Green/red communicate measured status only. Tokens and responsive rules live in `src/styles/global.css`. No decorative gradients or accent palette. Motion is short (120–180ms); reduced-motion disables transitions/animations.

React 19.3.1, React Router 7.18.7, TypeScript 7.0.2, Vite 8.4.2 and Lucide 1.89.0 are exact-pinned. `package-lock.json` pins transitive packages. Node 24.21.0 / npm 11.19.0 were used. Vitest 5.1.2, Testing Library and Playwright 1.65.2 provide tests. SVG renders actual daily data without a chart dependency.

```text
frontend/src/
  components/  accessible primitives, link picker, actual daily chart
  layouts/     persistent shell / responsive sidebar
  pages/       Links, Analytics, Reports, System
  features/    creation, link details, report intent
  hooks/       abortable data reads, bounded selected-job polling
  lib/         typed same-origin API client and monitoring adapter boundary
  types/       public response types
  styles/      shared neutral tokens and responsive rules
```

Reusable Button/IconButton, Dialog, PageHeader, EmptyState, ErrorState, Status, Skeleton, Toast, CopyButton and LoadMore share tokens. Native modal dialogs provide focus containment, Escape, accessible headings and focus restoration. Inputs have labels; icon actions have names/tooltips; focus is visible; chart data is also a keyboard-accessible disclosure/table. No custom unsupported controls are rendered.

## Pages and actual behavior

| Page | Implemented behavior |
|---|---|
| Links (default) | Real cursor-paginated list, create dialog, success/copy/open, detail panel, direct eight-character code lookup, analytics navigation and refresh. No eager per-row analytics requests or external favicon fetch. |
| Analytics | Existing selected-link total, UTC daily series, last_processed_at/as_of and eventual-consistency notice. Actual dates determine x positions; sparse dates are not compressed to equal intervals. Hover values and exact daily table; genuine zero state. No fabricated derived dimensions/range controls. |
| Reports | Real persisted job list with code filter/pagination; one UUIDv4 per report intent; uncertain retry retains the same key in session-scoped transient state. Receipt leads to actual GET status; only selected jobs poll (2/5/10s, non-overlapping, hidden-page pause, two-minute cap, cancellation on navigation, terminal stop). Errors pause checks for explicit resumption rather than automatic aggressive retries. Actual API CSV bytes/filename are downloaded with temporary Blob URL cleanup. |
| System | Concurrent bounded nginx, liveness and core readiness requests; only real serving identities are recorded. RabbitMQ/Mongo states come from /readyz. One liveness response is not claimed to verify both APIs. Unknown Worker/MinIO/function/monitor observations stay unknown. |

`MonitoringAdapter` is an interface only; its unconfigured implementation returns no observations and assumes **no URL**. C must agree a schema/source before connecting it. The API probe does not prove independent monitoring, MongoDB member health, storage availability or function execution.

## Client integration and safety

All HTTP paths are same-origin `/api/v1/...`; Vite proxies them only in development. Public URLs remain backend-owned and use PUBLIC_BASE_URL. No client-generated short codes, cross-origin blanket CORS, backend credentials, browser business-data database or destination server fetch. Link opens are intentional; redirect endpoints are never prefetched.

The typed client uses 8-second abortable requests, no-store reads, consistent contract errors and safe non-JSON gateway errors. No generic retry middleware replays POST. Creation uncertainty is explained; list refresh can recover a link without automatic duplication. Report intent `{code,key}` is the only sessionStorage item; acceptance clears it, unresolved close/reopen preserves it. 202 never means completed. Polling never advances a lifecycle. Download uses the validated public job path, never a selectable storage bucket/key.

## Docker / routing

Build image: `node:24.21.0-alpine3.24@sha256:ebfe2f90462722a7a4de65e91990e97fe0d401c70e0e762c5b53302f905ec1c1` (manifest has ARM64/AMD64).

Static and public nginx image: `nginx:1.30.9-alpine@sha256:f4d899d80aace5e118306956588eb256be0a1bcac97058d98e4788cd1c9082d5`. Multistage Dockerfile runs npm ci, builds only public assets, then serves as nonroot nginx on private port 8080 with read-only root, dropped capabilities and /tmp tmpfs. Static responses carry same-origin CSP, nosniff and no-referrer; no inline scripts/styles are needed.

`docker-compose.frontend.yml` adds only a real static frontend. `nginx/nginx.frontend.conf` retains original privacy-safe logs, forwarded headers, connect/send/read budgets, DNS refresh and **proxy_next_upstream off**. Routing map sends `/api`, `/r`, `/healthz`, `/readyz` namespaces to real API upstreams; browser routes go to frontend. SPA fallback cannot convert API/redirect 404 into index.html. `/nginx-healthz` remains process-only. Original `nginx.conf` and B.0 fixture overlay stay unchanged.

### Disposable preview (verified scope)

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python scripts/preview_frontend.py --port 8080
```

Open http://127.0.0.1:8080. Ctrl+C performs scoped teardown including disposable volumes. The preview starts empty, uses generated private test credentials and publishes fixture dependency ports to random **loopback** ports for verification only. Backend instances are private in the normal API/frontend Compose combination. No local .env is required by the preview; never save real credentials in a tracked file.

### With Student B's supplied dependencies

Prepare an ignored `.env.api` with broker/database/S3 credentials and PUBLIC_BASE_URL matching the entry point. Coordinate MongoDB query indexes/least-privilege probe rights first. Do not use the test overlays for the final replica-set demonstration.

```sh
docker compose --env-file .env.api -f docker-compose.yml -f docker-compose.api.yml -f docker-compose.frontend.yml up -d --build --wait
docker compose --env-file .env.api -f docker-compose.yml -f docker-compose.api.yml -f docker-compose.frontend.yml down
```

Normal `down` retains named broker data; do not casually add --volumes to a shared team deployment. This supplied-dependency command is a documented integration interface, not a claim that B's final stack was deployed in B.5.

### Host development / checks

```sh
npm ci --prefix frontend
npm run dev --prefix frontend
npm run typecheck --prefix frontend
npm run build --prefix frontend
npm test --prefix frontend
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_contract_snapshots.py
.venv/bin/python tests/infrastructure/verify.py
docker build -t linqo-api:b5 services/api
.venv/bin/python tests/api/verify_container.py --image linqo-api:b5
# Once per host; Playwright uses its own Chromium, not a system-browser profile:
npm exec --prefix frontend -- playwright install chromium
.venv/bin/python scripts/verify_frontend.py
```

Set PLAYWRIGHT_BROWSERS_PATH for both install and verification if using a custom cache. The local run used the chat's work/playwright-browsers cache and Chromium 159.0.8154.6 (revision 1255). Browser runner starts one isolated real stack, records empty state, creates real links, **explicitly seeds** analytics/one completed CSV, runs journeys/responsive checks, stops/restores real broker/database for UI error cases, then disposes only its own project. Fixture origin and exact CSV SHA-256 are in `logs/frontend/fixture.json`; no Worker or function is executed. Do not run full Docker suites concurrently on the approximately 4 GiB engine.

## Visual inspection and refinement

Actual screenshots were inspected at 1920×1080, 1440×900, 1280×800, 1024×768 and 390×844. Initial screenshots showed mobile flex rows squeezing link identities to one character while still passing an overflow assertion. They were replaced with a two-line grid: identity above, date/actions below. The mobile toolbar now has a dedicated lookup row; secondary text contrast was raised. Native-dialog screenshots now wait for entrance motion; nested form markup in report generation was removed after React warned. Mobile chart axes now use a compact SVG viewBox so their labels retain readable size. Selecting the current mobile navigation item explicitly closes the sidebar. The final journey checks console errors and responsive screenshots verify the real rendered product, not a static mockup.

Curated screenshots and machine-readable evidence are in `logs/frontend/`. `validation.md` records actual checks, failures/fixes and remaining limits.

## Remaining boundaries

No account/authentication/tenant model, editing/deletion/custom aliases, geographic/device/referrer analytics, date-filter API, independent monitor, Worker, function, CI or final F6 experiment is claimed. Without B's Worker, new reports remain genuinely pending and redirect events wait in RabbitMQ. MinIO fixture download proves API/storage/browser behavior, not actual report generation. Student B supplies three-node MongoDB and production storage/function; C supplies monitoring/CI/required checks/failure evidence. Formal additive OpenAPI review remains pending. Node/Docker tooling is pinned; macOS ARM64 was executed, AMD64 was manifest-checked only.

## B.6 populated visual preview

The targeted custom link dropdown, compact rows and actual selected-report metadata are described in [demo_preview.md](demo_preview.md). The optional seeder and live-browser suite do not alter backend/message contracts or normal startup. B.6 screenshots/local manifests stay outside Git to preserve user data privacy.
