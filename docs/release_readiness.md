# Release readiness · December 17, 2026

[Final integration #11](https://github.com/vesta-12/Linqo/pull/11) preserves all three contributors. See [current agreement](team_contract.md#agreement-register), [ABET](abet_evidence.md), [protection](ci.md#required-check), [presentation](presentation.pdf) and [defense](defense_demo.md). Match the peeled final tag to the merge SHA, [main push](https://github.com/vesta-12/Linqo/actions/workflows/ci.yml?query=branch%3Amain+event%3Apush) and image artifact. The pre-merge record cannot certify a future SHA.

On December 17, the assertion fixes and new transport regression raised the local non-integration count to 349. See the [integration log](integration_log.md) and [offline reanalysis of both December 16 timelines](../logs/release-20261217/replay.json). The approved slides describe the earlier run. Product services and retry logic were unchanged during finalization.

## Historical baseline · December 16, 2026

**Candidate only.** GitHub and `git ls-remote` showed `main` at `103001ff5cc94f7392b773fd1fa4b9af697ac643` with an empty tree. No releases, tags, main workflow runs, protection or effective rules were found at audit time. PRs 1–4 and 6–10 were open, including draft 7. Only [5](https://github.com/vesta-12/Linqo/pull/5) was merged, into `feature/url-shortening-redirects`. Its merge tree `c2ad6a1` matches `87b40fd` exactly.

The candidate started from that main commit and fast-forwarded **only the new branch** to [PR 10](https://github.com/vesta-12/Linqo/pull/10) at `f8d5d92`. This contains the original contract PR, A through `d3808fd`, B through `9fb6a7d` (including the earlier storage branch), C's startup fix `d1b148d` and integration work. The separate #5 merge commit is absent but its content is present. Do not re-merge the earlier branches. Compare [the release delta](https://github.com/vesta-12/Linqo/compare/f8d5d92...fix/final-submission-readiness) separately from the whole project diff against main.

## Requirement traceability

PASS denotes a verified technical scenario on this candidate. Later evidence is linked above. [Run data](../logs/release-20261216/) and the [integration log](integration_log.md) identify distinct checks. Prior branch runs alone are insufficient.

| ID | Status at local audit | Owner | Implementation | Verification and evidence |
|---|---|---|---|---|
| F1 | PASS · policy agreement Dec 17 | A with B/C | [REST](../api/openapi.yaml), [messages](../api/messages.md), [observer](../api/monitoring.yaml) | Both specs validated, [11 snapshots](../scripts/check_contract_snapshots.py), five message examples and [live interfaces](../logs/release-20261216/interfaces.json) |
| F2 | PASS | A/B | [acceptance](../services/api/app/reports.py), [consumers](../services/worker/main.py) | `test_atomic_idempotency_across_both_real_api_instances`, [live 202 and UUID](../logs/release-20261216/live.json) |
| F3 | PASS | A with B/C fragments | [default Compose](../docker-compose.yml) | `docker compose up`, [clock and service states](../logs/release-20261216/startup.json), `tests/e2e/check_stack.py` |
| F4 | PASS | B | [replica set](../infrastructure/mongodb/), [bucket](../infrastructure/minio/) | [storage smoke](../tests/storage/smoke.py), [before](../logs/release-20261216/before.json) and [after](../logs/release-20261216/after.json) recreation |
| F5 | PASS | A | [gateway](../nginx/nginx.frontend.conf) | `test_real_end_to_end_persistence_and_load_balancing` plus both identities in [live redirects](../logs/release-20261216/live.json) |
| F6 | PASS with measured errors | C harness, A-directed rerun | [experiment runner](../tests/experiments/failure_experiments.py) | `api_experiment` and `mongodb_experiment`, [API](../logs/experiments/20261216T121716Z_api/summary.json), [MongoDB](../logs/experiments/20261216T121801Z_mongodb/summary.json), [CAP](architecture.md) |
| F7 | PASS local emulation | B | [invocation and verification](../services/worker/report_consumer.py), [function](../services/report_generator/) | `test_live_repeat_and_checksum`, [actual object](../logs/release-20261216/before.json), [function outage and recovery](../logs/release-20261216/recovery.json) |
| F8 | PASS at 298d333 | C with A startup correction | [Workflow](../.github/workflows/ci.yml) | [Push including package](https://github.com/vesta-12/Linqo/actions/runs/49796239396) and [PR](https://github.com/vesta-12/Linqo/actions/runs/49796317069). Verify main independently. |
| F9 | PASS scoped checks | A/B/C | [URL validation](../services/api/app/urls.py), [events](../services/worker/events.py), [exclusions](../.gitignore) | `test_real_request_log_privacy`, `test_invalid_or_missing_key_never_persists`, S3 denial check, scan limitations below |
| F10 | PASS · PDF added Dec 17 | A/B/C | [README](../README.md), [architecture](architecture.md), [tasks](tasks.md), [log](integration_log.md) | [ABET links](abet_evidence.md), [defense and packaging](defense_demo.md). Presentation remains a separate blocker for submission. |
| Independent monitoring | PASS | C, A UI correction | [probes](../services/monitoring/probes.py), [System](../frontend/src/pages/System.tsx) | `test_readyz_turns_503_when_observations_go_stale`, [partial readiness regression](../frontend/tests/unit/system.test.tsx), eight live observations and two failure transitions |

## Reproduction and evidence

The measured clean Git worktree was `4deb13e93db2b4b3398e7724a59addfb364b2401`. Subsequent edits add the browser harness, records and documentation and remove trailing whitespace only, including in an existing health source and historical transcript. [Original transcript](https://github.com/vesta-12/Linqo/blob/f8d5d92/logs/adversarial-review/after.txt). The prototype used macOS ARM64, Docker 29.9.2, Compose 5.6.1 and Python 3.12.14. The checkout and named volumes were fresh. Docker had cached layers. The clock excludes installing Docker and fetching the repository.

Follow [README](../README.md). The audit selected project `linqo-rc-161226`, HTTP port 18086, matching loopback base URL, management 15686 and optional Grafana 13086 to isolate the earlier preview. The old bare Compose model contained only RabbitMQ. Now a single include loads the original overlays and both ignored env files. Isolated fixtures select `docker-compose.broker.yml`. The default model and explicit full wrapper returned identical services, networks and volumes. Initialization and config took 0.487 s. After launch, API readiness took 61.748 s and all monitoring observations were up by 63.176 s. The full clock was 65.418 s with 12 healthy containers and four successful initializers.

[Browser acceptance](../frontend/tests/release/live.mjs) started on empty collections. Twelve redirects produced twelve publications, deliveries, ACKs and distinct committed markers. Both APIs served requests. MongoDB and the downloaded CSV agreed on 12 clicks. The browser saw processing and completed, with the first completed poll at 1,018 ms and a server timestamp difference of 455 ms. Pending was separately observed in the broker outage. The worker recorded one claim and completion. Object bytes, size, SHA-256 and snapshot metadata matched. The generator runs privately and does not emit a per-request access log. Verification uses the worker's checked response, object and controlled outage. `docker compose down` then `docker compose up -d` preserved all five named volumes, data and the report.

Run `python3 tests/experiments/failure_experiments.py api --project linqo-rc-161226 --base-url http://127.0.0.1:18086` only for this isolated project. Then use `mongodb` in place of `api`. The second summary records a dirty tree because the first experiment wrote untracked evidence. No runtime source changed between runs.

- 447 HTTP 200 responses and two 502s in 449 reads, including one 502 during restart. Longest success gap 264 ms. See [API timeline](../logs/experiments/20261216T121716Z_api/timeline.md).
- Dynamic primary mongo1 was killed. Mongo3 was elected, mongo1 rejoined as secondary. Successful writes were 10.910 s apart across the outage. Writes had 117 successes and 19 errors, reads 290 and 49, redirects 117 and 19. All errors were 503. All 117 acknowledged links were readable and the click count stabilized at 117. See [MongoDB timeline](../logs/experiments/20261216T121801Z_mongodb/timeline.md).
- [Additional observations](../logs/release-20261216/recovery.json) are controlled operational checks, not more pytest cases. Ten concurrent POSTs with one key produced one job. Two MinIO-related retries recovered. Killing the worker during a generator outage led to a new fenced claim and completion. With RabbitMQ stopped, 503 left a pending job that was republished and completed without a second POST.

## Regression and limits

[Verification summary](../logs/release-20261216/checks.json). Use the README commands. The original fixture browser suite is distinct from live acceptance. The first partial-readiness unit test reproduced incorrect UI copy, then passed after explicit readiness checks. The first additional schema sweep got HTTP 503 on a completed download. Six subsequent reads of the same object returned 200 from both APIs. A new complete sweep passed without weaker assertions. The API logs showed slow requests but did not identify a unique root cause. Keep this as a transient availability risk. There is no guarantee of uninterrupted downloads.

A signature and path review covered tracked files, reachable Git blobs and commit messages. Test URIs, public placeholders, code references, verification prose and synthetic canary strings produced matches. No genuine credential was identified. Current private values were checked against tracked content and the frontend build. The image build contexts restrict copied sources. Monitor access to the broker is shared, the function has no database or AMQP secret, and the API object reader failed a forbidden write. Application access logs omit destinations. Docker administrators can inspect configuration. This is not an exhaustive binary, historical artifact or vulnerability assessment. npm audit and a no-resolution pip-audit of the hashed test lock reported no known issues in their scope. Windows wheel resolution and hash checks were performed for CPython 3.12 x64 on macOS, without native Windows execution.

## Release checks

The [defense guide](defense_demo.md) includes the exact commands for checking the final tag, CI and archive. Sofiya is responsible for the university submission. Branch evidence alone does not certify delivery.
