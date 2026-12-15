# Adversarial review

On December 15, 2026 the code and the fault tolerance of Linqo were reviewed at commit `dad2a95`. The review found one way to lose confirmed clicks and one way to lose reports. Both are fixed, and the same failures were repeated to confirm it.

The review was done by Claude agents at the request of Student C, Kurlykov Yevgenii. It is not the peer review that the team contract asks for, and it does not replace it.

## Method

| Role | Agents | Task |
|---|---|---|
| Optimist | 1 | Defend the current decisions, then answer each charge |
| Critic | 3 | Find defects: API, nginx and frontend; worker, reports and storage; monitoring, CI, security and documents |
| Pessimist | 2 | Find causes of failure: lost components; crashes and load |
| Judge | 1 | Check each claim, reproduce the serious ones, decide |

The six reviewers could read the code but not change it or touch the system. The critics and pessimists reported 48 findings, many of them the same. The judge grouped them into 15 charges, and the optimist answered each one. Serious failures were reproduced on a separate copy of the system. Two more agents wrote the fixes, and the judge reviewed them.

## Result

| Failure | Before | After |
|---|---|---|
| MongoDB stopped for 3 minutes, 8 confirmed clicks in the queue | 4 counted, 4 in the dead-letter queue | 8 counted |
| Report function frozen for 3 minutes, 10 reports requested | 4 reports failed for good, queue grew to 123 messages | 10 completed, queue stayed at 19 |
| Report function stopped for 12 s | Report fails for good after about 3 s (from the code) | Completed |
| MinIO stopped for 40 s | Report fails for good after about 9 s (from the code) | Completed 12 s after the restart |

If the report function does not come back, the report ends as failed after about 2 minutes (112 s measured).

On the fixed version both failure experiments passed again with the stricter limits: the longest time without an answer was 0.2 s with one API stopped, and writes stopped for 11.3 s after the MongoDB primary was killed. All 115 confirmed links and clicks were correct.

Each failure was run once, on one laptop. Records: [before](../logs/adversarial-review/before.txt), [after](../logs/adversarial-review/after.txt), [script](../logs/adversarial-review/reproduce.py).

## Fixed

### 1. Confirmed clicks were lost in a long MongoDB outage

The worker tried each click three times and then moved it to the dead-letter queue, about one click every 48 seconds. Nothing returns messages from there, and the system status went back to `up`. The team's MongoDB experiment did not show this, because its outage lasted 10 seconds and no clicks were waiting.

*Defence:* the queue contract prescribes three attempts, and without a limit one bad message could block the queue forever.

*Decision:* fix, keeping the limit. After an error the worker asks MongoDB whether there is a primary. If there is none, the click stays in the queue and the worker waits, up to 15 seconds between tries. If there is one, the limit of three attempts still applies. This agrees with the contract, which limits attempts per delivery.

### 2. A short outage made reports fail for good

Three attempts took about 3 seconds when the function was stopped. Repeating the request with the same key returned the same failed report.

*Defence:* conceded.

*Decision:* six attempts with pauses of 1, 5, 15, 30 and 60 seconds. If the function stays down, the report still ends as failed.

**This needs the team's agreement.** `api/messages.md` says three attempts. The file was not changed, because CI checks that it stays as agreed.

### 3. Waiting reports filled the queue with copies

Every report older than 30 seconds was sent to the queue again every 10 seconds, although its message was still there. A report is now sent again at most every 5 minutes.

### Smaller fixes

| Problem | Fix |
|---|---|
| One MongoDB error while a report was being made abandoned the report for up to a minute | The worker tries again and stops only when it has lost the right to the report |
| Each report and each download blocked the service for about 0.2 s while S3 settings were loaded | Loaded once at start |
| Deeply nested JSON gave 500 | 400, as the contract says |
| Monitoring showed `up` when the interface was down | nginx becomes `degraded` when it cannot reach the frontend |
| The API experiment passed with 3.7 s without any answer, and neither experiment checked monitoring | Limits of 2 s for the API, 30 s for MongoDB writes and 15 s for monitoring. The final runs meet them |
| After a failed report request the dialog stayed on the old link | A button to discard the request. Requests refused by the API are discarded automatically |
| The chart drew clicks on days that had none | Missing days are shown as zero |
| Links with non-English letters were refused | The interface encodes them before sending |
| Container logs could fill the disk | At most 3 files of 10 MB per service |
| CI checked one nginx file, and the full system used another | A test that both have the same API routing |
| A document cited a test of 720 requests that was not recorded | Replaced with numbers from recorded runs |

## Accepted limits

| Limit | Evidence | Why it stays |
|---|---|---|
| A new RabbitMQ connection for every click | 50 and 200 clicks at once: no errors. 500 at once: 141 got 503. All 609 confirmed clicks were counted | A shared connection needs new recovery logic. Too risky one day before submission |
| A frozen API (not stopped) causes errors until it is restarted | 34 of 391 requests got 504 after 6 s. Monitoring showed the API as down | A shorter limit in nginx would cut off valid answers, because the API itself may use 5 s. A longer exclusion would bring back the earlier 3.7 s failure |
| If RabbitMQ loses its queues, restarting the services does not restore them | Redirects gave 503 until the next start | Run `bash scripts/full_compose.sh up -d` again. This was checked and works |
| Single RabbitMQ, MinIO, nginx and worker | By design | Stated in the architecture |
| Dead letters do not change the system status | By design | A single invalid message would keep the status degraded forever. The number is shown on the System page and in Grafana |
| No tool returns dead letters to the queue | Contract: manual investigation | Outages no longer fill the queue with clicks |
| The API and worker may write to the whole database. Monitoring uses the main RabbitMQ account | Code | Narrower rights need changes to the setup of existing data |
| Click history and reports are never deleted, and the search for waiting reports has no own index | Code | Deleting history would allow double counting. Not noticeable at this size |
| `HEAD` requests to a short link give 405 | Code | Not in the contract |

## Claims that held

- No path to double counting was found. The click, its identifier and the totals are written in one transaction.
- A frozen MongoDB primary was replaced, and reads failed for about 10 s.
- With two of three MongoDB members lost, reads, link creation and redirects gave 503, with no wrong answers. Service returned 14 s after the members started, and the link was still there.
- With RabbitMQ frozen for two minutes, links could still be created and redirects gave 503. Redirects worked 4 s after it was resumed.

## Not checked

- A network partition between MongoDB members.
- Loss of the whole machine, a full disk and a clock change.
- Load for longer than one burst.
- Peer review by the team.

AI assistance: the reviewers, the judge and the authors of the fixes were Claude agents. The fixes change code that belongs to Students A and B, who should review them.
