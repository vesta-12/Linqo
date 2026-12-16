# Continuous integration

Workflow: [.github/workflows/ci.yml](../.github/workflows/ci.yml). It runs on every push to any branch and on every pull request.

| Job | What it runs |
|---|---|
| Python unit tests and contracts | Contract snapshots and all pytest cases that need no Docker |
| Frontend typecheck, unit tests and build | `npm ci`, `npm test`, `npm run build` |
| API integration and infrastructure | pytest integration cases, container checks, infrastructure checks |
| Browser tests | `scripts/verify_frontend.py` with Playwright Chromium and seeded fixtures |
| Full stack, worker, report function and monitoring | Starts the default Compose model with project isolation, including every service with the three-node replica set, runs `tests/e2e/check_stack.py`, then the storage, worker and generator checks |
| All tests passed | Fails unless all five jobs above succeeded |
| Package images | On push only, after **All tests passed**: builds the five images and keeps them as a workflow artifact for 7 days |

Images are not published to a registry.

## Required check

At the December 16 audit, GitHub reported `protected=false`, classic protection returned 404 and the effective branch rules list was empty. No settings were changed.

An owner should open Settings → Rules → Rulesets → New branch ruleset, target the default branch `main`, select Active, require a pull request and require status checks to pass. Add the GitHub Actions check **All tests passed** from the CI workflow, save and verify it appears as required on an open PR. Check for bypass actors. If using classic protection instead, select the same branch, pull request rule and check. [GitHub ruleset instructions](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository).

The aggregate runs even on a failure. It compares all five prerequisite results with success. The release correction also avoids dumping raw dependency logs on CI failures. The test lock now includes the Windows-only colorama wheel for pytest. A Windows wheel resolution on macOS is distinct from running the suite natively on Windows.

Leave **Package images** out of the required PR checks because it only runs on pushes.

## Run the end-to-end check locally

With the stack running on port 8080:

```sh
python tests/e2e/check_stack.py http://localhost:8080
```

It creates one link, five clicks and one report in that stack, and does not delete them.
