# api experiment: passed

commit 4deb13e93db2b4b3398e7724a59addfb364b2401 (dirty tree: False)

| elapsed s | UTC time | event |
|---|---|---|
| -10.0 | 2026-12-16T12:17:16.522Z | preflight ok |
| -10.0 | 2026-12-16T12:17:16.547Z | baseline start |
| 0.0 | 2026-12-16T12:17:26.548Z | failure command |
| 0.3 | 2026-12-16T12:17:26.851Z | first failed request: 502 |
| 0.6 | 2026-12-16T12:17:27.109Z | failure returned |
| 4.0 | 2026-12-16T12:17:30.547Z | monitoring system up -> degraded |
| 30.6 | 2026-12-16T12:17:57.113Z | restart command |
| 30.8 | 2026-12-16T12:17:57.374Z | restart returned |
| 31.1 | 2026-12-16T12:17:57.649Z | last failed request: 502 |
| 34.0 | 2026-12-16T12:18:00.547Z | monitoring system degraded -> up |
| 34.9 | 2026-12-16T12:18:01.403Z | recovered |

| check | result | detail |
|---|---|---|
| baseline saw both instances | pass | ['api-1', 'api-2'] |
| survivor served throughout | pass | longest gap 264 ms |
| longest gap without any success < 2 s | pass | 264 ms |
| monitoring reported not up within 15 s | pass | 4000 |
| stopped instance rejoined | pass | 34742 |
| system up at end | pass | up |
