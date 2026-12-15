# Failure experiments

Two failures were caused on the running system on December 15, 2026, on commit `a943107`: one API was stopped, and the current MongoDB primary was killed. Both runs passed their checks. All numbers below come from the recorded timelines.

Everything ran on one laptop under light test load, one run per final result. The times describe this setup and are not guarantees.

## Results

| | API stopped | MongoDB primary killed |
|---|---|---|
| Target | api-2, which answered the last request before the stop | mongo3, found with `db.hello()` just before the kill |
| Command | `docker stop` | `docker kill`, to simulate a crash |
| Effect on users | 7 of 447 requests failed | Reads, writes and redirects returned 503 for about 10 s |
| Longest time without a successful response | 0.2 s | 10.1 s for writes, 9.8 s for reads |
| Recovery | api-2 answered again 2.7 s after the restart command finished | mongo2 was elected. mongo3 was seen as a secondary 1.9 s after its restart finished |
| Data | Not affected | All 106 confirmed links readable, all 106 confirmed clicks counted once |
| Evidence | [timeline](../logs/experiments/20261215T150405Z_api/timeline.md), [summary](../logs/experiments/20261215T150405Z_api/summary.json) | [timeline](../logs/experiments/20261215T150505Z_mongodb/timeline.md), [summary](../logs/experiments/20261215T150505Z_mongodb/summary.json) |

Each directory also has `timeline.jsonl` with every request. Time 0 is the moment just before the failure command. The MongoDB run is marked `dirty` because the result files of the API run were not committed yet. The code was the same.

## API failure

The requests read one link through nginx, about 10 per second.

| Time, s | Event |
|---|---|
| 0.0 | `docker stop` of api-2 |
| 0.3 | First failed request, 502 |
| 4.0 | Monitoring reports the system as degraded |
| 31.1 | `docker start` of api-2 |
| 34.0 | Monitoring reports the system as up |
| 34.4 | First answer from api-2 |

api-1 answered during the whole failure. nginx stops using a failed server for 3 seconds and then tries it again with a real request, so about one request every 5 seconds failed while api-2 was down.

nginx could hide these failures by repeating the request on the other API. This is switched off on purpose: a repeated redirect or POST could count a click twice or create two links.

### Problem found and fixed

An [earlier run](../logs/experiments/20261215T144640Z_api/timeline.md) passed its checks but showed 3.7 seconds in which **every** request got 502 although api-1 was healthy.

1. The API closes an idle connection after 5 seconds.
2. Monitoring sends a request through nginx every 5 seconds. With one API stopped, all of these go to the other one, so nginx sometimes reused a connection that was just being closed.
3. That one error made nginx exclude the healthy API for 3 seconds.

nginx now closes idle connections after 3 seconds, before the API does. A test that provoked this timing, with 720 requests and one API stopped, gave 81 responses with 502 before the change and none after it.

The [first run](../logs/experiments/20261215T144523Z_api/timeline.md) is also kept. Its request times are about 2 seconds too long because the client used `localhost`, which Windows tries over IPv6 first.

## MongoDB primary failure

The load was 2 new links, 5 reads and 2 clicks per second.

| Time, s | Event |
|---|---|
| 0.0 | `docker kill` of the primary, mongo3 |
| 0.4 | First 503 for reads, writes and clicks |
| 2.4 | Monitoring reports the system as down |
| 10.0 | First successful read, write and click |
| 11.7 | A direct query sees mongo2 as primary. The election was earlier, because writes already worked |
| 13.4 | Monitoring reports the new primary. The system is degraded with two of three members |
| 40.8 | `docker start` of mongo3 |
| 43.2 | mongo3 is seen as a secondary |
| 48.4 | Monitoring reports the system as up |

Most of the 10 seconds is the default MongoDB election timeout (`electionTimeoutMillis`, 10 s): the other members wait that long without a heartbeat before they start an election. The setting was not changed for the experiment.

### Data check

- All 106 links confirmed with 201 before, during and after the failure were read back with the right address.
- 106 clicks were confirmed with a redirect, and analytics shows 106. Another 18 clicks got 503 and were not counted.
- The dead-letter queue stayed empty.

Clicks did not wait in RabbitMQ during the outage. A redirect first reads the link from MongoDB, so without a primary the request ends with 503 before a message is sent.

## CAP

**What was observed.** While there was no primary, the system refused reads and writes with 503. It did not return old data or accept a write that could be lost. After the election everything confirmed earlier was still there.

**Why.** Writes are confirmed only after a majority of members, two of three, have them. A new primary needs votes from a majority too, and a member with older data than the voters is not elected. So the new primary has every confirmed write. Reads go to the primary.

On the MongoDB path Linqo therefore prefers consistency to availability (CP). The price is about 10 seconds without links and redirects after a primary crash.

**What is different elsewhere.** Analytics are eventually consistent: clicks go through a queue, so the total can be behind for a short time. The API instances keep no state, so losing one does not raise a consistency question.

**What was not tested.** A crash is not a network partition, and only one member was lost. By design, with two members lost there is no majority, and writes stay unavailable until one returns. This was not measured.

## Repeat the experiments

The system must be running and monitoring must report it as up:

```sh
python tests/experiments/failure_experiments.py api
python tests/experiments/failure_experiments.py mongodb
```

Each run takes about a minute. The script finds the target itself, always starts the stopped container again and writes a new directory in `logs/experiments/`. It leaves test links to `example.com` in the database.

## Who did what

Student C, Kurlykov Yevgenii (GitHub: ZxZxZ143), ordered the experiments. Claude wrote the script and this document, ran the experiments and found and fixed the nginx problem. Students A and B did not take part in these runs.
