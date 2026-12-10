# Foundation audit and validation

Date: December 10, 2026. This record concerns Part A documentation/contracts only. Static contract checks described below were executed; runtime validation remains pending. No runtime tests, successful application startup, failure experiment, CI run or team approval is claimed.

## Initial repository audit

The existing working copy is `/Users/sofiyaserbina/PycharmProjects/Linqo`, with origin `https://github.com/vesta-12/Linqo.git`. Initial branch: main, unborn (no commits). `git status --short --branch` showed `AM main.py` and untracked `.idea/`. The main.py index contained the empty blob while its working file contained user changes; both are preserved and excluded from the Part A commit. No prior contracts, team documentation, runtime configuration or CI files existed.

Read-only commands performed: `pwd`, `git rev-parse --show-toplevel`, `git status --short --branch`, `git branch --show-current`, `git remote -v`, `git log -8 --format='%h %aI %an <%ae> %s'`, `git diff --cached --stat`, file inventory and applicable AGENTS.md checks. The history command correctly failed because no commits exist. No applicable AGENTS.md was found in the inspected ancestors/repository.

Initial system process inspection was denied; filesystem discovery located the existing working copy instead. The project was not cloned and no new repository/worktree was created. A dedicated docs/foundation-contract branch was created as requested. No main ref was created or changed.

## Available tools

| Tool | Actual observed version/status |
|---|---|
| Git | 2.54.0 (Apple Git-157) |
| System Python | 3.9.6; not the proposed 3.12 runtime |
| Bundled validation Python | 3.12.14; used only for isolated contract checks |
| Docker CLI | 29.9.2, build a82e528 |
| Docker Compose CLI | v5.6.1 |
| GitHub CLI | 2.103.3 (2026-10-26) |
| Git identity | sofiyaserbina / sofiya.serbina@narxoz.kz; retained unchanged, consistent with Sofiya's supplied identity |
| Docker engine/images/runtime | Not exercised; CLI versions do not prove a working engine or stack |

## Network and publication audit

Within restricted network access, `git ls-remote --heads origin` initially failed with `Could not resolve host: github.com` and `gh auth status` misleadingly reported invalid authentication. Repeating with network access succeeded: GitHub account vesta-12 is authenticated; git ls-remote returned no heads. `gh repo view vesta-12/Linqo --json nameWithOwner,isEmpty,defaultBranchRef,viewerPermission,url` returned isEmpty=true, an empty default branch and ADMIN permission. No remote main existed at that observation. The task forbids direct main commits/merges; Part A does not bootstrap main to bypass this blocker. Final push/PR outcomes are reported separately after the commit.

## Validation environment

The bundled Python initially lacked PyYAML, jsonschema and an OpenAPI validator. Only validation tools were installed in an isolated environment under this chat's work/contract-validator, outside Linqo. No application dependencies, global packages or Linqo virtual environment were installed.

Exact installed validator versions: openapi-spec-validator 0.9.0, PyYAML 6.0.4, jsonschema 4.26.0, openapi-schema-validator 0.9.0. Exact application/package/container versions remain pending dependency resolution and image/platform smoke tests in Part B. Interpreter requirement metadata was checked from the primary PyPI pages linked in README; no application compatibility test is claimed.

## Check results

Actual commands used from the chat workspace (the environment and helper stay outside Linqo):

```sh
work/contract-validator/bin/python -m openapi_spec_validator work/part-a/api/openapi.yaml
work/contract-validator/bin/python work/validate_part_a.py work/part-a
```

The CLI returned `OK`. The independent static helper performed the following checks; it is a temporary validation aid, not application code or a runtime test suite:

| Check | Observed result |
|---|---|
| YAML parse with duplicate-key rejection | PASS; nine paths |
| Full OpenAPI 3.0.3 specification validation | PASS with openapi-spec-validator 0.9.0 |
| API schema/request/response examples | PASS; 57 example occurrences validated against resolved schemas |
| Message/function JSON Schema validity and examples | PASS; five Draft 2020-12 schemas and five examples |
| Example semantics | PASS; timestamp/ID equalities, ordered totals, frozen snapshot digest and deterministic CSV key/size/SHA-256 |
| Negative and boundary contract samples | PASS; eight invalid samples rejected; these are not runtime tests |
| Endpoints and response consistency | PASS; nine unique operations, required served_by for application JSON, instance headers for redirects/CSV, dependency-independent liveness |
| Traceability and task structure | PASS; F1–F10 plus monitoring mapped, 42 unique tasks, six personal review tasks, no dependency cycle or later-dated prerequisite |
| Local documentation links | PASS; 20 relative links resolve |
| Phase scope, language and common credential patterns | PASS on ten phase files; no implementation files; English project content |

An initial drafting check found a documentation link before its target was prepared and a circular A07/B05 task dependency. Both were corrected before final validation. API error examples were reviewed and adjusted to their actual status meanings. No failed intermediate check is presented as a successful runtime result.

Final working-copy checks passed: the OpenAPI CLI returned OK for `/Users/sofiyaserbina/PycharmProjects/Linqo/api/openapi.yaml`; the static helper passed against that repository; `git diff --check` and `git diff --cached --check` returned no whitespace errors. The staged documentation diff was inspected. `git commit --dry-run --only -- <the ten Part A paths>` listed only those files for commit and excluded main.py. Its first restricted attempt could not create index.lock; the permitted retry succeeded. SHA-256 of user main.py and its originally staged blob were unchanged. `git check-ignore --no-index` confirmed local .env/IDE/virtualenv/key protection and that .env.example, future failure logs and presentation.pdf remain trackable. Publication outcomes and the final commit identity are reported separately so this document does not invent a self-referential commit hash.

## Actual publication outcome

The foundation commit `60a51f5734af4b19f0f4e64d4ba4c26eedc90f37` was created on docs/foundation-contract with exactly ten Part A files; main.py was excluded and its working bytes/staged blob were preserved. `git push -u origin docs/foundation-contract` succeeded. The local/remote branch hashes matched.

`gh pr create --repo vesta-12/Linqo --draft --base main --head docs/foundation-contract --title 'docs: define Linqo foundation and versioned contracts' --body-file docs/foundation_pr.md` failed with:

```text
pull request create failed: GraphQL: Head sha can't be blank, Base sha can't be blank, No commits between main and docs/foundation-contract, Base ref must be a branch (createPullRequest)
```

A subsequent `gh pr list --repo vesta-12/Linqo --state all --head docs/foundation-contract --json number,url,state,isDraft,baseRefName,headRefName` returned `[]`. No PR URL or approval exists. The remote was initially empty; after the first feature push GitHub automatically designated docs/foundation-contract as its default branch. No main branch was created, no default-branch settings were manually changed and nothing was merged. A separately authorized empty main baseline and correct ancestry are needed before a contract PR can be opened; pointing main at the contract commit would not provide a contract diff for review.

A subsequent documentation-only record commit may capture these actual publication outcomes. It does not claim additional implementation or another student's work. The final hash/status are reported to the user after publication.

## Limitations and agreement

No running application, eight-test CI suite, merge protection, failure evidence, measured election time, clean-clone startup, instructor access or three-person agreement has been verified. B/C identities remain TBD. The contract is proposed. Part B is explicitly out of scope. Pattern-based secret review cannot guarantee detection of every possible credential.
