# Linqo

**Small links. Big insights.**

Linqo — Distributed URL Shortener & Analytics Service is a three-student final project for **DCC 4441 — Distributed & Cloud Computing**, Fall 2026–2027. Approved topic, as confirmed by the project owner: **T3 — URL Shortener and Analytics Service**. Repository: [vesta-12/Linqo](https://github.com/vesta-12/Linqo).

## Current status — December 10, 2026

**Part A: foundation and proposed contracts only. Team agreement is pending.** The API, worker, databases, queue, object store, function, monitoring, Compose runtime, nginx and CI have not been implemented or run in this phase. A pre-existing user-owned `main.py` is preserved and is not part of the proposed implementation. No previous checkpoint completion, successful runtime test or failure experiment is claimed.

December 2 (registration), December 4 (contract) and December 8 (skeleton) checkpoints have passed. Evidence of prior registration/checkpoints has not been supplied; recover the work with actual dates and clarify the status with the instructor. Topic changes are not authorized by this phase. Submission: **December 16, 2026**; defense: **December 18, 2026**.

## Part A.1 foundation publication

The originally empty repository now has an explicitly authorized **empty main baseline**, commit `103001ff5cc94f7392b773fd1fa4b9af697ac643`, and GitHub default branch main. Contract review uses **docs/foundation-contract-pr**, based on that baseline: [open contract PR #1](https://github.com/vesta-12/Linqo/pull/1). The PR is ready for genuine review and remains unmerged. The original docs/foundation-contract branch and its two published commits remain unchanged. The new branch replays those commits with cherry-pick provenance; no published history was rewritten. Team agreement is still pending and the contract PR must not be merged automatically. See [validation and provenance](docs/foundation_validation.md).

Environment check: Docker Compose is available, but `docker info` could not connect because the configured Docker Engine socket does not exist. No engine was started, image pulled or Docker setting changed. Python 3.12.14 is available through the bundled validation runtime; a python3.12 executable is not on PATH. This does not verify a project runtime.

## Planned functionality

1. Create a short URL and return its mapping and `served_by` instance ID.
2. Redirect via an eight-character case-sensitive code, after confirmed click-event publication.
3. Process click events asynchronously and expose eventually consistent total/daily analytics.
4. Accept a CSV report with HTTP 202 and stable job_id; process it via the worker and local event-driven function; save in MinIO; stream the completed CSV through the API.
5. Observe independent component health/readiness and demonstrate API-instance and MongoDB-primary failures.

The project uses **local cloud equivalents**; no AWS account or paid service is required. This is a local teaching deployment, not an internet-ready authenticated service.

## Proposed stack and compatibility

Python **3.12**; FastAPI; RabbitMQ (AMQP 0-9-1); PyMongo with a three-data-bearing-member MongoDB replica set; MinIO and its Python SDK; nginx; Docker/Compose; a Python worker; a local stateless event function; a separate monitoring service; pytest; GitHub Actions. Pika is the proposed AMQP client; its exact API/version is not frozen.

Metadata was checked on December 10: [FastAPI](https://pypi.org/project/fastapi/) and [PyMongo](https://pypi.org/project/pymongo/) currently require Python >=3.11, [Pika](https://pypi.org/project/pika/) >=3.7, [MinIO SDK](https://pypi.org/project/minio/) >=3.9 and [pytest](https://pypi.org/project/pytest/) >=3.10. Python 3.12 satisfies those declared interpreter requirements. This is **not** a completed dependency resolution or runtime compatibility test. Freeze exact package versions and container tags/digests only after resolution, platform/image checks and a smoke test in Part B. Do not deploy mutable `latest` tags. See [FastAPI version guidance](https://fastapi.tiangolo.com/deployment/versions/) and [MongoDB driver compatibility](https://www.mongodb.com/docs/drivers/compatibility/?driver-language=python&python-driver-framework=pymongo).

## Preliminary team roles

| Student | Identity | Independent area |
|---|---|---|
| A | Sofiya Serbina — [vesta-12](https://github.com/vesta-12) | Architecture coordination; API and validation; links/redirects/analytics/report endpoints; broker infrastructure and producers; nginx/two APIs; main Compose orchestration; API/load-balancing tests; architecture docs; joint integration. Largest overall coordination and integration scope. |
| B | Name and GitHub username **TBD — pending confirmation** | Analytics worker; MongoDB replication/schema/indexes/transactions; idempotency and retries; MinIO; serverless CSV function; own tests and technical docs. |
| C | Name and GitHub username **TBD — pending confirmation** | Independent monitoring; health/readiness/dependency checks; CI and gated packaging; integration tests; both failure experiments and evidence; own technical docs. |

Every student must deliver personal code, tests, documentation, task/issue links, meaningful commits and PRs, and at least two substantive reviews of other students' PRs. Student A must not implement B's or C's independent areas on their behalf. Detailed ownership, shared-file rules and agreement status: [team contract](docs/team_contract.md). Tasks and review allocation: [task plan](docs/tasks.md).

## Contract-first gate

Read [OpenAPI 1.0.0](api/openapi.yaml) and [message/function contract 1.0](api/messages.md). The foundation PR must record explicit agreement by **all three real students** before dependent implementation: author acceptance and the other two members' substantive reviews/approvals. A local file, draft PR or AI review is not approval. Later interface changes also require a contract PR and coordinated rollout. **Part B requires explicit user approval as well as this team gate.**

## Planned local startup and shutdown — not executable yet

Prerequisites for future runtime: Docker engine running with Compose, verified CPU-architecture images, sufficient laptop resources and local `.env` values generated outside Git. Python 3.12 is required for host-run project tools; the detected system `python3` is 3.9.6, not the selected application runtime. No Linqo virtual environment or dependencies were created in this phase.

After implementation, the intended startup is:

```sh
docker compose up
```

It must build/start and initialize all dependencies, indexes, replica set, queues and bucket without extra manual steps. A clean-clone rehearsal must complete from README in under ten minutes for the target rubric; this has not been measured. `docker compose down` is the planned normal shutdown and preserves named volumes. Volume deletion is an explicit destructive development reset, not the normal stop procedure. `docker-compose.yml` and `.env.example` do not exist yet.

`PUBLIC_BASE_URL` will configure public links and report URLs; proposed local default is `http://localhost:8080`, not a fictional production domain. Database, RabbitMQ and MinIO credentials must be supplied through environment/secrets. Infrastructure ports stay private except the intended localhost demo entry point.

## Planned end-to-end verification

1. Start from a clean clone with the documented local configuration and one Compose command; wait for actual readiness.
2. Create a link through nginx; capture code, short URL and `served_by`.
3. Repeat metadata requests and observe both API IDs; follow the short link with caching disabled.
4. Poll analytics until the processed click appears; redeliver the same event and verify no extra increment.
5. POST a CSV report with a client UUIDv4 `Idempotency-Key`; verify 202/job_id/Location; replay the same key and verify the same job.
6. Poll report status; download the CSV; compare it to the frozen analytics snapshot and stored object evidence.
7. Inspect monitoring; stop one API, then independently discover/stop the current MongoDB primary; record timing, failures, recovery and CAP explanation.
8. Show real CI test/packaging results, at least eight automated tests, individual PRs and reviews.

These are acceptance steps, not completed results. The test and failure plans are in [architecture](docs/architecture.md) and [tasks](docs/tasks.md).

## Documentation and intended structure

- [Architecture, diagrams, trade-offs and F1–F10 matrix](docs/architecture.md)
- [Team agreement, Git workflow and shared ownership](docs/team_contract.md)
- [Tasks, dependencies and individual reviews](docs/tasks.md)
- [Integration log template and actual activity](docs/integration_log.md)
- [Foundation validation and audit](docs/foundation_validation.md)
- [Draft PR body and reviewer checklist](docs/foundation_pr.md)

The following is the **intended final structure**. Only the documentation/contracts listed above and `.gitignore` are delivered in Part A; missing runtime paths are not empty placeholders.

```text
Linqo/
├── README.md
├── api/
│   ├── openapi.yaml
│   └── messages.md
├── docs/
│   ├── architecture.md
│   ├── team_contract.md
│   ├── tasks.md
│   ├── integration_log.md
│   ├── foundation_validation.md
│   ├── foundation_pr.md
│   └── presentation.pdf
├── services/
│   ├── api/
│   ├── worker/
│   └── monitoring/
├── functions/report_generator/
├── infrastructure/
│   ├── mongodb/
│   ├── rabbitmq/
│   └── minio/
├── nginx/nginx.conf
├── tests/
│   ├── api/
│   ├── worker/
│   ├── functions/
│   ├── monitoring/
│   └── integration/
├── scripts/
├── logs/
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example
└── .gitignore
```

## AI assistance and external components

Codex assisted Sofiya with the Part A repository audit, proposed architecture, API/message schemas, task/ownership documentation and static contract checks. No implementation contribution by Students B or C is claimed. Human agreement, authorship and responsibility remain with the real students, who must understand and explain their own work. Record later AI use honestly in each relevant PR/README update. The technologies above are planned external components; no third-party application implementation was copied in this phase.

## Submission and defense plan

December 12: integration; December 14: failures/quality and personal reviews; December 15: complete docs, logs, 6–8-slide `docs/presentation.pdf`, <=5-minute team presentation and live-demo rehearsal; December 16: repository/ZIP submission and `v1.0-final`; December 17: defense preparation only; December 18: defense with all three students. Confirm the three-person ZIP naming convention with the instructor rather than guessing. Changes after the final tag are not graded. These dates are targets, contingent on actual contract agreement and progress.
