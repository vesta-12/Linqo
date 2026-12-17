# Linqo

**Small links. Big insights.** A distributed URL shortener and analytics service for DCC 4441, Distributed & Cloud Computing, topic T3. This is a local cloud-equivalent deployment. It needs no AWS account.

Create a short link, count redirects asynchronously and download an immutable CSV snapshot. The System page shows observations from a separate monitoring service. See the [verification record](docs/release_readiness.md), [eight-slide presentation](docs/presentation.pdf) and [live demonstration](docs/defense_demo.md). Match the tag to the successful main push before distributing an archive.

## Run from a clean Git checkout

Install Git, Python 3 (3.12 for tests), Docker Engine and a current Compose plugin with multi-file `include` and `!override` support. Allow at least 4 GiB of Docker memory for one core stack, extra headroom for charts, disk space for images, and network access for the first build. Use Python's `python` command on Windows if `python3` is unavailable. Use Git Bash for shell scripts.

From the repository root, generate local credentials once. They stay in ignored `.env` and `.env.storage`. The scripts check Git exclusions, so use a Git checkout for setup. For an extracted source archive without Git metadata, initialize local metadata with `git init` in the extracted directory only. Never initialize a second repository in a checkout.

```sh
python3 scripts/init_local_env.py
python3 scripts/init_storage_env.py
docker compose config --quiet
docker compose up
```

Wait for the four initialization tasks to exit successfully and the 12 running services to become healthy. Use `docker compose ps -a` in another terminal. Open [Linqo](http://localhost:8080), check [API readiness](http://localhost:8080/readyz) and wait for [monitoring](http://localhost:8080/api/v1/status) to report `up`. Startup can briefly show unavailable components. The two consumers share one worker container.

- `docker compose up -d` starts in the background. After code changes use `docker compose up -d --build` to refresh local images.
- `docker compose down` stops and removes the containers but retains the named volumes. Keep matching credentials. The first generator refuses to overwrite an existing file. Never regenerate credentials for an existing stack.
- For a concurrent checkout, set a unique `COMPOSE_PROJECT_NAME`, free `RABBITMQ_MANAGEMENT_PORT`, `LINQO_HTTP_PORT` and matching `PUBLIC_BASE_URL` in `.env` before startup. For example, port 18086 pairs with `http://127.0.0.1:18086`. Use the same URL for checks. Do not print expanded Compose configuration.
- RabbitMQ Management is local at port 15672. Read its login only from the private environment file. The database, MinIO, workers, function and monitoring probes have no published ports.

## Demonstrate the application

1. In **Links**, create `https://example.org/linqo` and copy its short URL. Look up the eight-character code.
2. Open the link several times. Count only confirmed 302 redirects. **Analytics** shows the processed total and UTC daily counts after the consumer commits. Refresh if needed.
3. In **Reports**, select the code and generate a CSV. Inspect the HTTP 202 receipt and job ID. Wait for completion and download the file. Compare the rows with the processed snapshot.
4. In **System**, check both API identities, MongoDB roles, queues, consumers, function and bucket. Repeat `curl -s http://localhost:8080/healthz` to observe `served_by` through nginx.
5. For a scripted full-stack check, run `python3 tests/e2e/check_stack.py http://localhost:8080`. This adds one link, five redirects and a report. [Failure experiments](docs/failure_experiments.md) must use a dedicated stack.

For optional history, run `bash scripts/full_compose.sh -f docker-compose.grafana.yml up -d --no-deps prometheus grafana` and open [Grafana](http://localhost:3000). Use the same file selection with `down` to stop the extended project. [Monitoring guide](docs/monitoring.md). The [demo preview](docs/demo_preview.md) is a separate disposable environment with labeled fixtures. It never supplies acceptance results.

## Test from the repository root

Use a fresh Python 3.12 virtual environment and Node 24 with npm. Run Docker suites sequentially on a small engine. The isolated suites need no running application. Their evidence files can change under `logs/`, so use a clean test checkout for reruns.

```sh
python -m pip install --require-hashes -r tests/api/requirements.txt
python -m pip check
python scripts/check_contract_snapshots.py
python -m pytest -m "not integration"
python -m pytest -m integration
docker build -t linqo-api:verify services/api
python tests/api/verify_container.py --image linqo-api:verify
python tests/infrastructure/verify.py
(cd frontend && npm ci && npm test && npm run build && npx playwright install chromium)
python scripts/verify_frontend.py
```

On a **new, empty** local full stack with `PUBLIC_BASE_URL=http://localhost:8080`, before any other scenario, exercise the interface and save screenshots to a new private directory. Use the exact configured origin, including the hostname. This opt-in Chromium check performs real writes. CI runs a browser fixture suite and a separate live HTTP check.

```sh
node frontend/tests/release/live.mjs http://localhost:8080 ../linqo-live
docker compose run --rm --no-deps storage-check
docker compose run --rm --no-deps worker-check
docker compose run --rm --no-deps --entrypoint python worker-check /checks/check_reports.py
docker compose run --rm --no-deps generator-check
```

## Team and implementation · ICT4401-ENG-1

| Student | Responsibility |
|---|---|
| A · Sofiya Serbina ([vesta-12](https://github.com/vesta-12)) | **System Architecture, Core Platform & Frontend**. Contracts, FastAPI, RabbitMQ producers, nginx, orchestration, React/TypeScript UI |
| B · Darya Ivaikina ([nastoikazhenshen](https://github.com/nastoikazhenshen)) | **Data, Asynchronous Processing & Serverless**. Three MongoDB nodes, private MinIO, transactional analytics and report consumers, local CSV function |
| C · Evgeniy Kurlykov ([ZxZxZ143](https://github.com/ZxZxZ143)) | **Integration, Monitoring & Reliability**. Integration, independent monitoring, failure experiments, Prometheus, Grafana and GitHub Actions |

nginx balances two stateless FastAPI instances. Confirmed RabbitMQ events feed the analytics and report consumers. MongoDB stores mappings, deduplication markers and jobs. The worker invokes a local event-driven function, verifies its MinIO object and records completion. External components also include Python, PyMongo, aio-pika, aiobotocore, Uvicorn, Vite, Lucide, pytest, Vitest and Playwright. Image digests and dependency locks live with the builds.

All services share a single host. RabbitMQ and MinIO each have one node. This lab has no user accounts, tenant isolation, public TLS termination or abuse controls. Keep it on loopback. Local function emulation has no managed autoscaling. GitHub Actions packages images after successful tests on branch pushes. This does not deploy them.

## Documentation

- [Architecture and data flows](docs/architecture.md) · [REST](api/openapi.yaml) · [Messages and function](api/messages.md) · [Monitoring API](api/monitoring.yaml)
- [Frontend](docs/frontend.md) · [Data contract](docs/data_integration_contract.md) · [Worker, storage and function](docs/worker_storage_serverless.md) · [Handoff](docs/team_integration_handoff.md)
- [CI and protection](docs/ci.md) · [Failure timelines](docs/failure_experiments.md) · [Adversarial review](docs/adversarial_review.md) · [Evidence](logs/)
- [Team contract](docs/team_contract.md) · [Tasks](docs/tasks.md) · [Integration log](docs/integration_log.md) · [ABET evidence](docs/abet_evidence.md) · [Defense and packaging](docs/defense_demo.md)

ChatGPT, Codex and Claude assisted with implementation, tests, diagnostics and documentation. Sofiya directed the Codex-assisted release audit, regression checks, evidence compilation, repository settings and release operations. The approved presentation was supplied by Sofiya. Automated checks and generated reviews cannot establish individual peer review or personal defense participation.
