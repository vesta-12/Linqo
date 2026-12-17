# API / Worker data integration contract

Integrated in PR #10. The field choices below are implemented in the candidate. For operational policy use [message revision 1.1](../api/messages.md). Earlier handoff and consent notes describe their own phase.

Owner of this proposal: **Sofiya Serbina / vesta-12 (Student A)**. Prepared December 10, 2026. Student B owns production replica-set deployment, shared data administration, transactional analytics, report processing/reconciliation and object generation; Student C owns independent monitoring and CI. Their identities/reviews are not invented here.

## Authority and agreement boundary

The original public API/message/function contracts are revision **5a995db64a124a10cfd1d22b7c571d5d1908ae12**, API 1.0.0/messages 1.0. B.5 separately imports their provenance and adds canonical OpenAPI 1.1.0; original operation/item/message/function definitions are preserved. Sofiya confirmed team agreement and authorized B.3. That confirmation is separate from GitHub reviews/merges, which remain pending. The integration is described in the [log](integration_log.md).

Database defaults to `linqo`. Use primary reads, majority writes/commits and a transaction-capable replica set. The production three-member topology remains B's work. Credentials must come from ignored environment files; the API needs no replica administration, bucket creation or arbitrary object-listing permission.

## Existing links: preserve B.2

Collection `links` is configurable by MONGODB_LINKS_COLLECTION. Preserve its existing immutable fields:

| Field | Storage representation |
|---|---|
| _id | Eight-character case-sensitive ASCII alphanumeric code |
| original_url | Validated immutable HTTP(S) URI |
| created_at | UTC BSON Date, millisecond precision |

The normal collection's built-in unique _id index enforces atomic creation. Use simple/binary collation for case-sensitive identity. The API does not create indexes or replace B's schema administration.

## Processed analytics

The API is a **readonly consumer** of these two collections, following the collections already named in messages.md:

| Collection | Minimum fields | Required constraint / owner |
|---|---|---|
| link_totals | _id=code, total_clicks (nonnegative int64), last_processed_at (UTC BSON Date) | Unique built-in _id; B owns all writes |
| daily_counts | code, date (YYYY-MM-DD UTC string), clicks (nonnegative int64) | Unique compound index (code, date); B installs it |
| processed_clicks | _id=event_id, original immutable content/hash, processed timestamp | B implements transactional deduplication per messages.md |

The API reads total and days in one readonly transaction using readConcern snapshot and majority commit, with a one-second operation budget. It sorts daily dates ascending, validates real UTC calendar dates, rejects duplicates/negative/noninteger/incoherent sums and reads at most 10001 rows so the agreed 10000-day limit is not silently truncated. Invalid/oversized shared data fails closed as 503. No document in totals plus no daily rows yields total 0, [] and last_processed_at null. The API first verifies the immutable link exists. No deletion endpoint exists; adding deletion requires coordinating snapshot/existence semantics.

`as_of` is the API's UTC observation time; `last_processed_at` is the latest committed processing time from B. These are not a bounded-freshness promise. The API never consumes click messages, increments totals or computes aggregates from raw events. B must commit deduplication, totals and daily counts together as already specified by the queue contract.

## Report identity and atomic idempotency

**Internal storage:** use the validated client UUIDv4 Idempotency-Key as both job_id and MongoDB _id. The public contract requires canonical UUIDv4 identifiers and global key binding; it does not require a second independently generated UUID. This simple identity choice makes the built-in unique _id index enforce **both** one logical job per key and unique job identity, with one atomic insert and no new production index administration in the API. Do not switch identity layouts independently during integration.

Collection `report_jobs`:

| Field | Representation / meaning | Writer |
|---|---|---|
| _id, job_id, idempotency_key | Same immutable canonical lowercase UUIDv4 | A inserts once |
| code, format | Immutable code and literal csv | A inserts once |
| request_fingerprint | SHA-256 of compact sorted-key JSON {code, format} | A inserts once |
| requested_at | Immutable UTC BSON Date, millisecond precision | A inserts once |
| updated_at | Initial requested_at, then actual lifecycle update time | A initializes; B advances |
| status | Initially pending; then processing/completed/failed | A initializes; B owns transitions |
| event | Original complete report.requested envelope, immutable | A inserts once; B reuses |
| accepted_at | Null until confirmed publication is durably recorded | A sets only while null |
| started_at | UTC BSON Date when processing began | B |
| snapshot, snapshot_hash | Frozen contract snapshot and canonical SHA-256 | B |
| snapshot_at | UTC BSON Date corresponding to frozen snapshot.snapshot_at | B |
| completed_at | UTC BSON Date | B |
| object_key, content_type, size_bytes, sha256 | Verified saved object result | B |
| failed_at, error | UTC BSON Date; allowed failure code and sanitized diagnostic | B |
| lease/fencing/retry fields | B's explicit schema, coordinated before integration | B |

