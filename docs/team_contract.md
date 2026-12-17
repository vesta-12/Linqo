# Team contract and actual ownership

**DCC 4441 · ICT4401-ENG-1 · December 17, 2026.** The owner confirmed the official roster, roles and current delivery policy. See the [agreement register](#agreement-register) and [individual reviews](abet_evidence.md). The original December 10 workflow is retained for comparison.

## Roster and ownership

| Student | Name / GitHub | Primary ownership | Required personal evidence |
|---|---|---|---|
| A | Sofiya Serbina / vesta-12 | **System Architecture, Core Platform & Frontend**. System architecture; FastAPI endpoints and request validation; links and redirects; producers and RabbitMQ topology; nginx/two APIs; main Compose; API/load-balancing tests; coordination | Own code/tests/docs, tasks/PRs/commits and at least two substantive foreign-PR reviews |
| B | Darya Ivaikina / nastoikazhenshen | **Data, Asynchronous Processing & Serverless**. Worker and aggregation; MongoDB three-node replica set, data/index design and idempotency; MinIO; local report function; retries/acknowledgments; own tests/docs | Same evidence in B's independent technical area |
| C | Evgeniy Kurlykov / ZxZxZ143 | **Integration, Monitoring & Reliability**. Independent monitoring, real health/readiness/dependency checks; CI/gated packaging; integration tests; both failure experiments, recovery and evidence; own tests/docs | Same evidence in C's independent technical area |

Student A also owns the React workspace and release coordination. Student B's data/function work is also substantial and must be reviewed for deadline feasibility. Task counts/commit counts are not workload or grading thresholds. Rebalance only through a documented agreement that preserves each student's independent code, tests and docs. A must not deliver B/C's implementations under their names. Assistance and joint debugging are logged with actual participants.

## Shared files and interfaces

| File or area | Designated owner | Required coordination |
|---|---|---|
| README.md; docs/team_contract.md; docs/tasks.md | A | B/C confirm personal roles, tasks and agreement |
| docs/architecture.md; public api/openapi.yaml | A | B reviews data/function semantics; C reviews probes, failure and integration semantics; all three agree on contracts |
| api/messages.md | A, editorial owner | B co-designs consumer/data/function semantics; C checks observability; all three agree |
| docker-compose.yml; .env.example; .gitignore | A | B supplies MongoDB/MinIO/worker/function definitions; C supplies monitoring/CI requirements; each edits only coordinated sections |
| infrastructure/rabbitmq/; nginx/; services/api/; tests/api/ | A | B reviews message topology; C reviews readiness/failure hooks |
| infrastructure/mongodb/; infrastructure/minio/; services/worker/; services/report_generator/; functions/; tests/worker/; tests/storage/ | B | A coordinates client contracts, configuration names and Compose interfaces |
| services/monitoring/; tests/monitoring/; tests/integration/; .github/workflows/; logs/ | C | A/B expose agreed probes; all participate in evidence collection |
| docs/integration_log.md; docs/presentation.pdf | C, consolidation owner | Every contributor records or reviews their own factual participation; A coordinates the architecture narrative; B verifies data semantics |
| scripts/ | C, coordination owner | Component-specific scripts retain their component owner; no unreviewed shared runtime changes |

Directory ownership is responsibility, not permission to impersonate another author. New shared files get one owner in tasks.md before implementation.

## Contract-first workflow and implementation gate

The following is the original process. In practice the implementation proceeded after reported informal agreement. PR #10 includes the contract history and the team implementations. No earlier merge or formal consent on #1 can be established. The release PR documents current policy and review. Later agreement cannot establish earlier approvals.

1. Review the foundation PR from `docs/foundation-contract-pr` into `main`. Part A.1 explicitly authorized an empty initial main baseline and default-branch setup. The original `docs/foundation-contract` and its published commits remain unchanged; the review branch replays them with provenance. At foundation setup, main had no contract or runtime files.
2. Confirm the actual roster, roles, topic, instructor repository access, local variant, public API/message/function/probe contracts and version policy.
3. The PR author records explicit acceptance of the final contract revision. Both other students review substantively and approve from their own accounts. GitHub does not allow an author to self-approve; author acceptance plus the two other approvals records all three students' agreement.
4. Resolve discussions and record the exact approved revision/PR. A draft PR or AI-generated review is not agreement.
5. Merge only through the team's authorized process. Part A does not perform this merge. Begin dependent Part B work only after the team gate and explicit user approval.

The original missing-main blocker was resolved by the explicit Part A.1 authorization: main initially contained only an empty initialization commit and shared ancestry with the new review branch. This authorization does not approve the contracts, authorize merging the PR, permit implementation or supply another student's agreement. The historical failure and resolution are preserved in foundation_validation.md.

Contract changes require their own PR before affected implementation, version impact, examples/errors/timeouts, compatibility/migration notes, all three members' agreement and an integration-test plan. Announce accepted changes to producers/consumers and record resulting integration work.

## Git, PR and review rules

- Use one shared repository and personal accounts. Work in feature branches, never force-push or rewrite another person's work. Preserve unrelated local changes and staging.
- Use English code, comments, documentation, task titles and meaningful commit/PR messages. Explain decisions rather than manufacturing tiny commits for volume.
- Every change goes through a PR linked to a task/issue, with scope, tests performed, limitations and doc changes. Each member owns code, tests and docs in a traceable area.
- Each student performs at least **two substantive reviews of other members' PRs**, recorded separately in tasks.md. Review concrete contract/code/test issues and show how the discussion was resolved. `Looks good` alone is insufficient. Authors do not approve their own PRs.
- CI runs on branch pushes and PRs with push packaging after tests. Require All tests passed on main. Protection was absent on December 16 and verified on December 17. See [CI](ci.md).
- Never fabricate names, authorship, approvals, reviews, issue numbers, CI results, communication, integration evidence or checkpoint dates. Never change Git identity to simulate another student.

## Definition of Done

A task is done only when its expected result is delivered, meaningful appropriate tests pass, docs reflect actual behavior, validation/limitations are reported, its PR has real review, relevant CI is green when available, and the task links to evidence. Runtime integration is done only after a reproducible joint check with actual participant actions in the log. A document proposal does not prove runtime readiness. Secrets stay out of Git; validate inputs and identifiers. Every student must be able to explain every line of their own area and the full end-to-end trade-offs.

## Communication and integration

Coordinate at least weekly through issues/PRs or dated notes in tasks.md. During the compressed December 10–16 implementation, propose daily short coordination; meetings are not presumed to have occurred. Record actual decisions, participants, task transfers and blockers. Freeze contracts first, then integrate in small reviewed increments. A coordinates API-to-broker integration; B coordinates worker-to-data/function integration; C coordinates system checks and failure rehearsals. All three jointly verify the final scenario from a clean clone.

## Agreement register

On December 17, 2026, Sofiya Serbina confirmed directly during release preparation that all three students reviewed and agreed to [delivery policy 1.1](../api/messages.md) with wire schema 1.0. This is an owner attestation. The public record below distinguishes it from each student's GitHub review state.

| Participant | Evidence for the current policy |
|---|---|
| Sofiya Serbina | Author of [PR #11](https://github.com/vesta-12/Linqo/pull/11). Confirmed agreement for the team on December 17. No self-approval. |
| Darya Ivaikina | [APPROVED](https://github.com/vesta-12/Linqo/pull/11#pullrequestreview-6391141841) on December 17. Explicit policy agreement and DLQ count observation. |
| Evgeniy Kurlykov | [COMMENTED](https://github.com/vesta-12/Linqo/pull/11#pullrequestreview-6389468368) on December 17. Verified implementation against the text. Agreement is reported by Sofiya. No separate GitHub approval is attributed to him. |

The team reports agreement on the original contracts before development. The formal sequence proposed above, including two GitHub approvals on [PR #1](https://github.com/vesta-12/Linqo/pull/1) before implementation, could not be established. The project owner authorized the reviewed final integration through #11. Today's review does not backdate a vote or establish separate approval of every earlier API change. Instructor access, registration and early checkpoint attendance are outside this Git record.
