# Draft PR: docs: define Linqo foundation and versioned contracts

## Summary

Define the proposed contract-first foundation for Linqo, approved topic T3, before dependent implementation. Add the public API, RabbitMQ/function interfaces, architecture, ownership, task/review plan and honest integration/validation records. Protect local secrets/IDE artifacts without excluding required future failure evidence.

This is **Part A only**. No FastAPI app, worker, database/broker/object-store runtime, function handler, monitoring app, nginx configuration, Compose file or CI workflow is implemented. Existing user main.py changes are excluded from this commit.

## Requirements covered

- F1: proposed versioned OpenAPI/message contracts and real three-person agreement gate.
- F2–F9 and three-person monitoring: explicit architecture/ownership/verification plans, not runtime completion.
- F10: README, architecture, tasks and integration record foundations; slides/evidence remain future work.
- Individual work: independent A/B/C code/test/doc areas and two substantive foreign-PR review tasks per member; real identities/approvals pending.

## Architecture decisions

Local cloud equivalents: two stateless APIs behind nginx; RabbitMQ; three-member MongoDB replica set; MinIO; analytics/report worker; a real event-driven local CSV function; independent monitoring. Majority writes and transactional click deduplication; eventually consistent analytics. Confirm click publication before redirect, accepting reduced redirect availability. Recover report publication gaps with stable jobs, request-key idempotency, reconciliation and frozen snapshots. No cross-system atomicity or exactly-once delivery claims.

## Contract changes

Propose API 1.0.0/OpenAPI 3.0.3 and message/function schema 1.0. Include identifiers, validation, errors/timeouts, served_by/headers, global Idempotency-Key, report lifecycle, topology, confirmations, durable ACK policy, bounded retries, confirmed quarantine transfer, transaction atomicity and deterministic CSV storage.

## Validation

See [actual foundation validation](foundation_validation.md) for performed commands and outcomes. Static contract checks do not count as implemented runtime tests. No green CI, startup, integration, failover timeline or team approval is claimed.

## Items requiring agreement

Confirm B/C names/accounts, instructor access, independent scopes, exact contract revision, global request-key scope, error/status semantics, timeout/size limits, transaction and reconciliation design, monitoring-specific schemas and later dependency/image pins. Remote main must exist before this can target it. The Part A author must not create/merge main or approve for other students.

## Reviewer checklist

- [ ] All three real identities and responsibilities are confirmed.
- [ ] Author explicitly accepts this exact contract revision; both other members review and approve personally.
- [ ] Public API fields/errors/headers and examples match the shared scenario.
- [ ] Click deduplication/counters commit atomically and failure windows are understood.
- [ ] Report request keys, pending reconciliation, leases, snapshots and function outputs agree.
- [ ] Monitoring, true readiness and both failure experiments have clear owners.
- [ ] Every member has own code/tests/docs/tasks and two substantive foreign-PR reviews planned.
- [ ] F1–F10 and monitoring matrix distinguish planned from verified coverage.
- [ ] Static validation and limitations have been read; no fabricated historical evidence.
- [ ] Runtime implementation remains blocked until agreement/merge and explicit Part B authorization.

Keep this PR in draft until unresolved organizational/contract decisions are recorded. Do not merge automatically.