Required unique index is the normal collection's built-in `_id_`. Retain key/job records for the project lifetime; no TTL or deletion is implemented. If B chooses additional indexes for reconciliation/status queries, B owns their definitions/migration. New acceptance never uses an unconstrained existence-check/insert pair: insert_one is always protected by _id uniqueness, and duplicate-key races read the winning original document.

Fingerprint formula: SHA256(UTF8(JSON({"code": code, "format": "csv"}, sort_keys=true, separators=(",", ":")))). A conflicting key binding returns 409 without publication. Accepted equivalent replays return the same receipt with the current served_by, including terminal jobs. Receipt contains job_id/code/status_url/served_by and no fabricated pending/completed status.

## Publication gap and lifecycle ownership

1. A majority-inserts pending job **and its original envelope together in one document**.
2. A publishes persistently/mandatory and waits for positive broker ACK.
3. A conditionally sets accepted_at with majority durability.
4. Only then A returns HTTP 202. An already durably accepted replay skips publication.

A failure before/after confirm or during acceptance recording returns 503 and retains the job. The original event_id, job_id, correlation_id, occurred_at and payload survive retries. Concurrent first requests may publish several identical copies; only one logical job exists. A writes no status/updated_at during replay/acceptance, so Worker progress cannot be rolled back. There is no MongoDB/RabbitMQ transaction and no exactly-once delivery claim.

The integrated worker implements `pending -> processing -> completed | failed`, 60-second renewable leases/fencing, frozen snapshot persistence, bounded retries, durable results before message ACK and terminal duplicate no-ops per messages.md. A implements no claim, retry worker or background reconciliation. The startup/10-second reconciler republishes pending jobs older than 30 seconds using the **stored original envelope**, not newly generated event timestamps/IDs. Recovery of expired processing leases is fenced and preserves the snapshot. Confirmed republication sets republished_at for a five-minute cooldown. It can leave accepted_at null. The API can republish the same event on a later retry. See [revision 1.1](../api/messages.md) for six attempts per claim and durable exhaustion. A 503 may coexist with a processing/terminal job; GET status is authoritative.

Timestamps in BSON are milliseconds. Wire UTC strings use trailing Z and six fractional digits; event requested_at and occurred_at are generated from that same precision and retained unchanged. Do not regenerate an envelope from a new clock reading.

## Snapshot and CSV object interface

Follow messages.md: frozen snapshot contains code, snapshot_at (UTC string), total_clicks and unique ascending daily_clicks whose sum matches total. The canonical snapshot hash uses sorted object keys, compact separators, UTF-8, no trailing newline/floats. B persists/fences snapshot before invoking the real function; API does not make a snapshot or generate CSV.

REPORT_BUCKET defaults to private `linqo-reports`, configured server-side. The only allowed key is **reports/{job_id}.csv**. The function owns deterministic UTF-8 CSV generation; B verifies function result, expected snapshot/key/checksum and object availability before committing completed state. An object existing while status is pending/processing is not downloadable.

For completed jobs the API requires matching deterministic object_key, content_type=text/csv, positive size_bytes and lowercase SHA-256. It verifies actual S3 ContentLength/ContentType and downloaded bytes against that metadata. Extra MinIO object user metadata is not required by this API proposal; authoritative checksum/snapshot metadata belongs in the job. The API has no client-selectable bucket/key or object-list endpoint. Its HTTP filename is generated solely from the validated UUID. The public completed status exposes only the contract's deterministic object_key and public download_url, never credentials/internal endpoint URLs.

Downloads read asynchronously within two seconds, with one SDK attempt and bounded one-second connection/read timeouts. At most 4 MiB is buffered and verified **before HTTP headers**, then emitted in 64 KiB chunks; S3 body/client contexts are closed before the HTTP response. The 10000-row ASCII/int64 contract CSV fits within this prototype guard. Oversized/missing/corrupt/unavailable objects return 503 instead of truncation or a misleading partial 200. This is a bounded-buffer trade-off, not arbitrary-size streaming. Scale by revisiting a separately reviewed streaming/integrity strategy.

