# Monitoring

`services/monitoring` checks every component directly, every 5 seconds, and does not rely on what the API reports. The System page reads it through nginx at `/api/v1/status`. The full response is defined in [api/monitoring.yaml](../api/monitoring.yaml).

## What is checked

| Component | Check | Degraded when | Down when |
|---|---|---|---|
| nginx | Its own health page, then requests through it to an API and to the frontend | It answers but cannot reach an API or the frontend | It does not answer |
| api-1, api-2 | `/healthz` and `/readyz` of each instance, not through nginx | Alive but not ready | No valid liveness answer |
| rabbitmq | Publishes a message to the probe queue and reads it back; reads queue lengths | Queue lengths cannot be read | The round trip fails |
| mongodb | Majority write of one document; role of each member | The write works but a member is missing | The write fails |
| worker | `/healthz` and `/readyz`: both queue consumers and MongoDB | Alive but a check fails | It does not answer |
| report-generator | `/healthz` and `/readyz` | Alive but cannot reach MinIO | It does not answer |
| minio | Access to the report bucket with the read-only account | The bucket is refused | It does not answer |

Overall status is `down` when nginx, MongoDB, RabbitMQ or both APIs are down, `up` when everything is up, and `degraded` otherwise.

## Design decisions

- **One loop per component.** A hanging check delays only itself. Each check has 1 second.
- **Old data is not shown as healthy.** After 15 seconds without a new result the component becomes `unknown`.
- **Monitoring survives what it observes.** `/healthz` touches no dependency, and the status page keeps answering 200 during an outage.
- **Minimal rights.** The MongoDB account can only find, insert and update in `monitor_probes`. Business queues are never read, only their length.
- **No raw errors.** Responses contain fixed error codes, never exception text or addresses.
- **The worker answers from its consumer loop.** If that loop blocks, the health check stops answering too.

The monitor itself exposes private `/healthz`, `/readyz` and `/metrics`. Its readiness returns 503 for missing or stale observations even though the process is alive. A fresh negative result is still an observation. The UI requires explicit evidence of both consumers and database access before showing the worker as consuming.

## Recent changes

Status changes, replica set member roles and primary changes are kept in memory, the last 200, and written to the log as JSON:

```sh
docker compose logs monitoring
```

Times have the precision of the polling interval: a change is seen up to about 5 seconds after it happens, and a failure shorter than that can be missed. History is lost when the service restarts.

## Grafana

Grafana is optional, and no other service depends on it. Start it on top of the running system:

```sh
bash scripts/full_compose.sh -f docker-compose.grafana.yml up -d --no-deps prometheus grafana
```

Open <http://localhost:3000>. The dashboard shows component states over time, MongoDB roles and elections, majority writes, queue lengths, messages processed by the worker and check durations.

The path of the data is: monitoring service `/metrics` → Prometheus (reads every 5 seconds, keeps up to 15 days or 512 MB) → Grafana. Prometheus also reads consumer counters directly from RabbitMQ.

- Grafana opens without a login, read-only, and only on this machine. All sign-in methods are off.
- The dashboard is the file `infrastructure/grafana/dashboards/linqo.json`. Changes are made there, not in the browser.
- `/metrics` and Prometheus are not published outside the Docker network.
- Unlike the list on the System page, the Prometheus history survives a restart.
- `GRAFANA_PORT` changes the port if 3000 is taken.

## Settings

`POLL_INTERVAL_SECONDS` (5), `PROBE_TIMEOUT_SECONDS` (1) and `STALE_AFTER_SECONDS` (15) are read from the container environment. Required addresses and credentials are in `docker-compose.monitoring.yml`.

## Limits

- It runs on the same machine as everything else, so it cannot report the loss of that machine.
- If nginx is down, the System page is unreachable. The monitoring log still records the failure.
- It shows state and does not send alerts. No alert rules are configured in Grafana.
- The number of dead letters is shown but does not change any status. Check it after every outage: each dead letter is a click or report that was not processed.

## Tests

```sh
python -m pytest tests/monitoring tests/worker tests/infrastructure
```

AI assistance: the service, its tests and this document were written with Claude under Student C's direction.

## December 16 check

The private liveness, readiness and metrics endpoints returned HTTP 200 in steady state. Both Prometheus targets (`monitoring` and `rabbitmq`) were up. Grafana 13.4.0 returned a healthy database and the browser rendered the Linqo dashboard with all eight components up. This was an optional check after the core launch and failure tests.
