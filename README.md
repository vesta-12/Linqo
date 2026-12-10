# Linqo

**Small links. Big insights.**

Distributed URL Shortener & Analytics Service · DCC 4441 · Topic T3.

## Current scope

Student A's B.5 delivers a React product workspace connected to two real FastAPI instances through nginx: create/list/look up/copy/open links, processed analytics, asynchronous report acceptance/history/status/download, and measured core health/readiness. RabbitMQ is real. This branch builds on B.4 (2e99fb3); existing PRs remain unmerged until actual review.

The preview uses an isolated **one-member test MongoDB replica set** and test MinIO. It starts with no seeded business data and no Worker, function or independent monitor. Reports stay pending until Student B processes them. A completed CSV and analytics in browser-test evidence are explicitly seeded fixtures, not Worker/function results.

## Run the implemented scope

Prerequisites: Python 3.12, Docker Engine, Compose with `!override` support. Native ARM64 was verified; the pinned build image also publishes AMD64. No global Python/Node installation is performed by these commands.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tests/api/requirements.txt
.venv/bin/python scripts/preview_frontend.py --port 8080
```

Open http://127.0.0.1:8080. The helper builds the real API/frontend images and starts a uniquely named test project. Generated credentials exist only in a private temporary environment file (0600). Stop with Ctrl+C: only that project's containers, network and disposable volumes are removed. This is a disposable local preview, not the final three-node team deployment. The first build needs network access to pinned image/package registries.

For supplied production dependencies, combine `docker-compose.yml`, `docker-compose.api.yml`, and `docker-compose.frontend.yml` with an ignored configured env file as described in [frontend.md](docs/frontend.md). No backend host ports are published by that combination.

## Optional populated visual preview

The running isolated preview can be filled explicitly with owned demo records using [demo_preview.md](docs/demo_preview.md). The standard startup remains empty; seeding is opt-in. Aggregates/completed CSVs are manual fixtures, not Worker/function output, and safe cleanup preserves user records.

## Ownership

| Student | Independent area |
|---|---|
| Sofiya Serbina / vesta-12 (A) | Architecture, API, RabbitMQ producers, nginx, Compose integration, frontend and corresponding tests/docs |
| Student B — identity pending in repository | Worker, atomic aggregation/deduplication, production three-node MongoDB, MinIO and real report function |
| Student C — identity pending in repository | Independent monitoring, CI/package gates and final failure experiments |

Every student must supply their own code, tests, documentation, issues/PRs, meaningful commits and at least two substantive reviews of others' PRs. No review, contribution or final integration is inferred from this implementation. The user confirmed original contracts; formal GitHub reviews and the additive 1.1.0 review remain separate.

## Documentation and evidence

- [Frontend, startup and verification](docs/frontend.md)
- [Current frontend/API readiness](docs/frontend_readiness.md)
- [Canonical OpenAPI 1.1.0](api/openapi.yaml), [unchanged messages/function contract](api/messages.md), [immutable import provenance](api/provenance.json)
- [Data integration contract](docs/data_integration_contract.md), [team handoff](docs/team_integration_handoff.md)
- [B.4 audit](docs/backend_quality_audit.md), [core infrastructure](docs/core_infrastructure.md)
- [Actual browser evidence](logs/frontend/), [API regression evidence](logs/api/)

Codex assisted Student A with implementation, tests, documentation and visual inspection. AI assistance does not substitute for individual understanding, actual team reviews or B/C contributions. No authentication or tenant isolation is implemented; this scope binds its public entry point to loopback for local development.