Pending/processing downloads return 409 REPORT_NOT_READY; failed returns 409 REPORT_FAILED; unknown valid job returns 404 REPORT_NOT_FOUND. The API sanitizes Worker failure text to a fixed public message while preserving the two allowed error codes. Status/download paths never move lifecycle state.

## Monitoring and operational integration

Student C should coordinate dependency/readiness contracts with A/B: analytics requires a snapshot-capable writable-primary connection; unaccepted reports require MongoDB plus RabbitMQ; accepted replay/status need MongoDB; download additionally needs configured bucket/object access. A TCP process check alone proves none of these capabilities. No independent monitoring service or final failure experiment is implemented here.

Before joint integration, B must confirm field/index/collation choices, URI and least-privilege roles, canonical time/hash rules, immutable event handling, lease fields, object metadata and reconciliation ownership. C must supply monitoring/CI and actual final failure evidence. These are outstanding coordination items, not inferred approvals.

## Test fixture boundary

The integration overlay uses one authenticated **test-only** MongoDB replica member for real snapshot transactions and an isolated MinIO build/volume. Tests seed named UTC analytics records, completed-job metadata and known CSV bytes, and record that origin in evidence. No Worker or Serverless Function is deployed or simulated as a running service. Production three-node MongoDB, production MinIO/function and actual report processing remain B's independent contribution.

## B.4 handoff clarification and required evidence

The backend audit preserves every field/identity/index choice above. These remain explicit internal integration proposals where the canonical public/message contract does not prescribe storage layout. B.4 adds no Worker, production storage, index migration or function. The concise implementation sequence and C handoff are in [team_integration_handoff.md](team_integration_handoff.md); avoid independently changing the API's existing collections/IDs.

Click transport fields are exactly schema_version=1.0, event_type=click.recorded, UUIDv4 event_id/correlation_id, occurred_at and payload {code, clicked_at}; occurred_at equals clicked_at. AMQP is persistent application/json with message_id=event_id and matching correlation_id. Repeated equal event_id/content must not increment counts twice; conflicting reuse must be quarantined with confirmed transfer, not accepted as a second click. Atomic deduplication and total/day writes belong in one B-owned snapshot/majority transaction with ACK after durable result.

Required shared verification includes duplicate/concurrent clicks; UTC total/day consistency; repeated/concurrent report delivery with one fenced active claim; API publication/acceptance uncertainty and same-key recovery; advanced state not overwritten by acceptance; stale/expired lease token rejection; identical frozen snapshot/object bytes on retry; object checksum/size failure; no ACK before durable result or confirmed quarantine. B.3's eight identical report events from sixteen API requests are transport duplicates for **one logical job**, not eight generated reports. No distributed producer lock is needed to eliminate all copies.

The current tests [test_reports_flow.py](../tests/integration/test_reports_flow.py), [test_url_flow.py](../tests/integration/test_url_flow.py) and [test_reports.py](../tests/api/test_reports.py) provide actual API/negative/concurrency examples. Their seeded analytics, processing/completion metadata and CSV files must stay labeled as fixtures until B supplies separate real Worker/function evidence. B.5 implements A-owned /healthz and /readyz as documented below; independent monitoring remains C-owned and pending. A TCP container check alone still proves only process connectivity.

## B.5 list/probe coordination

A adds three simple/binary collation query indexes through an idempotent api-indexes Compose job: links(created_at DESC,_id DESC), report_jobs(requested_at DESC,_id DESC), report_jobs(code ASC,requested_at DESC,_id DESC). Names and rollout privileges are recorded in frontend_readiness.md. Use optional MONGODB_INDEX_URI for migration credentials; regular API rights can stay narrower. No replica set deployment, aggregation index/Worker migration or data transformation was added.

The core Mongo readiness probe requires writable-primary replica-set hello and a majority upsert/read in api_probes, one stable ID per API. It observes primary/majority write availability; it does not execute a snapshot transaction or certify all replica members. Coordinate read/write privileges on this non-business collection. Snapshot analytics and completed CSV checks remain real per-operation checks.

GET lists expose bounded canonical public metadata only and never touch S3 or publish messages. List keysets are positions, not a cross-page snapshot; explicit simple collation preserves case-sensitive ID ordering. Original event/job acceptance and lifecycle ownership are unchanged.
