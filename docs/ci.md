# Continuous integration

Workflow: [.github/workflows/ci.yml](../.github/workflows/ci.yml). It runs on every push to any branch and on every pull request.

| Job | What it runs |
|---|---|
| Python unit tests and contracts | Contract snapshots and all pytest cases that need no Docker |
| Frontend typecheck, unit tests and build | `npm ci`, `npm test`, `npm run build` |
| API integration and infrastructure | pytest integration cases, container checks, infrastructure checks |
| Browser tests | `scripts/verify_frontend.py` with Playwright Chromium and seeded fixtures |
| Full stack, worker, report function and monitoring | Starts every service with the three-node replica set, runs `tests/e2e/check_stack.py`, then the storage, worker and generator checks |
| All tests passed | Fails unless all five jobs above succeeded |
| Package images | On push only, after **All tests passed**: builds the five images and keeps them as a workflow artifact for 7 days |

Images are not published to a registry.

## Required check

A repository administrator has to enable this in the GitHub rules for `main`: require a pull request and the status check **All tests passed**. Do not require **Package images**: it is skipped on pull requests, and GitHub counts a skipped check as passed.

## Run the end-to-end check locally

With the stack running on port 8080:

```sh
python tests/e2e/check_stack.py http://localhost:8080
```

It creates one link, five clicks and one report in that stack, and does not delete them.
