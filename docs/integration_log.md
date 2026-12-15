# Integration log

**No runtime integration has been performed in Part A.** No API, broker, worker, function or monitoring success is claimed. Dates for December 2/4/8 checkpoints must not be reconstructed as completed activity.

## Actual foundation activity

December 10, 2026: Sofiya's authorized Codex session inspected the existing local Linqo repository, confirmed origin, preserved user-owned main.py/index changes and prepared proposed documentation/contracts on docs/foundation-contract. Students B/C did not participate in this session and are not credited with review or implementation. This is foundation work, **not** a joint integration result. The foundation commit was published to docs/foundation-contract; the initial draft PR creation failed because main did not exist at that time. This was a publication blocker, not contract agreement; its later Part A.1 resolution is recorded below. Static checks and limitations are recorded in [foundation validation](foundation_validation.md).

## Part A.1 foundation maintenance — actual activity

December 10, 2026: under Sofiya's explicit authorization, Codex created a genuinely empty main baseline, published it and verified main as the GitHub default. The two foundation commits were replayed in order with cherry-pick -x into docs/foundation-contract-pr in a separate worktree. Before documentation updates, its tree matched the original foundation tree exactly. The original PyCharm branch/files/index were not switched or rewritten. This is Git/documentation maintenance, not runtime integration, a team review or another student's contribution. The new review branch was pushed and [contract PR #1](https://github.com/vesta-12/Linqo/pull/1) was created OPEN (not draft) from docs/foundation-contract-pr into main. It is unmerged with no reviews/approvals at verification. Actual static/environment/publication outcomes are recorded in foundation_validation.md.

## Runtime integration records

Append only after an actual check, using the following fields; do not fill planned work as if it occurred.

| Date and time (with timezone) | Integrated components | Actual participants and personal actions | Problem | Resolution | Verification command and observed result | Evidence / PR link |
|---|---|---|---|---|---|---|
| 2026-12-15, Asia/Almaty | Branches of A and B, startup fixes, CI | Student C, Kurlykov Yevgenii (ZxZxZ143), ordered the integration; Claude merged and checked it. A and B did not take part | CRLF line endings broke the MongoDB start script on Windows; parallel builds of one image collided; the MinIO setup ran out of memory | `.gitattributes`, one builder for the API image, a higher memory limit | Start from a clean clone, then `tests/e2e/check_stack.py`: passed | [PR 9](https://github.com/vesta-12/Linqo/pull/9), [PR 10](https://github.com/vesta-12/Linqo/pull/10) |
| 2026-12-15, Asia/Almaty | Monitoring with all components | Same | The report function created a new S3 session per request, and its readiness check timed out | One shared session | `tests/e2e/check_stack.py`, which also checks that monitoring sees every component up: passed locally and in CI | [Monitoring](monitoring.md), [CI run](https://github.com/vesta-12/Linqo/actions/runs/49556559282) |
| 2026-12-15 20:04 Asia/Almaty (15:04 UTC) | Full system with api-2 stopped | Same | An earlier run showed 3.7 s of 502 for all requests while the other API was healthy | nginx closes idle connections before the API does | `failure_experiments.py api`: passed | [Report](failure_experiments.md), [timeline](../logs/experiments/20261215T150405Z_api/timeline.md) |
| 2026-12-15 20:05 Asia/Almaty (15:05 UTC) | Full system with the primary, mongo3, killed | Same | About 10 s of 503 during the election, as expected | mongo2 was elected; mongo3 returned as a secondary | `failure_experiments.py mongodb`: passed, no confirmed data lost | [Report](failure_experiments.md), [timeline](../logs/experiments/20261215T150505Z_mongodb/timeline.md) |

For a failure experiment also record the discovered target/primary before stopping, baseline, stop/start commands, first failing request, election/readiness observations, recovery, acknowledged data verification, relevant timestamps, CAP explanation and sanitized evidence paths. An API failure and a MongoDB primary failure are separate experiments. Do not invent elapsed times; derive them from captured timestamps.
