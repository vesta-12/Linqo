# Task plan and contribution record

Prepared December 10, 2026. Targets use the course calendar, timezone **Asia/Almaty**. B/C identities and all-person agreement are pending. No issue/PR numbers have been created here. Owner labels are preliminary responsibility assignments, not claims of participation. Prior December 2/4/8 checkpoints are **unverified/past**, not completed retroactively.

**GATE** = real confirmed roster + agreed team contract + contract PR accepted by all three and merged + explicit user authorization for Part B. Every implementation task depends on GATE transitively even when omitted for readability. Same-day targets require early agreement and coordination; if the gate slips, record actual dates/status and escalate schedule risk rather than bypassing it.

December 10: foundation/agreement. December 11: parallel owned implementation. December 12: full integration. December 13: tests/corrections/reviews. December 14: failure experiments/quality. December 15: documentation/slides/defense rehearsal. December 16: final submission/tag. December 17: preparation only; December 18: defense. No runtime work begins in Part A.

| ID | Task | Owner | Expected result | Priority | Dependencies | Target deadline | Status | Issue / PR / evidence link |
|---|---|---|---|---|---|---|---|---|
| A00 | Audit existing repository and tools | A | Correct root/origin, preserved user changes, factual tool report | P0 | None | 2026-12-10 | Performed; main.py/index preserved | [Foundation commit](https://github.com/vesta-12/Linqo/commit/60a51f5734af4b19f0f4e64d4ba4c26eedc90f37) |
| A01 | Prepare foundation and contract PR | A | Versioned API/message/function proposals, roles and architecture | P0 | A00 | 2026-12-10 | PR open; team agreement pending | [Foundation commit](https://github.com/vesta-12/Linqo/commit/60a51f5734af4b19f0f4e64d4ba4c26eedc90f37); [Contract PR #1](https://github.com/vesta-12/Linqo/pull/1) |
| A02 | Confirm roster and contract agreement | A | Real B/C identities, three-person acceptance, instructor access and contract PR evidence | P0 | A01; B01; C01 | 2026-12-10 | Pending | Pending — not created/linked |
| A03 | Resolve and pin API dependencies | A | Python 3.12 compatible lock/pins and verified API image | P0 | GATE | 2026-12-11 | Planned | Pending — not created/linked |
| A04 | Implement links API and validation | A | 201/create and 200/lookup with unique codes, URL/ID/error rules | P0 | GATE; A03; B02 | 2026-12-11 | Planned | Pending — not created/linked |
| A05 | Implement broker topology and producers | A | Durable queues, routing, mandatory publication and confirms | P0 | GATE; A03 | 2026-12-11 | Planned | Pending — not created/linked |
| A06 | Implement redirect and click producer | A | 302 only after confirmed event; 503 on failure/uncertainty | P0 | A04; A05 | 2026-12-11 | Planned | Pending — not created/linked |
| A07 | Implement analytics and report endpoints | A | Snapshot analytics; durable key/job acceptance; status and CSV download | P0 | A04; A05; B02; B05; B06 | 2026-12-12 | Planned | Pending — not created/linked |
| A08 | Implement API probes and configuration | A | Dependency-independent health; actual MongoDB/RabbitMQ readiness; PUBLIC_BASE_URL | P0 | A04; A05; C02 | 2026-12-11 | Planned | Pending — not created/linked |
| A09 | Implement nginx and two APIs | A | Two identities, safe upstream behavior, bounded timeouts | P0 | A06; A08 | 2026-12-12 | Planned | Pending — not created/linked |
| A10 | Assemble main Compose and environment template | A | One-command build/start using B/C supplied component definitions, no secrets | P0 | B02; B06; C03; A09 | 2026-12-12 | Planned | Pending — not created/linked |
| A11 | Write API functional negative and boundary tests | A | Create/validation/404/report-key/confirm-failure behaviors covered | P0 | A06; A07 | 2026-12-13 | Planned | Pending — not created/linked |
| A12 | Verify load balancing and API documentation | A | Two served_by values and accurate API/architecture instructions | P0 | A09; A11 | 2026-12-13 | Planned | Pending — not created/linked |
| A13 | Review B worker transaction PR substantively | A | Concrete review of atomic deduplication, crash window and tests | P0 | B03 PR available | 2026-12-13 | Planned | Pending — not created/linked |
| A14 | Review C monitoring PR substantively | A | Concrete review of dependency/timeout/stale checks and tests | P0 | C03 PR available | 2026-12-14 | Planned | Pending — not created/linked |
| A15 | Join full integration and resolve API defects | A | Personal API/broker actions in actual integration log | P0 | A10; B07; C05 | 2026-12-12 | Planned | Pending — not created/linked |
| A16 | Finalize README architecture and AI disclosure | A | Documentation reflects real results, limits, roles and external/AI use | P0 | A15; C08 | 2026-12-15 | Planned | Pending — not created/linked |
| A17 | Coordinate final release and submission | A | Verified ZIP/repo submission and v1.0-final on approved final revision | P0 | A16; B12; C12; all real approvals | 2026-12-16 | Planned | Pending — not created/linked |
| B01 | Confirm identity scope and proposed data/function contracts | B (identity TBD) | Real personal acceptance and substantive contract review | P0 | A01 | 2026-12-10 | Pending | Pending — not created/linked |
| B02 | Implement MongoDB replica set schemas and indexes | B (identity TBD) | Three data-bearing members, auth/volumes, majority clients and required indexes; supply Compose definitions | P0 | GATE | 2026-12-11 | Planned | Pending — not created/linked |
| B03 | Implement transactional click analytics worker | B (identity TBD) | Deduplication + total/day increments atomic; ACK only after durable outcome | P0 | B02; A05 | 2026-12-11 | Planned | Pending — not created/linked |
| B04 | Implement worker retries and quarantine | B (identity TBD) | Bounded retries, confirmed dead-letter transfer and no loss on failed transfer | P0 | B03 | 2026-12-12 | Planned | Pending — not created/linked |
| B05 | Implement report jobs leases and reconciliation | B (identity TBD) | Stable job, frozen snapshot, fenced processing and pending-job recovery | P0 | B02; A05 | 2026-12-12 | Planned | Pending — not created/linked |
| B06 | Implement MinIO and event-driven CSV function | B (identity TBD) | Private bucket, deterministic key/bytes, validated invocation/result; supply Compose definitions | P0 | GATE; B02 | 2026-12-11 | Planned | Pending — not created/linked |
| B07 | Integrate worker function and report completion | B (identity TBD) | Real saved CSV before fenced completed status and ACK | P0 | B04; B05; B06 | 2026-12-12 | Planned | Pending — not created/linked |
| B08 | Write worker data and function tests | B (identity TBD) | Duplicate/concurrent/crash/error tests, CSV/hash and storage failure cases | P0 | B03; B07 | 2026-12-13 | Planned | Pending — not created/linked |
| B09 | Review A producer/report API PR substantively | B (identity TBD) | Concrete review of confirm uncertainty, key recovery and tests | P0 | A07 PR available | 2026-12-13 | Planned | Pending — not created/linked |
| B10 | Review C CI/integration PR substantively | B (identity TBD) | Concrete review of real test execution, packaging gate and fixtures | P0 | C05 PR available | 2026-12-14 | Planned | Pending — not created/linked |
| B11 | Join integration and primary-failure diagnosis | B (identity TBD) | Actual data/election actions, no false primary assumptions, recovery verification | P0 | B07; C07 | 2026-12-14 | Planned | Pending — not created/linked |
| B12 | Finalize data function docs and defense rehearsal | B (identity TBD) | Explain own code/transactions/retries; verified technical docs and presentation section | P0 | B08; B11 | 2026-12-15 | Planned | Pending — not created/linked |
| C01 | Confirm identity scope and reliability contract | C (identity TBD) | Real acceptance; probe/monitoring/CI requirements reviewed | P0 | A01 | 2026-12-10 | Pending | Pending — not created/linked |
| C02 | Specify monitoring endpoints and probe interface | C (identity TBD) | Reviewed schemas for independent status service and component readiness expectations | P0 | GATE | 2026-12-11 | Planned | Pending — not created/linked |
| C03 | Implement independent monitoring service | C (identity TBD) | Real dependency probes, timeouts/stale state; supply own Dockerfile/Compose definition | P0 | C02; B02; A08 | 2026-12-11 | Planned | Pending — not created/linked |
| C04 | Implement push/PR CI and gated packaging | C (identity TBD) | Dependency pins, actual tests on every push and PR; package jobs depend on test success | P0 | GATE; A03; coordinated B pins | 2026-12-11 | Planned | Pending — not created/linked |
| C05 | Implement clean-start integration tests | C (identity TBD) | Real API -> queue -> worker -> function -> MinIO -> CSV test; readiness waits, meaningful failures | P0 | A10; B07; C04 | 2026-12-12 | Planned | Pending — not created/linked |
| C06 | Write monitoring negative timeout and stale tests | C (identity TBD) | Probes fail honestly; liveness independent of dependencies | P0 | C03 | 2026-12-13 | Planned | Pending — not created/linked |
| C07 | Run both failure experiments with team | C (identity TBD) | Stop API and discovered current primary separately; capture actual timeline and recovery | P0 | A15; B08; C05; C06 | 2026-12-14 | Planned | Pending — not created/linked |
| C08 | Review quality and required CI merge rules | C (identity TBD) | At least eight real tests across API/worker/function, negative/boundary coverage, required test check configured | P0 | A11; B08; C04; C06; admin access | 2026-12-14 | Planned | Pending — not created/linked |
| C09 | Review A nginx/API PR substantively | C (identity TBD) | Concrete review of safe failover, served_by and tests | P0 | A09 PR available | 2026-12-13 | Planned | Pending — not created/linked |
| C10 | Review B function/recovery PR substantively | C (identity TBD) | Concrete review of timeout/duplicate/object/checksum behavior and tests | P0 | B07 PR available | 2026-12-14 | Planned | Pending — not created/linked |
| C11 | Consolidate actual logs monitoring docs and slides | C (identity TBD) | Sanitized versioned evidence, accurate integration log, 6–8 slide PDF; no fabricated participants | P0 | C07; C08; A16; B12 inputs | 2026-12-15 | Planned | Pending — not created/linked |
| C12 | Run clean-clone and live-demo rehearsal | C (identity TBD) | Timed reproducible startup; <=5-minute presentation; each student explains own code | P0 | C11; A16; B12 | 2026-12-15 | Planned | Pending — not created/linked |

## Review and individual evidence rules

A13/A14, B09/B10 and C09/C10 are two separate substantive foreign-PR review tasks for every student; the foundation contract review is an additional coordination requirement. Replace pending links only with actual evidence. Owners write their own meaningful code/test/doc commits and PRs. Do not use commit counts as a grading proxy or claim done from a planned artifact. A late task transfer requires a dated reason, both participants and new ownership before implementation.

## Actual communication and decisions

December 10, 2026: Sofiya supplied the approved T3 topic, repository, preliminary role split and Part A-only scope to Codex. Codex-assisted foundation drafting occurred; B/C identity confirmation, discussions and agreement have not occurred in this record. This is not a team meeting or contract approval. No earlier communication is reconstructed.

Append future records with actual date/time/timezone, participants, decision/blocker, affected task IDs and real issue/PR evidence. At least weekly communication is required; daily short coordination is proposed during December 10–16 but not recorded as performed.

December 10, 2026, Part A.1: Sofiya explicitly authorized the empty main baseline, default-branch correction and a new review branch. Codex performed that foundation maintenance in a separate worktree, replayed the two original commits with provenance and checked the environment. No B/C review, team meeting, runtime implementation or contract agreement is credited. Publication evidence is recorded in foundation_validation.md; the real contract PR is [#1](https://github.com/vesta-12/Linqo/pull/1), open for review with no approvals claimed.
