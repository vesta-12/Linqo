# Contract PR: establish Linqo architecture and versioned service contracts

## Project overview

Linqo — Distributed URL Shortener & Analytics Service ("Small links. Big insights.") is a three-student DCC 4441 final project, approved topic T3. This PR establishes the proposed foundation before dependent implementation. Documentation and contracts are in English; agreement was pending at this checkpoint. See the [later register](team_contract.md#agreement-register).

Scope: documentation, declarative contracts and .gitignore only. No API application, worker, database/broker/object-store runtime, function handler, monitoring application, nginx configuration, Compose runtime, CI workflow or frontend is implemented. No runtime success or checkpoint completion is claimed. User main.py and IDE files are excluded.

## Branch foundation and provenance

Base: main, containing only empty initialization commit `103001ff5cc94f7392b773fd1fa4b9af697ac643`. Head: docs/foundation-contract-pr. Main is now the verified GitHub default branch under the explicit Part A.1 authorization.

The original published docs/foundation-contract is preserved at `e677fb69b66bee9baaef6a81d392b78fc01a7a27`. Its two commits were replayed in order using cherry-pick -x: `60a51f5 -> 71e5ad1`, `e677fb6 -> 6bee7ac`. Before current-status documentation updates, the trees matched exactly. The branches now share the empty main ancestor, so all ten foundation files have a genuine review diff. No force push or published-history rewrite was used.

## Architecture decisions

Local cloud equivalents: two stateless Python/FastAPI APIs behind nginx; RabbitMQ; a three-node MongoDB replica set; MinIO; an analytics/report worker; a local event-driven CSV function; independent monitoring. Python 3.12 is proposed; exact package/image versions await compatibility resolution and smoke tests.

- Confirm persistent click publication before redirect; return 503 for failed/uncertain publication, accepting the redirect availability trade-off.
- Atomically commit event deduplication and total/day increments in a MongoDB transaction; acknowledge only after a durable result.
- Expose eventually consistent analytics while keeping each returned snapshot internally consistent.
- Recover MongoDB/RabbitMQ publication gaps using stable report jobs, Idempotency-Key, reconciliation, fenced processing and frozen snapshots.
- Generate deterministic CSV bytes and MinIO keys through an actually invoked local function; no cross-store atomicity or exactly-once delivery claim.
- Separate dependency-independent liveness from real readiness and dependency observations.

## API and message contracts

Public API: OpenAPI 3.0.3, API version 1.0.0, nine operations for links, redirects, analytics, asynchronous report acceptance/status/download and health/readiness. Include input/identifier validation, errors/timeouts, examples, served_by/headers, PUBLIC_BASE_URL, required report request keys and pending/processing/completed/failed lifecycle.

Message/function schema 1.0: click.recorded, report.requested and report.generate; durable topology, persistent messages, mandatory routing, publisher confirms, manual ACK, bounded retries, confirmed quarantine transfer, transaction atomicity, snapshot hash and deterministic CSV result. These are proposed contracts requiring actual three-person agreement.

## Preliminary team roles

| Student | Identity | Independent area |
|---|---|---|
| A | Sofiya Serbina / vesta-12 | Architecture, API, producers/RabbitMQ, nginx/two APIs, shared Compose orchestration, API tests/docs and integration coordination |
| B | Darya Ivaikina / nastoikazhenshen (confirmed later) | Analytics worker, MongoDB/transactions/deduplication, MinIO, report function and own tests/docs |
| C | Evgeniy Kurlykov / ZxZxZ143 (confirmed later) | Independent monitoring, probes, CI/gated packaging, integration/failure tests, evidence and own docs |

Each student must have personal code/tests/docs/tasks/commits/PRs and at least two substantive reviews of another student's PRs. No B/C identity, review, contribution or approval is fabricated.

## Requirements coverage — planned, not runtime verified

| Requirement | Proposed coverage | Owner |
|---|---|---|
| F1 | Versioned API/message contracts and actual contract PR before dependent code | A editorial; all three agree |
| F2 | RabbitMQ/separate worker; report 202 and job_id | A/B |
| F3 | One-command Compose startup and initialization | A; B/C component definitions |
| F4 | Three-member MongoDB replica set and MinIO | B |
| F5 | Two APIs behind nginx with served_by evidence | A |
| F6 | API failure and discovered-current-primary failure; timeline and CAP | C experiments; A/B diagnosis |
| F7 | Worker invokes CSV function in real report flow | B |
| F8 | Tests on every push/PR, at least eight tests, packaging after successful tests and required merge check once configured | C |
| F9 | Validated inputs/IDs, environment/secrets and controlled storage paths | A/B/C |
| F10 | Required docs, task evidence, integration log, later slides/failure logs | A/B/C |
| Three-person monitoring | Separate service with actual health/readiness/dependency checks and own tests/docs | C |

## Actual validation

Static revalidation passed: valid OpenAPI/YAML with nine operations; 57 API example occurrences; five message/function schemas and examples; eight rejected negative/boundary contract samples; consistent snapshot/CSV digests; F1–F10 plus monitoring mapping; 42 tasks with no dependency cycles and six personal review tasks; valid documentation links; whitespace and common-secret checks. The original branch, all original user files and main.py staged/unstaged fingerprints were verified unchanged. All ten foundation files are in the PR diff and public contracts are byte-identical to the original. These are not runtime tests. Docker Compose is available; Docker Engine is currently unavailable at its configured socket. Python 3.12.14 is available through the bundled validation runtime, not python3.12 on PATH. No green application CI, successful startup, runtime integration or measured failover is claimed.

See [validation and historical blocker resolution](https://github.com/vesta-12/Linqo/blob/docs/foundation-contract-pr/docs/foundation_validation.md), [architecture](https://github.com/vesta-12/Linqo/blob/docs/foundation-contract-pr/docs/architecture.md), [team agreement](https://github.com/vesta-12/Linqo/blob/docs/foundation-contract-pr/docs/team_contract.md) and [tasks](https://github.com/vesta-12/Linqo/blob/docs/foundation-contract-pr/docs/tasks.md).

## Pending team agreement

Confirm B/C names/accounts, instructor access, independent scopes, exact contract revision, request-key scope, errors/timeouts/limits, transaction/reconciliation design, monitoring-specific schemas and later dependency/image pins. The author must explicitly accept the final revision; both other real students must review substantively and approve from their own accounts. The empty main setup is not contract approval. Do not merge this PR or begin Part B without the required real agreement and explicit authorization.

## Reviewer checklist

- [ ] All three identities, roles and independent code/test/doc scopes are confirmed.
- [ ] Author accepts this exact revision; both other students personally review and approve.
- [ ] API fields, errors, headers, URL/ID validation and examples match the shared scenario.
- [ ] Queue schemas/topology, confirmations, retry/quarantine and ACK semantics agree.
- [ ] Click deduplication and aggregate updates commit atomically; crash cases are understood.
- [ ] Report acceptance/replay, reconciliation, leases, frozen snapshots and function results agree.
- [ ] Independent monitoring, real readiness and both failure experiments have clear owners.
- [ ] Every F1–F10 row distinguishes proposed design from implemented/verified results.
- [ ] Static validation and environment limitations are understood; no evidence is fabricated.
- [ ] Each student has at least two substantive foreign-PR review tasks.
- [ ] Implementation remains blocked until the contract gate and explicit Part B approval.

This PR is prepared for genuine team review and must remain unmerged until the required agreement. No other student's approval is supplied by Codex.
