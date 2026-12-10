# Frontend readiness — B.5

Implemented by Student A (Sofiya / vesta-12) with Codex assistance on December 10, 2026. The historical B.4 proposal is preserved in Git at 2e99fb3; this document replaces its pending statuses with the actual B.5 interfaces. [frontend.md](frontend.md) contains UI architecture, startup, commands and boundaries.

| Area | Current state | Remaining integration |
|---|---|---|
| Links | Real create/lookup/redirect and cursor list; React workspace/details | B-owned analytics processing; no edit/delete/custom aliases |
| Analytics | Real snapshot API, total/daily UTC chart/table and freshness labels | B's transactional aggregation; browser evidence uses explicit seeded data |
| Reports | Real list/filter/acceptance/status/storage download and browser intent/polling | B's Worker/function completion; evidence CSV is seeded |
| System | Real API liveness/core readiness, nginx process probe, honest unknowns | C's independent monitor and agreed adapter schema; B's member/storage/function checks |

## Additive API 1.1.0

Original immutable contract source remains **5a995db64a124a10cfd1d22b7c571d5d1908ae12**. Canonical files were first imported byte-exact in a separate commit, then only OpenAPI was extended to 1.1.0. api/provenance.json and tests/contracts/reference.json preserve original hashes/revision. api/messages.md is unchanged. The user's original-contract confirmation authorizes development; formal 1.1.0 review is **pending**, not inferred.

`GET /api/v1/links` and `GET /api/v1/reports` return required items/next_cursor/has_more/served_by, no extra internal fields. Default limit 20, range 1–100; invalid syntax, code, cursor/version/context/filter => 422. Report code filter is optional, exact and case-sensitive; an unknown valid code yields an empty page. Empty results are []/null/false, not a dependency-error fallback. Both reuse the original Link / four ReportJob schemas and Error response. Reads publish no events or jobs.

Keyset order is created_at DESC,_id DESC for links and requested_at DESC,_id DESC for reports, explicit simple/binary collation. Fetch limit+1, return limit, derive cursor from last returned row. Canonical unpadded base64url v1 encodes exact millisecond UTC position, kind and optional report filter. It is a typed position, not a credential or cross-page snapshot. New earlier inserts appear on refresh. Client values never choose Mongo operators, fields or sort order.

API-owned `app.indexes` idempotently creates three simple-collation query indexes: links_created_id_desc, reports_requested_id_desc and reports_code_requested_id_desc. The one-shot Compose api-indexes job precedes API startup; MONGODB_INDEX_URI optionally supplies separate migration credentials. Student B must coordinate these names/collection/collation choices before production integration. B's replica deployment/aggregation indexes remain B-owned.

Tests cover ties, defaults/boundaries, insertion before cursor, malformed/wrong-context/wrong-filter cursors, report variants, no private-field leak, dependency failures, actual indexed Mongo query plans and actual core outages. The original seven business paths remain; GET list shares /links with POST, new /reports plus /healthz and /readyz make 10 paths / 11 operations. Snapshot parity covers 11 schemas/events, including the four new page/probe snapshots.

## Core probes and privileges

`GET /healthz`: dependency-independent 200 alive with served_by. `GET /readyz`: 200 ready or 503 not_ready/no-store; dependencies exactly mongodb/rabbitmq, status and UTC checked_at, served_by/X-Served-By. Core readiness is bounded, not cached by the client and never silently defaults to healthy.

MongoDB: one-second total probe budget, hello must identify a writable replica-set primary, then majority-upsert/read one stable api_probes record per instance. This observes current primary/majority write availability and replica-set configuration; it does not execute a snapshot transaction or measure every member/election. API analytics still verifies snapshot reads in its own operation. Agree read/write rights to api_probes; only two stable IDs are used for the configured two APIs.

RabbitMQ: two-second total budget, real connection/confirm channel, passive contract exchange/queue existence, exclusive auto-delete server-named probe queue, mandatory persistent publication with positive ACK, consume/ACK own probe payload, close connection. No business message is consumed or changed. This isolates simultaneous probes instead of competing for C's shared linqo.probes.v1 queue. Agree least-privilege rights for ephemeral probe queues/default exchange. It does not prove every business binding, queue backlog or Worker progress.

The canonical core schema names no S3 field; download checks actual storage separately. The monitor adapter assumes no endpoint. C remains responsible for independent per-instance/member/storage/function monitoring and its tests/docs. Unknown data stays unknown.

## Browser behavior

Same-origin API requests use no-store, cancellation and eight-second deadlines. No automatic POST replay. Report key is generated once per intent and retained across explicit uncertain retries/reopening; polling is selected-job-only, cancellable, backs off and stops after two minutes/terminal state. Errors pause for manual resumption. Direct /r opens are intentional. The browser retains no independent persisted link/report database and never generates analytics/completion states.
