# Frontend readiness — B.4

Prepared December 10, 2026 by Student A (Sofiya / vesta-12), with Codex assistance. This document specifies readiness and **proposed** contract extensions; B.4 implements no frontend, list endpoint, canonical OpenAPI change or monitoring service.

## Approved design direction

The user's final direction is fixed: [Dub](https://dub.co/) supplies link-workspace UX/information architecture; [Linear](https://linear.app/) supplies secondary visual refinement. Use Dub's neutral white/light-gray/black/graphite palette, thin borders, restrained shadows, clean typography, compact controls, subtle transitions and a refined macOS-like finish. Color communicates functional status only. No decorative accent palette, lavender/olive, gradients or unnecessary glass effects. These references do not authorize importing their billing, teams, conversion/revenue, custom-domain or geographic features into Linqo.

No alternative concept is proposed. Reference pages were reviewed December 10; their marketing content is not a Linqo feature specification. The following capabilities are determined by the actual backend, not mockups.

## Readiness by page

| Page | Real API available | Missing / B.5 behavior |
|---|---|---|
| Links | POST link, GET known code, GET redirect | Main multi-link workspace needs proposed GET list. Creation, lookup, copy and intentional open work now. No edit/delete/archive/tags/folders/custom domains exist. |
| Analytics | GET one link's processed total/daily counts and observation/processing times | Render a selected code's total and UTC daily series. No global, geographic/device/referrer/conversion/revenue analytics or server-side date filtering exists. Link picker needs the proposed list. |
| Reports | POST with key, GET known job, completed CSV download | Known-job flow works; persistent report history needs proposed GET list. Actual completion still needs B's Worker/function. |
| System | Response identity and existing process checks only | Public probes and C's independent monitoring contract/service are pending. Do not display fabricated health/primary/election metrics. |

The API is the source of truth. Browser localStorage must not become a link/report database or replacement for missing list endpoints. An in-memory query cache is disposable; refresh/reload must obtain actual records from the backend. A small session-scoped pending-request intent may retain a report key across a retry/reload, but must not become report history.

## Existing HTTP integration

- Serve frontend and API through the same nginx origin. Use relative `/api/v1/...` requests; no blanket CORS change is needed. PUBLIC_BASE_URL still controls backend-generated public URLs and must match the actual entry point.
- Proposed browser routes are `/links`, `/analytics`, `/reports`, `/system`. In B.5, keep `/api/v1/**`, `/r/{code}`, `/healthz`, `/readyz` and `/nginx-healthz` outside any SPA fallback. B.4 changes no nginx routing.
- Preserve destination URI semantics. The API accepts encoded HTTP(S) URIs, not arbitrary schemes or raw Unicode IRIs; show validation feedback rather than silently changing a destination. Backend validation remains authoritative.
- Do not prefetch/open `/r/{code}` to preview a row or check health. It publishes a click and then redirects. Copying a link needs no redirect request. Open only on intentional user navigation; disable router/speculative prefetch for redirect links.
- All applicable JSON has served_by; file/redirect responses expose X-Served-By. These identify the responding instance, not the creator/owner of a record or overall system health.
- Existing analytics/status GETs have no explicit HTTP cache policy: use `fetch(..., {cache: 'no-store'})` for live views/polling. Redirects, acceptance and downloads already send no-store. Do not infer bounded analytics freshness from a zero or stale value; show as_of/last_processed_at.
- Distinguish loading, genuine empty data, invalid input, not found, conflict and unavailable states. Do not turn a 503 into zero analytics or an empty list. Proxy 413/502/504 can be non-JSON; parse errors safely and retain the HTTP status.

## Report intent, polling and download

Generate one canonical lowercase UUIDv4 (e.g. crypto.randomUUID()) **per intentional report request**. Keep `{code, format: 'csv', key}` until acceptance/recovery is resolved. Reuse that exact key after network loss, 503 or Retry-After; do not generate a new key inside a generic fetch-retry function. A deliberately new report uses a new key. Disable repeated submission while one intent is in flight, while preserving explicit retry/recovery. A 409 IDEMPOTENCY_CONFLICT indicates a changed intent/key binding; do not hide it by automatically replacing the key.

202 returns job_id/code/status_url/served_by plus Location. It is an acceptance receipt, not a completed/processing status; use GET status. No Worker means a genuine pending job can remain pending. Client polling exhaustion must not mark the job failed.

Poll only a selected/visible pending or processing job: start around two seconds, then back off toward five/ten seconds; stop at completed/failed, pause while the document is hidden, avoid overlapping requests and cancel on navigation. On 503 honor Retry-After and back off up to 30 seconds; after a bounded observation interval show a manual refresh/continue option. Do not poll every row independently or replay POST merely because status is pending.

