# api experiment: passed

commit a943107e2a16d42c65e64cdd34f3f3cb906926c9 (dirty tree: False)

| elapsed s | UTC time | event |
|---|---|---|
| -10.0 | 2026-12-15T15:04:05.773Z | preflight ok |
| -10.0 | 2026-12-15T15:04:05.801Z | baseline start |
| 0.0 | 2026-12-15T15:04:15.802Z | failure command |
| 0.3 | 2026-12-15T15:04:16.111Z | first failed request: 502 |
| 1.1 | 2026-12-15T15:04:16.912Z | failure returned |
| 4.0 | 2026-12-15T15:04:19.810Z | monitoring system up -> degraded |
| 29.4 | 2026-12-15T15:04:45.207Z | last failed request: 504 |
| 31.1 | 2026-12-15T15:04:46.913Z | restart command |
| 31.7 | 2026-12-15T15:04:47.498Z | restart returned |
| 34.0 | 2026-12-15T15:04:49.812Z | monitoring system degraded -> up |
| 34.7 | 2026-12-15T15:04:50.501Z | recovered |

| check | result | detail |
|---|---|---|
| baseline saw both instances | pass | ['api-1', 'api-2'] |
| survivor served throughout | pass | longest gap 213 ms |
| longest gap without any success < 10 s | pass | 213 ms |
| stopped instance rejoined | pass | 34423 |
| system up at end | pass | up |
