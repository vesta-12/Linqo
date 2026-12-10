# Core infrastructure — Part B.0

> Historical phase record. Current B.1 completion/B.2 implementation and authorization are documented in [URL shortening and redirects](url_shortening_redirects.md). Statements below about gated or absent components describe that earlier phase.

Owner: **Sofiya Serbina / vesta-12 (Student A)**. Date: December 10, 2026.

This phase implements independent container infrastructure, not the Linqo application. The base Compose file starts only a real RabbitMQ broker. A separate test overlay runs nginx with two explicitly test-only HTTP fixtures. There is no FastAPI application, worker, MongoDB setup, MinIO integration, report function, independent monitoring service or GitHub Actions workflow in this branch.

## Contract reference and scope

At the initial B.0 audit, [contract PR #1](https://github.com/vesta-12/Linqo/pull/1) was OPEN, unmerged and had no reviews, at head `5a995db64a124a10cfd1d22b7c571d5d1908ae12`. Main was the empty initialization commit `103001ff5cc94f7392b773fd1fa4b9af697ac643`. README, OpenAPI, message contract, architecture, tasks and team contract were read from that PR as references. None are copied over or modified here, except the exact matching `.gitignore` needed before creating local secrets. The user explicitly authorized independent B.0 infrastructure while formal approvals remain pending; dependent implementation remains gated.

**No business exchanges, click/report queues, routing keys, producers or domain message formats are implemented.** RabbitMQ starts unattended with its configured local user and vhost, plus the broker's built-in exchanges. Contract-specific topology waits for actual agreement/merge. Test queues use a separate random Compose project and `linqo-smoke` vhost; their names never overlap proposed business topology.

The feature branch is based on actual main, not PR #1, to keep the reviews independent. README/tasks/integration_log from the unfinished PR are intentionally untouched. This document is the separate factual implementation record for later integration. It does not credit another student or invent joint integration.

## Architecture

```mermaid
flowchart LR
    Dev[Local developer] -->|127.0.0.1 management only| R[RabbitMQ]
    R --- V[Persistent named volume]
    R --- N[Project-scoped internal network]
    T[Automated smoke runner] -->|random loopback ports| R
    T -->|random loopback HTTP port| X[nginx — test overlay]
    X --> F1[api-1 — test-only fixture]
    X --> F2[api-2 — test-only fixture]
    F1 --- N
    F2 --- N
```

`linqo_internal` is an actual Docker `internal: true` bridge. A separate `local_access` bridge supplies the deliberately published loopback ingress. RabbitMQ joins both; its AMQP port is not published in the base file. All network and volume names are scoped by the Compose project, avoiding collisions with labs or another student's stack. No fixed container_name or global external network is used.

## Pinned images and compatibility

Official multi-platform manifests were inspected before use and support both Linux ARM64/v8 and AMD64. The development Mac is arm64; the Docker Engine is Linux aarch64. Actual downloaded platform is also checked by the smoke runner, without emulation or a forced platform override.

| Component | Exact image tag | Immutable manifest-list digest |
|---|---|---|
| Broker | `rabbitmq:4.4.1-management-alpine` | `sha256:e9c134e8b52728c318298028ece105cee663df795de370155869843fcdd04a1a` |
| Proxy | `nginx:1.30.9-alpine` | `sha256:f4d899d80aace5e118306956588eb256be0a1bcac97058d98e4788cd1c9082d5` |
| Test fixtures only | `python:3.12.16-alpine3.24` | `sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89` |

Compose uses tag plus digest. Upgrade these intentionally with manifest inspection and a smoke run. No `latest` tags are used. Sources: [official RabbitMQ image](https://hub.docker.com/_/rabbitmq), [official nginx image](https://hub.docker.com/_/nginx), [official Python image](https://hub.docker.com/_/python).

## Local configuration and secrets

Create credentials only after `.gitignore` is present:

```sh
python3 scripts/init_local_env.py
docker compose config --quiet
```

The helper verifies `.env` is ignored and untracked, creates it exclusively with mode 0600, generates a random password and never prints it. It refuses to overwrite an existing `.env`. `.env.example` documents names with an intentionally blank password, so copying it without supplying credentials fails Compose interpolation. No production password is supplied by the repository.

| Variable | Purpose | Default/example |
|---|---|---|
| COMPOSE_PROJECT_NAME | Project/network/volume namespace | `linqo` |
| RABBITMQ_DEFAULT_USER | Local bootstrap user | Required; helper uses `linqo_local` |
| RABBITMQ_DEFAULT_PASS | Local bootstrap password | Required; generated outside Git |
| RABBITMQ_DEFAULT_VHOST | Generic private broker vhost | `linqo` |
| RABBITMQ_MANAGEMENT_PORT | Loopback-only management port | `15672`; use another free port if needed |

Do not print `docker compose config` with expanded credentials into shared logs; use `config --quiet`. Docker administrators can inspect container environment variables, so this remains a trusted local development machine. Bootstrap credentials apply when the broker database is first initialized. Editing `.env` later does not rotate users inside an existing volume; perform an intentional RabbitMQ user/password change, update local clients and verify it. Never delete a valuable volume merely to change a password.

## Broker implementation and lifecycle

- RabbitMQ 4.4.1 with management plugin, stable hostname/nodename `rabbitmq` / `rabbit@rabbitmq`.
- Named `rabbitmq_data` volume mounted at `/var/lib/rabbitmq`, retained by normal shutdown and container recreation.
- Read-only mounted generic config; console logs; 384 MiB memory watermark and 256 MiB free-disk threshold within a 768 MiB container limit.
- Nonroot RabbitMQ user, dropped capabilities and no-new-privileges.
- Health check runs real `check_running`, `check_local_alarms` and `check_port_connectivity`; it is not a hardcoded healthy result or a replacement for Student C's monitoring.
- `unless-stopped` restart policy; test overlay disables automatic restart for controlled experiments.
- Management published only on 127.0.0.1; AMQP available to other services as `rabbitmq:5672` on the internal network.

Normal local operation:

```sh
docker compose up -d --wait --wait-timeout 120
docker compose ps
docker compose exec -T rabbitmq rabbitmq-diagnostics -q check_running
docker compose down --timeout 10
docker compose up -d --wait --wait-timeout 120
docker compose down --timeout 10
```

`docker compose up` also starts the broker in the foreground. After first local `.env` setup, no manual Management UI configuration is required. `down` preserves data. `down --volumes` destroys this project's broker data and is reserved for a deliberate disposable development reset; it is not a normal stop command. The smoke runner uses it only for its own newly generated test project.

## Nginx implementation

`nginx/nginx.conf` is the future proxy configuration, exercised now only with test fixtures. It listens on container port 8080 and balances round-robin across internal names `api-1:8000` and `api-2:8000`. A shared upstream zone and Docker DNS resolution refresh addresses after recreation. Passive failure detection uses max_fails=1 and fail_timeout=3s.

Host, X-Real-IP and X-Forwarded-* headers are forwarded. Connection timeout is one second; send timeout five seconds; read timeout six seconds; body limit 8 KiB. Future APIs must trust forwarded headers only from the intended proxy and use the approved PUBLIC_BASE_URL behavior. No fictional production API or domain is exposed.

**Automatic upstream retries are disabled for every method.** This avoids replaying a POST already received by an upstream, and also protects future click-producing redirect GETs. The trade-off is that a request encountering a newly failed upstream may receive a 502 or 504. Subsequent requests use the surviving upstream while the failed one is excluded. The smoke acceptance criterion is at least 11/12 successful survivor responses, at most one initial 502/504, and later recovery of both identities. This is bounded transient failure, not a zero-error failover guarantee. See [nginx proxy retry documentation](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_next_upstream).

`/nginx-healthz` reports only proxy process liveness. It is not the public API contract's `/healthz` or a system readiness claim. The base Compose does not launch nginx while real APIs are absent. The overlay mounts the same config read-only and runs nginx nonroot, read-only, with temporary runtime files under tmpfs.

## Test-only fixtures

`docker-compose.smoke.yml` adds api-1/api-2 fixtures and nginx. Both fixture containers are labeled test-only, have no host ports, and run a small standard-library HTTP server without FastAPI. Responses use `fixture_id` and `test_only: true`, deliberately not the production API schema. `/fixture/stats` supports verification; `/drop-response` simulates receiving a POST and disconnecting before its response, so unsafe retries are detectable.

The overlay replaces broker port mappings with random loopback AMQP/management ports and publishes nginx on a random loopback port. It requires Compose >=2.24.4 for `!override`; the installed version is 5.6.1. The runner supplies a unique project, temporary 0600 env file, random password and isolated vhost. It never loads local production credentials or touches an existing Linqo/lab volume.

## Reproducible automated verification

Use Python 3.12, with one small test dependency installed into an ignored virtual environment:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r tests/infrastructure/requirements.txt
.venv/bin/python tests/infrastructure/verify.py
```

On this Mac, python3.12 is not on PATH. The available bundled interpreter was used to create `.venv`:

```sh
/Users/sofiyaserbina/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m venv .venv
```

That host-specific path is an environment observation, not a portable project dependency. A teammate can use any installed compatible Python 3.12. `pika==1.3.2` is pinned only for this AMQP verification client, not as an approved application dependency. No global Python package is installed.

The automated runner checks base/overlay config and loopback exposure, actual base startup/authentication/shutdown, all container health, native images, nginx -t, AMQP rejection of wrong credentials, confirmed persistent publication, two-upstream distribution/headers, no ambiguous POST replay, stopped-upstream availability, recovery after forced recreation, shutdown with data retained, repeated startup and consumption/ACK of the preserved message. Finally it removes only its own unique test containers, networks and volumes. Failures return a nonzero exit status and still attempt scoped cleanup.

Sanitized JSON evidence is saved under versioned `logs/infrastructure/`. Every check has actual PASS/FAIL and measured duration; command arguments contain no passwords. These are automated infrastructure smoke checks, **not pytest application tests**, and do not satisfy F8's API/worker/function test suite. The fixture failure smoke is not the final F6 experiment with real API instances or MongoDB.

## Actual verification results

Final automated run: **PASS, 18/18 checks, 61.197 seconds**. [Full measured evidence](../logs/infrastructure/20261210T160321Z_9ab5052713.json). The run started at 2026-12-10T16:02:20.291267+00:00 and finished at 2026-12-10T16:03:21.488878+00:00 (UTC).

| Automated check | Observed result | Seconds |
|---|---|---|
| compose_configuration_and_exposure | PASS; structured observations retained in JSON evidence | 0.394 |
| base_broker_startup_and_health | PASS; structured observations retained in JSON evidence | 6.428 |
| base_management_authentication | PASS; structured observations retained in JSON evidence | 0.118 |
| base_clean_shutdown | No containers for this unique test project | 0.387 |
| test_stack_startup_and_all_healthchecks | PASS; structured observations retained in JSON evidence | 7.645 |
| actual_native_image_architectures | PASS; structured observations retained in JSON evidence | 0.786 |
| nginx_configuration | nginx: the configuration file /etc/nginx/nginx.conf syntax is ok nginx: configuration file /etc/nginx/nginx.conf test is successful | 0.082 |
| management_authentication_and_version | PASS; structured observations retained in JSON evidence | 0.085 |
| amqp_rejects_incorrect_credentials | Incorrect AMQP password rejected | 0.053 |
| amqp_confirmed_persistent_publish | PASS; structured observations retained in JSON evidence | 0.008 |
| nginx_round_robin_and_forwarded_headers | 24 requests: api-1=12, api-2=12; forwarded headers present | 0.403 |
| nginx_no_ambiguous_post_replay | One received POST side effect, zero automatic replays; client received 502 | 4.918 |
| nginx_survivor_after_fixture_stop | 11/12 successful on api-2; one transient 504; no sustained outage | 6.649 |
| nginx_recovery_after_fixture_recreation | 12 requests: api-1=6, api-2=6 after forced recreation | 4.479 |
| shutdown_preserving_durable_volume | No containers for this unique test project | 10.576 |
| repeated_start_without_manual_corrections | PASS; structured observations retained in JSON evidence | 7.527 |
| durable_consume_after_container_recreation | Persistent message survived down/up; content matched; manual ACK removed it | 0.062 |
| isolated_test_resource_cleanup | Only this unique smoke project's containers, volumes and networks removed | 10.596 |

The [first run](../logs/infrastructure/20261210T160134Z_061c10bbfa.json) is also retained: FAIL after 38.658 seconds because the initial assertion admitted only 502, while stopping an upstream produced one 504 and eleven successful responses. A gateway timeout is a valid bounded failure for the configured no-retry policy. The assertion was corrected to allow one 502 **or** 504, while retaining the same minimum 11/12 successes; no infrastructure workaround or relaxed sustained-outage criterion was introduced. The corrected full run then verified the previously unexecuted recovery and persistence stages.

The saved first failure is not erased or counted as a pass. The final run cleaned its unique containers, networks and volumes; both runs verified scoped cleanup. No infrastructure containers are intentionally left running after verification. Downloaded pinned images remain cached.

Additional observed checks: nginx -v reported nginx/1.30.9; the fixture image reported Python 3.12.16; RabbitMQ management reported 4.4.1. Docker Engine reported 29.9.2, Linux aarch64, 8 CPUs and 4,106,604,544 bytes of memory. Docker Compose is v5.6.1. Host validation Python is 3.12.14 and Pika is 1.3.2.

The .env initializer was invoked a second time and refused to overwrite the file; its SHA-256 remained unchanged. Mode 0600, .env/virtualenv/IDE exclusions and absence of the actual generated password in all thirteen candidate files were checked. Common AWS/GitHub/private-key patterns were scanned. These checks are limited static review, not a universal secret-detection guarantee.

These are 18 automated infrastructure smoke checks, not 18 pytest tests. No application tests or GitHub Actions workflow are claimed.

## Integration interfaces and boundaries

Use the same project name and `linqo_internal` network for future Compose services. Prefer adding reviewed real services to the shared main Compose, not inventing globally named external networks. Mount each component's actual config/volume under its owner. DNS interfaces planned for later are:

| Service name | Owner | Interface boundary; implementation not supplied here |
|---|---|---|
| api-1, api-2 | A | Internal HTTP :8000; remove test-only overlay from real deployment |
| rabbitmq | A | Internal AMQP :5672, configured vhost/credentials; agreed topology still pending |
| nginx | A | Shared entry :8080; publish only intended localhost port after real API connection |
| worker | B | Approved AMQP consumers and durable results |
| mongo1, mongo2, mongo3 | B | Replica-set members; B supplies initialization/indexes/credentials |
| minio | B | Object store; B supplies actual configuration and access controls |
| report-function | B | Approved event invocation; exact naming reconciled with contract when connected |
| monitoring | C | Independent checks/status; no implementation or CI ownership taken by A |

The current infrastructure does not require B/C's absent services to start. Coordinate actual endpoints, environment variables and readiness with their owners before integration. Contract business topology/producers and REST API remain blocked until actual agreement. The user's B.0 authorization is not formal PR approval.

## Student A task linkage

| Local subtask | Reference task | Delivered scope | Still pending |
|---|---|---|---|
| A-B0-01 | A05 | Generic RabbitMQ container/config/auth/durability foundation | Business topology and event producers |
| A-B0-02 | A09 | Nginx proxy and two-fixture smoke verification | Two real API instances and final API failover |
| A-B0-03 | A10 | Functional broker Compose, networks/volume/env boundaries | Full multi-component orchestration |
| A-B0-04 | A11/A12 | Automated infrastructure verification/evidence/docs | API functional tests and final live load-balancing evidence |

These partial deliveries do not mark A05/A09/A10 complete in the pending shared task plan and do not complete any B/C task. Codex assisted Sofiya with implementation, debugging and verification in this phase. Only actual individual work is credited. The infrastructure PR is linked after real publication.

## Requirements coverage and limitations

| Requirement | B.0 contribution | Remaining project work |
|---|---|---|
| F1 | Read-only reference to PR #1; contracts unmodified | Actual agreement/merge and contract-matching application |
| F2 | Verified generic broker and isolated publish/consume | Real producer/worker, report 202/job_id |
| F3 | Verified broker-only one-command startup and scoped test overlay | Full real system startup |
| F4 | Broker volume only; persistence measured | MongoDB replication and MinIO by B |
| F5 | Nginx and two test identities verified | Real API instances and served_by |
| F6 | Preliminary fixture stop/recovery smoke | Real API and MongoDB-primary experiments by C/team |
| F7 | None; ownership preserved | Actual report function by B |
| F8 | Automated smoke script with real evidence | GitHub Actions, >=8 application tests and merge gates by C |
| F9 | Ignored random credentials, loopback exposure, nonroot/capability restrictions | Application validation, full access/secret checks |
| F10 | This factual document and versioned smoke evidence | Shared docs integration and final defense package |
| Monitoring | Real container-level broker/proxy/fixture probes | Independent monitoring/tests/docs by C |

Single-node RabbitMQ is not highly available; its named volume is not a backup. Local management credentials are bootstrap administrator credentials, not a future least-privilege application account. No TLS is configured: this is a trusted local laptop demonstration with loopback publishing/private Docker networks, not an internet deployment. A Docker administrator and other processes on the local host remain trusted. Images are pinned but not vulnerability-scanned in this phase. Memory settings were selected for the observed ~4 GiB Docker VM; full-stack capacity remains unmeasured. Formal contract agreement and B/C components are still pending. No claim is made that the full Linqo stack or a production API is ready.
