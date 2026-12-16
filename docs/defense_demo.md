# Defense rehearsal and release checklist

Use an isolated local project. Never interrupt another demonstration. Run the [README setup](../README.md) and `docker compose up` before the timed talk. In a second terminal wait for `docker compose ps -a` and the System page to show readiness. Open the actual commit and CI run. The audience should see the command and state without waiting through a cold build.

## Five-minute run of show

| Time | Speaker | Action and explanation |
|---|---|---|
| 0:00–0:35 | A | Show the startup command, private dependencies and two API identities from repeated `/healthz` calls through nginx. |
| 0:35–1:25 | A | Create a link in Links, open it three times and refresh Analytics. Explain confirmed publication, 302 and asynchronous visibility. |
| 1:25–2:15 | B | Generate a CSV. Show 202, the job ID, final status and downloaded rows. Trace the dedup marker, frozen snapshot, function invocation, object check and ACK. |
| 2:15–3:00 | C | Show live System observations and the API failure timeline. Explain the surviving instance, transient 502s and no replay. |
| 3:00–4:05 | B and C | Show the measured MongoDB timeline, real primary change, majority write gap, rejoin and data verification. A stopped process is different from a partition. |
| 4:05–4:50 | C then A | Open the green aggregate and push artifact for the exact revision if available. Identify the tested revision accurately. Each person points to their own code, tests and review evidence. |
| 4:50–5:00 | Team | State the single-host limits and reserve time for questions. |

Use measured timelines for the timed presentation. For a requested live reproduction, first verify `docker compose ps`, the intended project name and the port. For the default project only, run these sequentially and verify recovery after each.

```sh
python3 tests/experiments/failure_experiments.py api --project linqo --base-url http://127.0.0.1:8080
python3 tests/experiments/failure_experiments.py mongodb --project linqo --base-url http://127.0.0.1:8080
```

These commands stop a real API or kill the detected primary and restore the target. They create records and write timestamped evidence. Keep the first attempt even if it fails.

## Release procedure for a later authorized session

1. Complete and review the 6–8 slide `docs/presentation.pdf` separately. Confirm names, group, instructor access and submission instructions. Close individual and contract review gaps. Require the aggregate test check. Obtain explicit merge and release approval.
2. After the authorized merge, verify the final **main SHA**, successful main push CI and five-image artifact. Inspect the tracked files, slides, historical logs and screenshots for privacy. The ZIP must contain the committed sources, contracts, tests, documentation and appropriate evidence. Exclude local environments, IDE directories, build output, data directories, private credentials and unrelated artifacts.
3. Only after approval, from the reviewed Git checkout, run the following in Bash. Set `APPROVED_SHA` to the authorized full SHA. Stop on any mismatch or existing tag. The archive is written outside the checkout.

```sh
set -eu
git fetch origin main --tags
sha=$(git rev-parse origin/main)
test "$sha" = "${APPROVED_SHA:?Set the reviewed full SHA first}"
test -z "$(git tag --list v1.0-final)"
test -z "$(git ls-remote --tags origin refs/tags/v1.0-final)"
git cat-file -e "$sha:docs/presentation.pdf"
gh run list --branch main --commit "$sha" --event push --workflow ci.yml
gh run view "${APPROVED_RUN_ID:?Select the successful main push above}" --exit-status
test "$(gh run view "$APPROVED_RUN_ID" --json headSha,headBranch,event,conclusion --jq '[.headSha,.headBranch,.event,.conclusion]|join(" ")')" = "$sha main push success"
test ! -e ../Linqo-v1.0-final.zip
git archive --format=zip --prefix=Linqo/ -o ../Linqo-v1.0-final.zip "$sha"
unzip -t ../Linqo-v1.0-final.zip
unzip -Z1 ../Linqo-v1.0-final.zip
shasum -a 256 ../Linqo-v1.0-final.zip
```

Review that listing and inspect the actual archive before publication. The following is a **separate**, authorization-dependent step. Never move an existing tag.

```sh
set -eu
git fetch origin main --tags
test "$(git rev-parse origin/main)" = "$APPROVED_SHA"
test -z "$(git ls-remote --tags origin refs/tags/v1.0-final)"
git tag -a v1.0-final "$APPROVED_SHA" -m "Linqo DCC 4441 final submission"
git push origin refs/tags/v1.0-final
git ls-remote --tags origin 'refs/tags/v1.0-final*'
```

The peeled remote tag must resolve to the approved SHA. Submission to the instructor is a separate team action.
