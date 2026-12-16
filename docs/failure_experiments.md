# Failure experiments

Two failures were caused on the running system on December 15, 2026, on commit `4961b01`: one API was stopped, and the current MongoDB primary was killed. The team ran both experiments together, and both passed their checks. All numbers below come from the recorded timelines.

Everything ran on one laptop under light test load, one run per final result. The times describe this setup and are not guarantees.

## Results

| | API stopped | MongoDB primary killed |
|---|---|---|
| Target | api-1, which answered the last request before the stop | mongo2, found with `db.hello()` just before the kill |
| Command | `docker stop` | `docker kill`, to simulate a crash |
| Effect on users | 7 of 453 requests failed | Reads, writes and redirects returned 503 for about 10 s |
| Longest time without a successful response | 0.2 s | 10.2 s for writes, 9.8 s for reads |
| Recovery | api-1 answered again 2.0 s after the restart command finished | mongo1 was elected. mongo2 was seen as a secondary 2.7 s after its restart finished |
| Data | Not affected | All 107 confirmed links readable, all 107 confirmed clicks counted |
| Evidence | [timeline](../logs/experiments/20261215T153843Z_api/timeline.md), [summary](../logs/experiments/20261215T153843Z_api/summary.json) | [timeline](../logs/experiments/20261215T154010Z_mongodb/timeline.md), [summary](../logs/experiments/20261215T154010Z_mongodb/summary.json) |

Each directory also has `timeline.jsonl` with every request. Time 0 is the moment just before the failure command. The MongoDB run is marked `dirty` because the result files of the API run were not committed yet. The code was the same.

## API failure

The requests read one link through nginx, about 10 per second.

| Time, s | Event |
|---|---|
| 0.0 | `docker stop` of api-1 |
| 0.3 | First failed request, 502 |
| 5.0 | Monitoring reports the system as degraded |
| 31.3 | `docker start` of api-1 |
| 33.7 | First answer from api-1 |
| 35.0 | Monitoring reports the system as up |

api-2 answered during the whole failure. nginx stops using a failed server for 3 seconds and then tries it again with a real request, so about one request every 5 seconds failed while api-1 was down.

nginx could hide these failures by repeating the request on the other API. This is switched off on purpose: a repeated redirect or POST could count a click twice or create two links.

### Problem found and fixed

A [preliminary run](../logs/experiments/20261215T144640Z_api/timeline.md) passed its checks but showed 3.7 seconds in which **every** request got 502 although api-1 was healthy.

1. The API closes an idle connection after 5 seconds.
2. Monitoring sends a request through nginx every 5 seconds. With one API stopped, all of these go to the other one, so nginx sometimes reused a connection that was just being closed.
3. That one error made nginx exclude the healthy API for 3 seconds.

nginx now closes idle connections after 3 seconds, before the API does. The preliminary run had 37 responses with 502. The [final run](../logs/experiments/20261215T153843Z_api/timeline.md) had one, and its longest time without an answer was 0.2 s.

The old checks allowed 10 seconds without an answer, which is why this run passed. The limit is now 2 seconds, and the same record fails it. Both experiments now also require that monitoring reports the failure within 15 seconds. The final runs meet the new limits.

The [first run](../logs/experiments/20261215T144523Z_api/timeline.md) is also kept. Its request times are about 2 seconds too long because the client used `localhost`, which Windows tries over IPv6 first.

## MongoDB primary failure

The load was 2 new links, 5 reads and 2 clicks per second.

| Time, s | Event |
|---|---|
| 0.0 | `docker kill` of the primary, mongo2 |
| 0.3 | First 503 for writes and clicks, 0.1 s later for reads |
| 3.8 | Monitoring reports the system as down |
| 10.0 | First successful read, write and click |
| 12.9 | A direct query sees mongo1 as primary. The election was earlier, because writes already worked |
| 15.8 | Monitoring reports the new primary. The system is degraded with two of three members |
| 40.8 | `docker start` of mongo2 |
| 44.3 | mongo2 is seen as a secondary |
| 48.8 | Monitoring reports the system as up |

