# api experiment: passed

commit 4961b0106034ba74898f87345b8c3f51645b9bfa (dirty tree: False)

| elapsed s | UTC time | event |
|---|---|---|
| -10.1 | 2026-12-15T15:38:43.589Z | preflight ok |
| -10.0 | 2026-12-15T15:38:43.640Z | baseline start |
| 0.0 | 2026-12-15T15:38:53.641Z | failure command |
| 0.3 | 2026-12-15T15:38:53.948Z | first failed request: 502 |
| 1.3 | 2026-12-15T15:38:54.960Z | failure returned |
| 5.0 | 2026-12-15T15:38:58.646Z | monitoring system up -> degraded |
| 28.6 | 2026-12-15T15:39:22.249Z | last failed request: 504 |
| 31.3 | 2026-12-15T15:39:24.961Z | restart command |
| 31.7 | 2026-12-15T15:39:25.368Z | restart returned |
| 35.0 | 2026-12-15T15:39:28.653Z | monitoring system degraded -> up |
| 35.2 | 2026-12-15T15:39:28.873Z | recovered |

| check | result | detail |
|---|---|---|
| baseline saw both instances | pass | ['api-1', 'api-2'] |
| survivor served throughout | pass | longest gap 237 ms |
| longest gap without any success < 10 s | pass | 237 ms |
| stopped instance rejoined | pass | 33683 |
| system up at end | pass | up |
