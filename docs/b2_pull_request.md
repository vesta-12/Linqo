## Summary

Complete URL shortening/retrieval and add redirects that return 302 only after a persistent click event receives a positive RabbitMQ publisher confirmation. Both real API instances share MongoDB storage behind the existing nginx proxy. This is Student A's B.1 completion/B.2 work; B.3 and independent Student B/C components are excluded.

Stacked on **feature/core-api / #3** (verified base 5a1a405); prerequisites #1 and #2 remain open. Sofiya explicitly confirmed team contract agreement and authorized dependent implementation. That user confirmation does not replace pending formal GitHub reviews/merges. Authoritative contract revision: **5a995db64a124a10cfd1d22b7c571d5d1908ae12**. Original contracts are unchanged.

## Behavior and architecture

- POST /api/v1/links (201), GET /api/v1/links/{code} (200), GET /r/{code} (302); stable validation/errors and served_by/X-Served-By.
- Strict bounded HTTP(S) URI validation, secure eight-character case-sensitive codes, bounded collision retries, atomic unique MongoDB _id insert and no production in-memory fallback.
- Async PyMongo adapter with primary reads/majority writes, bounded operations and persistent millisecond timestamps. Student B still owns the replica set/schema administration; the document interface is an explicit integration proposal.
- Durable approved RabbitMQ topology; persistent, mandatory click publication; positive ACK required; 503/no Location on NACK/unroutable/timeout/uncertainty. No worker, report producer or exactly-once claim.
- Production-intended API overlay plus isolated standalone MongoDB integration fixture. Two real APIs behind nginx, disabled unsafe request replay, safe access logs and suppressed URL-bearing upstream error logs.
- Hash-pinned compatible clients, nonroot/read-only image, synthetic-only test inputs and temporary generated credentials.

## Actual validation

- Full pytest: **70 passed**, 0 failures/errors/skips; **63 unit/foundation + 7 real Docker integration cases**, 69.375 s.
- API container verifier: **5/5 PASS**, 3.972 s.
- Original B.0 regression: **18/18 PASS**, 60.912 s (separate script checks, not pytest counts).
- Real E2E: created RVbC9BiE through nginx, retrieved it, received 302/no-store, consumed schema-valid persistent click, observed both API identities, restarted both APIs and retrieved identical stored records.
- Real concurrent duplicate _id rejection, case sensitivity, unroutable-message 503, broker/database failures and recovery, confirmed-message persistence across broker restart.
- Privacy canaries absent from actual API/nginx logs; pip check, diff checks, limited secret scan and exact original PyCharm main.py/index preservation passed.
- Initial integration failure (6 passed/1 failed) is retained: BSON millisecond precision mismatch was fixed without weakening equality assertions. Final full run passes.

Evidence: logs/api/pytest-all-b2.xml, logs/api/linqo-b2-ffede904f4-integration.json, logs/api/20261210T170636Z_container_b84d373dc8.json, logs/infrastructure/20261210T170736Z_b723af5a0f.json and logs/api/security-b2.json. Details: docs/url_shortening_redirects.md and docs/b2_verification.md.

## Requirements and team integration

Partial F1/F2/F3/F4/F9/F10, real two-instance F5 demonstration and local test coverage toward F8. **F6 is not complete**; no final API/primary experiment, CI/packaging gate, MinIO/serverless flow or independent monitoring is claimed. Full-system startup still needs B/C components. Each student must supply personal code/tests/docs/PRs and two substantive foreign-PR reviews; none are fabricated here.

Proposed contract clarification for separate agreement: `format: uri` accepts ASCII URIs; international host/path input must be punycode/percent-encoded. Raw Unicode IRIs are rejected rather than silently transformed. Future B.3 subroutes must precede the current validated identifier catch-all or narrow it with equivalent malformed-code coverage.

## Reviewer checklist

- [ ] Confirm referenced contract revision and the user's agreement record; supply genuine GitHub review evidence.
- [ ] Review atomic uniqueness/collision handling, BSON precision and proposed shared document/collation interface.
- [ ] Review positive ACK, mandatory routing, timeout/uncertain-outcome behavior and worker deduplication boundary.
- [ ] Reproduce the isolated real integration suite and inspect retained initial/final evidence.
- [ ] Review two-API/nginx configuration, no replay/caching, privacy trade-off and secrets/nonroot controls.
- [ ] Confirm B/C ownership and pending public health/readiness, complete-stack integration and F6/CI work.
- [ ] Retarget after prerequisites merge; do not merge this stack without real reviews.
