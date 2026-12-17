# api experiment: passed

commit c3c745174b95ad5c25f8254c4023cd1dcc2ce6ed (dirty tree: False)

| elapsed s | UTC time | event |
|---|---|---|
| -10.0 | 2026-12-15T14:46:40.477Z | preflight ok |
| -10.0 | 2026-12-15T14:46:40.497Z | baseline start |
| 0.0 | 2026-12-15T14:46:50.497Z | failure command |
| 0.3 | 2026-12-15T14:46:50.804Z | first failed request: 502 |
| 2.0 | 2026-12-15T14:46:52.510Z | failure returned |
| 3.0 | 2026-12-15T14:46:53.504Z | monitoring system up -> degraded |
| 32.0 | 2026-12-15T14:47:22.510Z | restart command |
| 32.5 | 2026-12-15T14:47:23.027Z | restart returned |
| 33.7 | 2026-12-15T14:47:24.201Z | last failed request: 502 |
| 39.0 | 2026-12-15T14:47:29.508Z | monitoring system degraded -> up |
| 39.0 | 2026-12-15T14:47:29.534Z | recovered |

| check | result | detail |
|---|---|---|
| baseline saw both instances | pass | ['api-1', 'api-2'] |
| survivor served throughout | pass | longest gap 3714 ms |
| longest gap without any success < 10 s | pass | 3714 ms |
| stopped instance rejoined | pass | 37765 |
| system up at end | pass | up |
