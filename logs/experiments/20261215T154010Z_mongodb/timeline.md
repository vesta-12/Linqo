# mongodb experiment: passed

commit 4961b0106034ba74898f87345b8c3f51645b9bfa (dirty tree: True)

| elapsed s | UTC time | event |
|---|---|---|
| -12.3 | 2026-12-15T15:40:10.577Z | preflight ok |
| -12.2 | 2026-12-15T15:40:10.631Z | baseline start |
| 0.0 | 2026-12-15T15:40:22.848Z | failure command |
| 0.3 | 2026-12-15T15:40:23.135Z | first failed click: 503 |
| 0.3 | 2026-12-15T15:40:23.135Z | first failed write: 503 |
| 0.4 | 2026-12-15T15:40:23.234Z | first failed read: 503 |
| 0.8 | 2026-12-15T15:40:23.635Z | failure returned |
| 1.8 | 2026-12-15T15:40:24.652Z | monitoring system up -> degraded |
| 3.8 | 2026-12-15T15:40:26.640Z | monitoring system degraded -> down |
| 8.8 | 2026-12-15T15:40:31.636Z | last failed click: 503 |
| 8.8 | 2026-12-15T15:40:31.636Z | last failed write: 503 |
| 8.8 | 2026-12-15T15:40:31.637Z | last failed read: 503 |
| 11.6 | 2026-12-15T15:40:34.442Z | primary seen: mongo2 -> mongo1 |
| 15.8 | 2026-12-15T15:40:38.639Z | monitoring system down -> degraded |
| 40.8 | 2026-12-15T15:41:03.689Z | new primary and writes seen |
| 40.8 | 2026-12-15T15:41:03.696Z | restart command |
| 41.6 | 2026-12-15T15:41:04.483Z | restart returned |
| 48.8 | 2026-12-15T15:41:11.634Z | monitoring system degraded -> up |
| 49.1 | 2026-12-15T15:41:11.996Z | recovered |

| check | result | detail |
|---|---|---|
| a new primary was elected | pass | mongo2 -> mongo1 |
| writes succeeded again | pass | 10178 |
| every acknowledged link readable with the right original_url | pass | 107 checked, unreadable [] |
| click total stable and acknowledged <= total <= acknowledged + uncertain | pass | {'acknowledged': 107, 'uncertain': 18, 'total': 107, 'lower': 107, 'upper': 125, 'within_bounds': True} |
| dead_letters did not grow | pass | 0 -> 0 |
| old primary rejoined as secondary | pass | secondary |
| system up at end | pass | up |
