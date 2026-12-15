# Core API — Part B.1 independent foundation

> Historical phase record. Current B.1 completion/B.2 implementation and authorization are documented in [URL shortening and redirects](url_shortening_redirects.md). Statements below about gated or absent components describe that earlier phase.

Owner: **Sofiya Serbina / vesta-12 (Student A)**. Date: December 10, 2026.

## Actual scope and contract gate

At audit, [contract PR #1](https://github.com/vesta-12/Linqo/pull/1) was OPEN, unmerged, with no reviews, at `5a995db64a124a10cfd1d22b7c571d5d1908ae12`. [Infrastructure PR #2](https://github.com/vesta-12/Linqo/pull/2) was OPEN, unmerged, with no reviews, at `a6a4e55240cad31a98cba291505c06129f3afbd2`. This phase follows the user's explicit authorization to complete independent FastAPI foundation while approvals are pending.

Branch **feature/core-api** is based on the verified infrastructure head and its PR targets **feature/core-infrastructure**, not main. This stacked diff contains only new API foundation/tests/documentation and fresh evidence; it does not duplicate PR #2's changes. After the base PR merges, coordinate retargeting to updated main without force-pushing or bypassing review. Shared README/tasks/contracts remain on their separate pending review branch and are not overwritten here.

**Implemented and verified:** actual FastAPI/Uvicorn startup, independent application factories/configuration, lifecycle, dependency injection, privacy-focused JSON logs, a production-intended nonroot image and foundation tests.

**No public endpoints are implemented.** URL creation/retrieval, link schemas, short-code generation/collision handling, PUBLIC_BASE_URL business semantics, repository abstraction/adapter, MongoDB access, redirects and queue producers remain gated. There is no in-memory production storage fallback. No Student B/C implementation or team approval is claimed. A normal framework 404 from an empty router proves process responsiveness; it is not a proposed contract response or completed URL-shortening behavior.

## Architecture and files

```text
services/api/
  app/
    __init__.py
    main.py              application factory and lifespan
    config.py            immutable validated process settings
    dependencies.py      request-local access to app settings
    logging_config.py    allowlisted JSON formatter and ASGI request logger
  logging.json           Uvicorn/root logging configuration
  requirements.in        direct exact runtime versions
  requirements.txt       all runtime versions and package hashes
  Dockerfile
  .dockerignore
tests/api/
  conftest.py
  test_foundation.py
  requirements.in
  requirements.txt
  verify_container.py
pytest.ini
logs/api/
```

`create_app(settings=None)` creates a new FastAPI object. Settings are loaded when that factory runs, without a global cache or implicit .env reads. Each application owns its frozen Settings value and its dependency override map. Lifespan records process start/stop; the small lifecycle flag is transient runtime metadata, not business persistence. No database, network client or application data store is initialized.

`get_settings(Request)` is overridable per app for isolated tests. Temporary test routes exist only in pytest and are outside the image build context. Empty routers/schemas/repositories directories and fake handlers were deliberately not created. Their actual contents must follow the approved interface later.

## Exact dependency versions

Runtime direct dependencies: **FastAPI 0.166.0, Uvicorn 0.56.0, Pydantic 2.14.4, Starlette 1.10.0**. Every transitive dependency is pinned with hashes in requirements.txt. FastAPI's core dependency includes opentelemetry-api, but no telemetry SDK/exporter, external monitoring or independent monitoring service is implemented. No FastAPI standard/all extras are installed.

Test direct dependencies: **pytest 9.2.0 and httpx2 2.18.1**, plus the same runtime lock. The first successful pytest run used httpx 0.29.0 and emitted Starlette's deprecation warning. Inspection of the installed Starlette code confirmed its preferred httpx2 transport; the test input/lock were updated, deprecated httpx was removed from the local environment, and the full suite passed again without warnings. No warning filter was used to hide it.

Requirements were resolved on Python 3.12 using local pip-tools 7.7.0. All packages are installed only into an ignored .venv or the image. Reproduce dependency installation:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python -m pip --no-cache-dir check
```

On this host, Python 3.12.14 is supplied by the bundled runtime; python3.12 is not on PATH. That interpreter was used to create .venv. The container runs Python 3.12.16. Teammates should use an installed Python 3.12 rather than depend on a host-specific Codex path.

To intentionally update locks, install pip-tools into a local tooling environment, edit .in versions, and run:

```sh
pip-compile --resolver=backtracking --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file services/api/requirements.txt services/api/requirements.in
pip-compile --resolver=backtracking --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file tests/api/requirements.txt tests/api/requirements.in
```

Re-run tests/build after changes. Version/hash pinning makes inputs repeatable; bit-for-bit identical image layers across machines are not claimed.

## Configuration

| Variable | Default | Rule |
|---|---|---|
| LINQO_INSTANCE_ID | api-local | 1–64 ASCII letters/digits/dot/underscore/hyphen; first character alphanumeric; nonsecret identifier |
| LINQO_ENVIRONMENT | local | local, test or production |

Only these application variables are read. RabbitMQ/password variables and local .env files are not implicitly loaded. Invalid values fail startup with sanitized field-name errors; original values and exception context are not exposed. Settings are immutable. Do not put secrets into an instance identifier. Host/port and graceful shutdown budgets are explicit in the container command rather than hidden environment defaults.

## Container build and operation

Pinned base:

```text
python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
```

The inspected manifest supports Linux ARM64 and AMD64. Native ARM64 build/run was verified on this Mac; AMD64 execution was not tested. The Dockerfile installs only hash-verified binary wheels, copies only requirements/app/logging configuration from services/api, and runs as UID/GID 10001. No secrets are build arguments or image files. The narrow context excludes repository .env, tests and IDE content.

Actual build command:

```sh
docker build --pull --progress=plain -t linqo-api:b1 -f services/api/Dockerfile services/api
```

The exec-form command runs Python/Uvicorn as the main container process, with no reload, one worker, port 8000, a ten-second graceful-shutdown budget and five-second keep-alive. Access logs, server header and proxy-header trust are disabled. No dependency readiness endpoint is invented while the contract and B/C interfaces are pending.

Example standalone operation, without connecting to nginx:

```sh
docker run --name linqo-api-local --read-only --tmpfs /tmp:size=16m,mode=1777 --cap-drop ALL --security-opt no-new-privileges:true --memory 256m --cpus 1 -p 127.0.0.1:8000:8000 -e LINQO_INSTANCE_ID=api-local -e LINQO_ENVIRONMENT=local linqo-api:b1
```

Run `docker stop --time 15 linqo-api-local` from another terminal, then remove that stopped example container intentionally. Root and all business paths currently return a standard 404. Do not interpret this as URL functionality or public readiness.

## Logging and security

Normal lifecycle/request/server records use an allowlisted JSON formatter. Application logs contain timestamp, level, fixed event, instance ID, normalized method, status, duration and optionally exception class. They omit arbitrary message arguments/extras, raw URLs/paths/query strings, headers, bodies, password fields, exception text and traceback contents. Uvicorn access logs are disabled so they cannot independently leak a request target. Fatal invalid-configuration diagnostics are checked separately for absence of their supplied value; not every Python startup diagnostic is claimed to be JSON.

No application HTTP client, user-destination fetch, database access or queue producer is implemented. There is no local durable application data or fallback storage. URL safety, collision bounds, uniqueness constraints and repository timeout behavior are still future contract-dependent work, not verified security properties of an implemented shortener. No production availability, internet deployment, authentication or vulnerability-scan result is claimed.

## Actual tests and verification

| Verification | Actual result | Evidence |
|---|---|---|
| Full available pytest discovery | 18 passed, 0 failures/errors/skips, no warnings; 0.160 seconds | [JUnit](../logs/api/pytest-foundation.xml) |
| Real Docker build | PASS; hash-verified ARM64 wheel installation and nonroot image | Build command above; image identity in container evidence |
| API container verification | 5/5 checks PASS in 3.674 seconds | [Container evidence](../logs/api/20261210T162325Z_container_226af31e7f.json) |
| Existing B.0 regression | 18/18 smoke checks PASS in 61.516 seconds | [Regression evidence](../logs/infrastructure/20261210T162439Z_ef3c44e5af.json) |
| Dependency consistency | pip check: No broken requirements found | Local .venv check |

The container check started two actual Uvicorn/FastAPI processes as api-1 and api-2, UID 10001, on random loopback ports with read-only root filesystems/capabilities dropped. Both had zero registered public routes, actual Python 3.12.16 and the pinned dependency versions. Their independent identities appeared in lifecycle/request logs. Canary values in request path/query/Authorization/body were absent from logs. SIGTERM executed both lifespans and both processes exited 0. Invalid configuration exited 1 without its sensitive input. All three temporary containers were removed.

The API runtime image inspected during verification was `sha256:1d4dc355ed3f994f9651c5a1cbc1c1f5ad5177aab5ce131dead37310e87e80d1`. It is a locally built image, not a registry deployment. No actual APIs were attached to nginx and the original B.0 fixture configuration was not replaced. The regression used the unchanged B.0 runner and isolated its own resources; normal B.0 failure/recovery/durable-message behavior remained successful.

These 18 pytest tests cover application creation, defaults/per-factory environment configuration, valid/invalid identifier boundaries, immutable settings, lifecycle, per-app dependency overrides, absence of public routes/docs, request privacy and exception-safe logs. They are not URL-shortening/repository tests. Full URL creation/retrieval and real MongoDB integration remain unimplemented behind the gate.

Actual commands executed:

```sh
.venv/bin/python -m pytest -q --junitxml=logs/api/pytest-foundation.xml
.venv/bin/python tests/api/verify_container.py --image linqo-api:b1
.venv/bin/python -m pip install -r tests/infrastructure/requirements.txt
.venv/bin/python tests/infrastructure/verify.py
.venv/bin/python -m pip --no-cache-dir check
```

The initial pip check reported an unwritable user cache alongside a clean dependency result; the cache-free check removed that environment warning without changing system permissions. The deprecated TestClient transport warning was resolved as described above. No test failure was hidden or converted into an invented pass.

## Integration boundaries

- **Student A:** after actual contract approval, implement exact public routes/errors, approved link repository and MongoDB adapter. Never use a process-local dictionary as production storage. Database uniqueness must ultimately be enforced by B's agreed unique constraint. Coordinate failure timeouts before adapter integration.
- **Student B:** supplies real MongoDB replica set, shared schema/indexes/constraints and credentials. No B-owned setup, analytics persistence, MinIO or function is implemented here. Real MongoDB integration has not been tested.
- **Student C:** supplies independent monitoring/CI and required application health/readiness semantics. No monitoring endpoint or CI workflow is implemented here; C can run pytest discovery under tests/ and the standalone verification scripts.
- **Two real instances:** later use this same image as api-1/api-2 on internal port 8000 with separate LINQO_INSTANCE_ID values and shared external data. Match the existing nginx DNS names and trusted proxy settings only after real routes/dependencies are ready. B.0 test fixtures and Compose remain unchanged. No current production override replaces them with this incomplete app.

Task linkage: A03 has dependency/container foundation delivered; A04 URL creation/retrieval remains blocked; A08 has lifecycle/configuration foundation only, with actual API probes pending; A11 has foundation tests only. No entire shared task, other student's result, team review or joint integration is marked complete. Codex assisted Sofiya with implementation, dependency resolution, tests, container checks and documentation.

## Remaining gate and next phase

The independent B.1 foundation is reviewable. Full URL shortening/retrieval, business schemas/repository and real data integration are blocked by pending genuine contract agreement/merge. The stacked PR must also receive real review. Do not merge unreviewed work or begin B.2 redirects/event production without explicit user authorization.
