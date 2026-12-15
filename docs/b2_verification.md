# B.1 completion and B.2 — actual verification

> Historical B.2 record. The publication blocker was resolved during B.3 on December 10: [PR #4](https://github.com/vesta-12/Linqo/pull/4) was created with one new attempt. Current implementation/results are in [B.3 documentation](analytics_reports_api.md). No review/merge is implied.

Executed on December 10, 2026 by Sofiya with Codex assistance. Native macOS ARM64 host; Docker Engine 29.9.2/Linux aarch64, Compose 5.6.1; host virtual environment Python 3.12.14, image Python 3.12.16. This is local verification, not GitHub Actions, a final failure experiment, or other students' contribution.

## Final results

| Category | Result | Evidence |
|---|---|---|
| Full available pytest suite | **70 passed**, 0 failed/errors/skips, 69.375 s; 63 API unit/foundation cases + 7 real integration cases | [JUnit](../logs/api/pytest-all-b2.xml) |
| Real integration | **7/7 passed**; built isolated stack, real MongoDB adapter and broker, two actual API instances and nginx | [Successful integration evidence](../logs/api/linqo-b2-ffede904f4-integration.json) |
| API image/process verification | **5/5 passed**, 3.972 s | [Container evidence](../logs/api/20261210T170636Z_container_b84d373dc8.json) |
| Existing B.0 infrastructure regression | **18/18 passed**, 60.912 s; original runner/fixtures retained | [Infrastructure evidence](../logs/infrastructure/20261210T170736Z_b723af5a0f.json) |
| Dependency consistency | PASS: No broken requirements found | `.venv/bin/python -m pip --no-cache-dir check` |
| Source/secret/scope/preservation review | PASS, limited static/signature review; original working tree/index preserved | [Security audit](../logs/api/security-b2.json) |

Container and infrastructure script checks are **not** counted as pytest cases. Historical B.1/B.0 evidence remains historical; the table links fresh B.2 results. No test counts, GitHub check statuses or approvals were invented.

Executed commands:

```sh
.venv/bin/pip-compile --quiet --resolver=backtracking --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file services/api/requirements.txt services/api/requirements.in
.venv/bin/pip-compile --quiet --resolver=backtracking --generate-hashes --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file tests/api/requirements.txt tests/api/requirements.in
.venv/bin/python -m pytest -q --junitxml=logs/api/pytest-all-b2.xml
docker tag linqo-b2-ffede904f4:test linqo-api:b2
.venv/bin/python tests/api/verify_container.py --image linqo-api:b2
.venv/bin/python tests/infrastructure/verify.py
.venv/bin/python -m pip --no-cache-dir check
git diff --check
```

The integration fixture executed `docker build -t linqo-b2-ffede904f4:test services/api`, Compose config validation, `up -d --no-build --wait --wait-timeout 150`, nginx -t, API restarts, isolated dependency stop/start tests and `down --volumes --remove-orphans`. Full actual commands are in the sanitized evidence; temporary env paths/credentials are redacted. Reproduce with `pytest tests/integration -q`; the next run uses its own image/project/credentials/ports. Temporary containers/networks/volumes were removed successfully. The built local image remains available.

## Actual end-to-end demonstration

These are observations from the successful run, not fabricated response examples. The test used httpx with redirect following disabled. nginx entry point was **http://127.0.0.1:57116** in isolated project **linqo-b2-ffede904f4**. That temporary environment has now been stopped/removed.

1. Started real RabbitMQ, one-shot topology initializer, authenticated standalone MongoDB fixture, real api-1/api-2, and nginx; Compose reported services healthy and topology initializer exited successfully.
2. Sent POST /api/v1/links with `original_url: https://example.org/article?topic=distributed%20systems#details`. Observed **201**, generated code **RVbC9BiE**, short_url **http://127.0.0.1:57116/r/RVbC9BiE**, created_at **2026-12-10T17:04:30.431000Z**.
3. GET /api/v1/links/RVbC9BiE returned **200** and the stored destination, with matching response/header identity.
4. GET /r/RVbC9BiE returned **302**, Location exactly equal to the destination, X-Served-By present, Cache-Control **no-store**. No destination HTTP request was made by the API or test client.
5. Consumed an actual persistent message from this test project's linqo.clicks.v1 queue. Its envelope passed the contract schema; delivery_mode was **2**, content_type application/json, and AMQP message_id/correlation_id matched the envelope.
6. Twelve further metadata requests through nginx observed **both api-1 and api-2**.
7. Restarted both APIs. Each directly returned **200** for the same stored record, preserving code/URL/timestamp/short_url with its own served_by. No process-local fallback was involved.

Actual consumed envelope:

```json
{
  "schema_version": "1.0",
  "event_type": "click.recorded",
  "event_id": "c9431dc3-0b2a-478c-94bf-92bbe9b2f16b",
  "occurred_at": "2026-12-10T17:04:30.456067Z",
  "correlation_id": "2d4fd3dd-977d-4302-a7b6-16933091ad6c",
  "payload": {
    "code": "RVbC9BiE",
    "clicked_at": "2026-12-10T17:04:30.456067Z"
  }
}
```

The evidence contains actual HTTP JSON bodies/statuses/selected headers, queue properties, service states and safe process logs. Destinations and privacy markers in evidence are synthetic test inputs, not private user data or credentials.

## Negative, durability and recovery observations

- Two concurrent real inserts of the same _id produced **one success and one CodeCollision**. A differently cased code was stored/retrieved separately.
- Removed the actual click binding: redirect returned **503 without Location**; restoring the binding allowed 302 and successful consumption.
- Stopped the broker: redirect returned **503 in 0.009 s**, while metadata remained available. After broker recovery a new redirect connection published successfully.
- Stopped the standalone MongoDB fixture: retrieval returned **503 in 1.011 s**, creation also returned 503. Recovery preserved the previous mapping.
- Restarted RabbitMQ after confirmed publication: the persistent click survived and was consumed; all durable topology declarations were successfully repeated without mismatch.
- Destination/path/query/header canaries were absent from both API logs and nginx logs. The real privacy test uses an actual redirect; unit/container checks also retain error/exception/invalid-configuration safeguards.
- Unit tests cover positive HTTP/HTTPS/IPv6/encoded international URIs; exact 2048/2049 boundary; invalid schemes/authorities/ports/escaping; missing/wrong/extra input; malformed JSON vs validation; generated codes; collisions; missing/invalid codes; dependency/confirmation failures; bounded body/operation deadlines; schemas and identities. Mocks verify positive ACK is required, mandatory routing and persistent AMQP properties are set.

These are scoped implementation checks. They do not complete F6 with real API stop/primary election, prove three-node consistency or replace Student C's final timelines/monitoring experiments.

## Initial failures and corrections

The [first real integration run](../logs/api/linqo-b2-d4da7b7047-integration.json) and its [JUnit](../logs/api/pytest-integration-b2.xml) are retained: **6 passed, 1 failed in 43.00 s**. Trailing whitespace in the retained failure text was removed solely for git diff --check; test outcomes and values are unchanged. The persistence equality assertion caught BSON Date dropping sub-millisecond precision (`.287702Z` became `.287000Z`). The implementation now creates links with BSON-compatible milliseconds; the final full run passed the same equality assertion without weakening it.

Before the first integration run, an incorrect `aiormq.spec` Basic.Ack import was corrected to `pamqp.commands.Basic`. The current FastAPI stores included routers differently; an obsolete direct `.routes` inspection raised AttributeError and was replaced by a strict comparison of generated OpenAPI paths/methods. The remaining original lifecycle/configuration/privacy checks were preserved. Additional URI grammar boundary cases were added after source review. The final suite has no failed/skipped checks.

## Requirements status

| Requirement | Actual current coverage | Still required |
|---|---|---|
| F1 | Versioned source contracts referenced unchanged; three implemented REST endpoints and exact click envelope verified | Remaining endpoints, formal PR reviews/contract merge |
| F2 | Click publication is asynchronous relative to future analytics processing | Worker, 202/report job API and complete report flow |
| F3 | Broker/API/nginx overlays and test stack start reproducibly with Compose | One-command complete final system with B/C components and clean-clone rehearsal |
| F4 | Real MongoDB adapter and persistence verified against isolated standalone fixture | Three-node production-intended replica set and MinIO |
| F5 | Two real APIs behind nginx; both served_by values observed | Final integrated-stack demonstration |
| F6 | Dependency failure/recovery smoke tests only | Final real API and MongoDB primary experiments, CAP timeline/evidence |
| F7 | Not implemented | Connected serverless report function and actual artifact |
| F8 | 70 local pytest cases, plus separate container/infrastructure checks | Student C's GitHub CI, packaging-after-tests and required checks |
| F9 | URI/code/schema/size validation, bounded operations, safe logging, ignored secrets and nonroot containers checked | Final integrated security review and deployment controls |
| F10 | Student A implementation, tasks, integration record and actual evidence documented | Shared README/contracts reconciliation, complete team documentation/slides |
| Three-person monitoring | TCP process checks only, no readiness claim | Student C's independent monitor, real dependency probes/tests/docs |

## Acceptance checklist

| Criterion | Status |
|---|---|
| Create/retrieve/redirect work against real dependencies | PASS |
| Real MongoDB adapter and persistence beyond API process | PASS |
| Atomic unique codes and case sensitivity | PASS |
| Real persistent click events with positive confirms and unroutable failure | PASS |
| Both real APIs behind nginx | PASS |
| Functional/negative/boundary/unit and real integration tests | PASS |
| Existing infrastructure regression | PASS |
| Evidence and Student A technical documentation | PASS |
| Original PyCharm files/main.py/index preserved | PASS |
| Limited secret/source/scope checks | PASS |
| Feature branch publication | PASS: feature/url-shortening-redirects pushed to origin |
| New stacked PR creation | PENDING: GitHub creation API repeatedly returned HTTP 500; prepared body and exact blocker below |
| Formal GitHub team approvals and prerequisite merges | PENDING |
| B/C production integration and full final-system requirements | PENDING |

The implementation stops before B.3. Nothing here constitutes an approval/merge or a completed team review.

## Publication blocker and prepared review

The feature branch was successfully pushed to origin. Its correct base remains feature/core-api (#3), whose head is 5a1a405. No history was rewritten and no PR was merged or approved.

PR creation was attempted through both GraphQL (`gh pr create`, twice) and REST (`POST /repos/vesta-12/Linqo/pulls`). GitHub returned an internal error, including with a minimal description and without draft mode. The diagnostic REST response was **HTTP/2 500 Internal Server Error**, an empty body and `unexpected end of JSON input`; at 2026-12-10T17:14:22Z the request ID was `B0DB:20FBA5:3899B35:54EAE51:6B1ADDEC`. Another HTTP 500 at 17:13:21Z had request ID `2856:CC961:38A7BDC:55077E9:6B1ADDB0`. Read access, repository push/admin permissions and Git push worked; the remaining rate limit was 4976/5000. No credential/permission or rate-limit failure is inferred from these server responses.

PR queries after failed writes returned an empty list for this head, preventing duplicate creation. A fallback attempt to access Safari was not approved by Computer Use; no browser form was submitted and no user browser changes are claimed. Creation remains pending, not successful.

The complete English PR description and reviewer checklist are ready in [b2_pull_request.md](b2_pull_request.md). After GitHub recovers, first check for an existing PR, then create only if none exists:

```sh
gh pr list --repo vesta-12/Linqo --head feature/url-shortening-redirects --state all
gh pr create --base feature/core-api --head feature/url-shortening-redirects --title 'feat: implement persistent URL shortening and confirmed click redirects' --body-file docs/b2_pull_request.md
```

The [published branch comparison](https://github.com/vesta-12/Linqo/compare/feature%2Fcore-api...feature%2Furl-shortening-redirects?expand=1) is a review/create page, **not an existing PR URL**. Formal team reviews remain pending.
