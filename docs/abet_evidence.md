# ABET evidence at the release audit

Snapshot on December 16, 2026. Use the evidence below to locate each student's work. Code presence does not establish an oral defense, collaboration or consent.

## PI 5.1 · individual contribution

| Student and assigned work | Implementation and representative commits | Authored verification and technical record | PRs |
|---|---|---|---|
| Sofiya Serbina, `vesta-12` · A00–A18 | [API](../services/api/app/), [RabbitMQ](../services/api/app/messaging.py), [gateway](../nginx/), [frontend](../frontend/src/), [Compose](../docker-compose.yml) · [links](https://github.com/vesta-12/Linqo/commit/9525fd0), [reports](https://github.com/vesta-12/Linqo/commit/ce25c91), [UI](https://github.com/vesta-12/Linqo/commit/cd5daf9), [default startup](https://github.com/vesta-12/Linqo/commit/6236341) | [API](../tests/api/), [integration](../tests/integration/), [browser](../frontend/tests/browser/), [architecture](architecture.md), [frontend](frontend.md) | [1](https://github.com/vesta-12/Linqo/pull/1), [2](https://github.com/vesta-12/Linqo/pull/2), [3](https://github.com/vesta-12/Linqo/pull/3), [4](https://github.com/vesta-12/Linqo/pull/4), [5](https://github.com/vesta-12/Linqo/pull/5), [6](https://github.com/vesta-12/Linqo/pull/6), [7](https://github.com/vesta-12/Linqo/pull/7) |
| Darya Ivaikina, `nastoikazhenshen` · B01–B12 | [Worker](../services/worker/), [database](../infrastructure/mongodb/), [objects](../infrastructure/minio/), [function](../services/report_generator/) · [replication](https://github.com/vesta-12/Linqo/commit/630c588), [deduplication](https://github.com/vesta-12/Linqo/commit/430ab5e), [claims](https://github.com/vesta-12/Linqo/commit/39beadc), [conditional PUT](https://github.com/vesta-12/Linqo/commit/0c4e659) | [storage](../tests/storage/smoke.py), [transactions](../tests/worker/check_clicks.py), [leases](../tests/worker/check_reports.py), [generator](../tests/worker/check_generator.py), [handoff](worker_storage_serverless.md) | [8](https://github.com/vesta-12/Linqo/pull/8) |
| Kurlykov Yevgenii, `ZxZxZ143` · C01–C12 | [Monitoring](../services/monitoring/), [workflow](../.github/workflows/ci.yml), [System data](../frontend/src/lib/monitoring.ts) · [CI](https://github.com/vesta-12/Linqo/commit/bdd3217), [probes](https://github.com/vesta-12/Linqo/commit/a87fe70), [experiments](https://github.com/vesta-12/Linqo/commit/148f27e), [outage correction](https://github.com/vesta-12/Linqo/commit/e368448) | [monitor tests](../tests/monitoring/), [experiment tests](../tests/experiments/), [full stack](../tests/e2e/check_stack.py), [monitoring](monitoring.md), [failure report](failure_experiments.md) | [9](https://github.com/vesta-12/Linqo/pull/9), [10](https://github.com/vesta-12/Linqo/pull/10) |

[Tasks and original targets](tasks.md) · [integration records](integration_log.md). At the integrated parent `f8d5d92`, `git shortlog -sn f8d5d92` shows 26 commits as `sofiyaserbina`, 10 as `nastoikazhanshen` and 17 as `ZxZxZ154`, including initialization and merges. The last two Git display names differ from the GitHub logins. GitHub attributed [9fb6a7d](https://github.com/vesta-12/Linqo/commit/9fb6a7d) and [f8d5d92](https://github.com/vesta-12/Linqo/commit/f8d5d92) to the corresponding PR owners. No identity changes or credit by volume. The additional candidate corrections are Codex-assisted changes in A's branch.

## PI 5.2 · coordination and review

GitHub review objects, inline comments and PR discussions were checked across PRs 1–10. The only substantive foreign review found was [B's December 11 review of PR 5](https://github.com/vesta-12/Linqo/pull/5#pullrequestreview-6297416837), state COMMENTED. It discusses preserving worker progress, ten same-key submissions, broker recovery and the possibility of `accepted_at` remaining null. The candidate clarifies this in [data integration](data_integration_contract.md) and [message policy](../api/messages.md). This is a documentation response. No formal approval or additional student code change is inferred.

| Reviewer | Confirmed / still required | Personal review opportunities while PRs are open |
|---|---|---|
| A | 0 / 2 | [8](https://github.com/vesta-12/Linqo/pull/8) transaction boundaries and immutable objects, [10](https://github.com/vesta-12/Linqo/pull/10) readiness, retries and failure assertions |
| B | 1 / 1 | [10](https://github.com/vesta-12/Linqo/pull/10) lease recovery, stale reads and the CI storage checks |
| C | 0 / 2 | [4](https://github.com/vesta-12/Linqo/pull/4) nginx and confirmed redirects, [8](https://github.com/vesta-12/Linqo/pull/8) function integrity and duplicate events |

Students must inspect actual diffs and relevant tests, post their own reasoning and record resolutions with links. If a PR closes, review a genuine open change by another author. No retrospective approvals, self-reviews or automated review reports count here. Resolve the revised contract separately with all three people.

- A supplied the contracts, producer integration and handoff. The release rerun was executed with Codex at A's request. It does not prove personal console actions during C's earlier experiment.
- B's [handoff](worker_storage_serverless.md), [acceptance records](../logs/final-acceptance/) and PR 5 review provide integration evidence. Earlier three-attempt results apply only to that build.
- C's history includes application and foundation integration (`c8cd1c6`, `27462fe`). C reported a joint December 15 run. The [log](integration_log.md) distinguishes C's operation from roles assigned to A and B. Individual actions by A and B during that run remain unverified.
- The foundation PR predates implementation, but approvals and merge before dependent development cannot be established. A report of informal agreement is not a recorded approval. The candidate preserves the history and requests review of already implemented behavior. Course registration, group identifier and early checkpoints need separate records.

## G4 · individual defense

Each person should demonstrate their own code, one failure path and one test. A can explain a lost confirm and a same-key retry. B can trace transaction deduplication and rejection of an expired lease. C can explain freshness versus availability and the measurement window for write recovery. Rehearsal and individual defense remain personal actions.
