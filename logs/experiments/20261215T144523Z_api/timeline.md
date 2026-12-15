# api experiment: passed

commit 148f27eb64249331ec1e75fe6ab22575363d37d1 (dirty tree: False)

| elapsed s | UTC time | event |
|---|---|---|
| -12.1 | 2026-12-15T14:45:25.856Z | preflight ok |
| -10.0 | 2026-12-15T14:45:27.960Z | baseline start |
| -1.0 | 2026-12-15T14:45:36.969Z | monitoring system up -> degraded |
| 0.0 | 2026-12-15T14:45:37.960Z | failure command |
| 1.6 | 2026-12-15T14:45:39.556Z | failure returned |
| 2.3 | 2026-12-15T14:45:40.262Z | first failed request: 504 |
| 31.6 | 2026-12-15T14:46:09.557Z | restart command |
| 32.3 | 2026-12-15T14:46:10.247Z | restart returned |
| 32.3 | 2026-12-15T14:46:10.270Z | last failed request: 502 |
| 39.0 | 2026-12-15T14:46:16.976Z | monitoring system degraded -> up |
| 41.3 | 2026-12-15T14:46:19.262Z | recovered |

| check | result | detail |
|---|---|---|
| baseline saw both instances | pass | ['api-1', 'api-2'] |
| survivor served throughout | pass | longest gap 243 ms |
| longest gap without any success < 10 s | pass | 2043 ms |
| stopped instance rejoined | pass | 38286 |
| system up at end | pass | up |
