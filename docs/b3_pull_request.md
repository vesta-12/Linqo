## Summary

Implement Student A's remaining business API: readonly analytics, durable/idempotent asynchronous report requests, report status and verified CSV downloads from S3-compatible storage. This PR is stacked on **feature/url-shortening-redirects / #4**, verified base **3b0ac30**. Source contracts remain **5a995db64a124a10cfd1d22b7c571d5d1908ae12**; no public contract file changed.

Sofiya confirmed team agreement and explicitly authorized B.3. Formal GitHub reviews/merges remain pending and are not fabricated. B.2 PR #4 was successfully created during this phase with the one requested attempt.

## Behavior and decisions

- GET link analytics uses primary/snapshot transaction reads of link_totals + daily_counts, validates coherent UTC counts and returns zero for an existing unprocessed link. No aggregation/consumer is implemented.
- POST reports returns 202 only after a majority-persisted job/original envelope, positive mandatory RabbitMQ ACK and durable acceptance recording.
- Explicit internal schema proposal: canonical UUIDv4 Idempotency-Key = job_id = MongoDB _id, making built-in unique _id enforce both global key binding and unique job identity without API-owned production index administration.
- Equivalent replays recover the same job/event or skip already accepted publication; conflicting bindings return 409. Acceptance only sets accepted_at while null and never rolls back Worker lifecycle state.
- Existing confirmed producer handles both event types. Concurrent first requests may publish identical copies; future Worker fencing/deduplication remains required. No cross-system transaction or exactly-once claim.
- Status follows all four public variants. Download requires completed state, exact deterministic key, correct content metadata/size/SHA-256 and an async S3 read; no arbitrary key/bucket access, credential fallback, CSV generation or state completion.
- Bounded 4 MiB buffering validates bytes before file headers; S3 stream/client close before 64 KiB HTTP chunks are sent. One SDK attempt and bounded deadlines.
- Two actual APIs reuse nginx/network/security controls. Test-only one-member MongoDB supports actual snapshot reads; isolated digest-pinned MinIO serves explicitly seeded CSV. These are not B's production three-node/storage/function components.

## Actual validation

- **125 pytest cases passed**, 0 failed/errors/skips in 67.127 s: **113 unit + 12 real integration** (including all prior 63 unit/7 integration cases).
- API container checks **5/5 PASS**, 5.899 s; original B.0 regression **18/18 PASS**, 61.890 s. Script checks are counted separately from pytest.
- Real demo: link ytCDdSRQ, zero then explicitly seeded total=5 analytics, HTTP 202/job b1c6606e-8f9a-460f-a6e3-4ba90f834705, actual persistent report.requested, pending status, stable replay, persistence after both APIs restart, explicitly seeded completed job/object and exact CSV download.
- Sixteen concurrent requests across api-1/api-2: **one logical job**, **eight identical event copies**. Real unroutable/broker failures recover the stored job/envelope and preserve an advanced seeded state; accepted replay works during broker outage. Missing object/storage stop/recovery checked.
- Existing URL/create/redirect/persistence/load-balancing/privacy checks retained. Unit checks include malformed input, keys, conflicts, confirmation failures, uncertain outcome, acceptance-write failure, all states, unsafe keys/checksums and async stream closure/cancellation.
- Initial fixture failures retained: 12 setup errors (replSet property/no curl), then 122 passed/1 failed (same-owner bucket recreation). Fixed fixture setup, not acceptance assertions.
- pip check and limited secret/source/scope/preservation checks passed. Original PyCharm main.py/branch/index are preserved; no global dependencies or Docker settings changed.

Evidence and exact reproduction: docs/analytics_reports_api.md, docs/data_integration_contract.md, logs/api/pytest-all-b3.xml, logs/api/linqo-b3-8678d64112-integration.json, logs/api/20261210T173910Z_container_2e105909b0.json, logs/infrastructure/20261210T174009Z_2ec9c077d8.json and logs/api/security-b3.json.

## Integration requirements and limits

Student B still owns aggregation/idempotent Worker, production replica set/data administration, processing/leases/reconciliation, MinIO and real serverless CSV output. Student C still owns independent monitoring/CI/final failure experiments. No such component or foreign task/review is marked complete. Seeded analytics/processing/completion/CSV records are explicitly labeled test fixtures, not generated Serverless results.

Official historical MinIO images were unavailable; tests use the documented Coollabs source-build image with fixed multiarch digest. This is not an official image or a production patched-version recommendation. Only native ARM64 was exercised. Data field/identity/index/time/lease/object interface choices are explicit joint-integration proposals, not hidden changes to shared contracts.

F1/F2 API-side work is delivered; F3/F4/F7/full report processing still need B/C integration. F5 remains verified with two real APIs; F6 is **not complete**. Local tests do not implement F8 GitHub CI/packaging/merge gates. Public health/readiness, complete clean-clone stack and final documentation/release remain pending. B.4/frontend is not started.

## Reviewer checklist

- [ ] Confirm unchanged public contract revision and inspect the explicit internal data proposal with Student B.
- [ ] Review readonly snapshot analytics, date/sum bounds and zero-data behavior.
- [ ] Review atomic global idempotency, immutable original envelope, DB/publish/acceptance failure windows and no Worker-state regression.
- [ ] Review mandatory routing/positive confirms and intentionally duplicate event behavior.
- [ ] Review object-key/UUID controls, content/checksum/size checks, S3 deadlines/closure and bounded-buffer trade-off.
- [ ] Reproduce real integration tests and distinguish seeded data from Worker/function work.
- [ ] Inspect secret/privacy/nonroot/no-replay regression evidence and pending monitoring/CI/F6 scope.
- [ ] Provide genuine individual reviews; retarget only after prerequisite merges. Do not merge without real review.