Most of the 10 seconds is the default MongoDB election timeout (`electionTimeoutMillis`, 10 s): the other members wait that long without a heartbeat before they start an election. The setting was not changed for the experiment.

### Data check

- All 107 links confirmed with 201 before, during and after the failure were read back with the right address.
- 107 clicks were confirmed with a redirect, and analytics shows 107. Another 18 clicks got 503 and were not counted.
- The dead-letter queue stayed empty.

The check compares totals, not single click identifiers. It proves that no confirmed click is missing from the total. Protection from double counting is tested separately in `tests/worker/check_clicks.py`.

Clicks did not wait in RabbitMQ during the outage. A redirect first reads the link from MongoDB, so without a primary the request ends with 503 before a message is sent. Clicks that were already in the queue when MongoDB failed are a different case, see the [review](adversarial_review.md).

## CAP

**What was observed.** While there was no primary, the system refused reads and writes with 503. It did not return old data or accept a write that could be lost. After the election everything confirmed earlier was still there.

**Why.** Writes are confirmed only after a majority of members, two of three, have them. A new primary needs votes from a majority too, and a member with older data than the voters is not elected. So the new primary has every confirmed write. Reads go to the primary.

On the MongoDB path Linqo therefore prefers consistency to availability (CP). The price is about 10 seconds without links and redirects after a primary crash.

**What is different elsewhere.** Analytics are eventually consistent: clicks go through a queue, so the total can be behind for a short time. The API instances keep no state, so losing one does not raise a consistency question.

**What was not tested.** A crash is not a network partition, and only one member was lost. With two members lost there is no majority, and reads and writes stay unavailable until one returns. This was checked once in the [review](adversarial_review.md), outside these experiments.

## Repeat the experiments

The system must be running and monitoring must report it as up:

```sh
python tests/experiments/failure_experiments.py api
python tests/experiments/failure_experiments.py mongodb
```

Each run takes about a minute. The script finds the target itself, always starts the stopped container again and writes a new directory in `logs/experiments/`. It leaves test links to `example.com` in the database.

## Who did what

**Final runs** (December 15, 2026, 15:38 and 15:40 UTC): run jointly by the team. Kurlykov Yevgenii (Student C) ran them on their own computer and watched the system in Grafana. Participation is recorded as reported by Student C.

Roles for these experiments, as assigned in the [architecture plan](architecture.md#consistency-cap-and-failure-experiments):

| Student | Assigned role |
|---|---|
| A: Sofiya Serbina | API and nginx diagnosis |
| B: Darya Ivaikina | Data and election diagnosis |
| C: Kurlykov Yevgenii | Running the experiments and collecting the evidence |

The table shows the plan. The personal actions of A and B during the runs are to be added by them.

**Preliminary runs** (the same day, 14:45 to 15:06 UTC): run by Claude at Student C's request. They found the nginx problem and gave the same picture: [API](../logs/experiments/20261215T150405Z_api/timeline.md) and [MongoDB](../logs/experiments/20261215T150505Z_mongodb/timeline.md) after the fix.

Claude wrote the experiment script, the nginx fix and this document.

## Candidate rerun · December 16

Independent rerun on `4deb13e`, with no demo seed, using project `linqo-rc-161226` and port 18086. The earlier observations above remain specific to their builds. See [current analysis](release_readiness.md) and the [CAP discussion](architecture.md).

| Event | Measured result |
|---|---|
| [api-1 stopped](../logs/experiments/20261216T121716Z_api/timeline.md) | 447 successful reads out of 449. Two 502s, one during restart. Longest gap 264 ms. Monitor degraded at +4 s. First response from restored API at +34.742 s. |
| [mongo1 killed](../logs/experiments/20261216T121801Z_mongodb/timeline.md) | Write success gap 10.910 s. New mongo3 primary, former primary secondary and monitor up at +55.014 s. All 117 accepted mappings checked. 117 confirmed redirects, 19 uncertain and final total 117. DLQ unchanged. |
