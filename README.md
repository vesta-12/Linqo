# Linqo

**Small links. Big insights.**

Distributed URL shortener and analytics service. Final project for DCC 4441, Distributed & Cloud Computing, topic T3.

Linqo creates short links, counts clicks asynchronously and generates CSV reports. It runs entirely on local equivalents of cloud services.

## How it works

- **Clicks:** nginx → one of two FastAPI instances → RabbitMQ → worker → three-node MongoDB replica set.
- **Reports:** API → RabbitMQ → worker → report function → CSV in MinIO → download through the API.
- **Monitoring:** a separate service checks every component directly and reports to the System page.

The frontend is a React application served through the same nginx entry point. See the [architecture](docs/architecture.md) for diagrams, consistency choices and trade-offs.

## Run the whole system

You need Docker with Compose, about 4 GB of free Docker memory and Python 3. On Windows, run the commands in Git Bash.

Generate local credentials. Both files are ignored by Git, and running the scripts again keeps existing values:

```sh
python scripts/init_local_env.py
python scripts/init_storage_env.py
```

Start everything:

```sh
bash scripts/full_compose.sh up -d --build
```

Open http://localhost:8080. To check the full path from a link to a CSV, and that monitoring sees every component up:

```sh
python tests/e2e/check_stack.py http://localhost:8080
```

Stop the system and keep its data:

```sh
bash scripts/full_compose.sh down
```

`docker compose up` without these files starts only RabbitMQ. To explore the interface with sample data and no worker, use the [demo preview](docs/demo_preview.md).

## Tests

The Python tests need Python 3.12. The integration tests also need Docker.

```sh
python -m pip install --require-hashes -r tests/api/requirements.txt
python -m pytest
```

On Windows this installation stops because `colorama` is missing from the lock file. Use Linux, macOS or CI.

GitHub Actions is configured to run unit, integration, browser and full-stack tests on every push and pull request. See [CI](docs/ci.md).

## Status

| Area | State |
|---|---|
| API, redirects, analytics, reports, nginx, RabbitMQ | Implemented |
| Frontend | Implemented |
| Worker, MongoDB replica set, MinIO, report function | Implemented |
| CI workflow | Implemented, runs on GitHub |
| Independent monitoring service | Implemented |
| Failure experiments: API and MongoDB primary | Done, see the [results](docs/failure_experiments.md) |
| Presentation | Not done |

## Team

| Student | Area |
|---|---|
| A: Sofiya Serbina (vesta-12) | Architecture, API, RabbitMQ producers, nginx, Compose, frontend |
| B: Darya Ivaikina (nastoikazhenshen) | Worker, MongoDB, MinIO, report function |
| C: Kurlykov Yevgenii (ZxZxZ143) | Monitoring, CI, integration tests, failure experiments |

## Documentation

- [Architecture](docs/architecture.md)
- [OpenAPI contract](api/openapi.yaml) and [message and function contract](api/messages.md)
- [Frontend](docs/frontend.md)
- [Worker, storage and report function](docs/worker_storage_serverless.md)
- [Monitoring and Grafana](docs/monitoring.md) and the monitoring [contract](api/monitoring.yaml)
- [Failure experiments and CAP](docs/failure_experiments.md)
- [Adversarial review](docs/adversarial_review.md): defects found, decisions and accepted limits
- [Continuous integration](docs/ci.md)
- [Team contract](docs/team_contract.md), [tasks](docs/tasks.md) and [integration log](docs/integration_log.md)
- [Test and experiment evidence](logs/)

The architecture, team contract and tasks were written on December 10, before implementation. Where their status notes differ from this page, this page is current.

## Limits

- Everything runs on one machine, so the replica set does not survive the loss of that machine.
- RabbitMQ and MinIO each run as a single node.
- There is no user authentication. The service listens only on the local machine.

## AI assistance

Codex, ChatGPT and Claude assisted with code, tests and documentation. Details for each area are in the linked documents.