For completed jobs, download through the relative API path derived from the validated job_id. Use the server Content-Disposition filename and revoke a temporary Blob URL if fetch is used. Direct same-origin attachment navigation is also possible. Pending/processing => 409 REPORT_NOT_READY; failed => 409 REPORT_FAILED; missing/unavailable/corrupt object => 503. No client-selectable storage key/bucket or direct credential-bearing MinIO URL is permitted.

## Proposed backward-compatible list extensions — not implemented

These are concrete additions for a subsequent contract change; the canonical 5a995db OpenAPI and seven existing paths remain unchanged in B.4. They add GET operations to the existing collection paths without altering POST or item schemas. No authentication/workspace/billing model is introduced.

### GET /api/v1/links

Parameters:

| Name | Rule |
|---|---|
| limit | Optional integer, default 20, range 1..100; invalid syntax/range => 422 |
| cursor | Optional canonical base64url cursor, maximum 512 characters; invalid/unknown version/context => 422 |

Proposed `LinkPage`: required `items: Link[]`, `next_cursor: string|null`, `has_more: boolean`, `served_by: InstanceId`, additionalProperties=false. Reuse existing Link exactly, including its serving-instance field; page and item identities reflect the current request. Return 200 with []/null/false for a genuinely empty result. Do not add a misleading total count or unsupported per-row clicks. Analytics should load for the selected link, rather than issue one eager request per table row.

Deterministic order: `created_at DESC, _id DESC`, with simple/binary collation. Cursor v1 binds kind=links, exact millisecond UTC timestamp and eight-character code. It is an opaque position, not a credential; decode into fixed typed values and never pass client-provided MongoDB operators or sort fields through.

Query after cursor `(t,id)`:

```text
created_at < t OR (created_at == t AND _id < id)
sort created_at descending, _id descending; fetch limit+1
```

Required proposed index: `{created_at:-1, _id:-1}` plus existing unique _id. B owns index rollout. Return only limit rows; derive has_more/next_cursor from the extra row and last returned item. Keep the existing one-second DB/five-second request budgets. This is keyset pagination, not a cross-page snapshot: newly inserted earlier rows appear after refresh, and no immutable global total is promised.

### GET /api/v1/reports

Parameters: the same limit/cursor constraints plus optional `code` matching the existing eight-character case-sensitive code. An unknown well-formed filter yields 200/empty; malformed filter yields 422. No new status/search/date filters are needed initially.

Proposed `ReportPage`: required `items: ReportJob[]`, `next_cursor: string|null`, `has_more: boolean`, `served_by: InstanceId`, additionalProperties=false. Reuse all four existing ReportJob variants and expose no event/key/fingerprint/lease/credentials. Status serialization reads job metadata only, not every S3 object. Invalid shared records fail closed with 503 rather than silently disappearing.

Deterministic order: `requested_at DESC, _id DESC`. Cursor v1 binds kind=reports, timestamp, canonical job UUID and the normalized optional code filter; reusing it with a different filter yields 422. Use the same less-than predicate and limit+1 algorithm, adding code equality when provided. Proposed B-owned indexes: `{requested_at:-1, _id:-1}` and `{code:1, requested_at:-1, _id:-1}`. Preserve the existing job/key _id identity and no-TTL requirement.

Both extensions return existing Error JSON with served_by/X-Served-By: 422 INVALID_REQUEST, 503 DEPENDENCY_UNAVAILABLE with Retry-After, sanitized 500 INTERNAL_ERROR. Proposed GETs are read-only, with no message publication or report creation. No arbitrary user sort/index fields are accepted.

### Required canonical changes and tests

A later OpenAPI change should add operationIds `listLinks`/`listReports`, query parameter components for limit and typed opaque cursors, optional Code filter, LinkPage/ReportPage schemas and 200/422/503/500 responses/headers. Version the backward-compatible addition (proposed 1.1.0), update reference hashes/snapshots deliberately and coordinate indexes with B. This is a proposal, not an approved extension or an additional B.4 implementation gate.

Required tests: empty/one/multiple pages; default/min/max/invalid limits; tied millisecond timestamps with deterministic ID ordering; no duplicates/missing existing rows across pages; insertion between pages and documented refresh semantics; malformed/oversized/noncanonical/wrong-kind/wrong-filter cursor; code validation/case; all report states; no internal field/object-key leakage; DB timeout; schema/header consistency; parity across both APIs; actual MongoDB indexed query plan. Include assertions that GET lists publish no events and create no jobs.

## B.5 readiness decision

Create/known-link analytics/known-job request/status/download can use real endpoints now. A complete multi-record Links/Reports workspace needs the two proposed extensions; System needs C's real monitoring/probe integration. Future UI must not conceal these gaps with localStorage, fabricated charts or hardcoded healthy responses. B.4 stops here; frontend work starts only on the user's explicit B.5 instruction.
