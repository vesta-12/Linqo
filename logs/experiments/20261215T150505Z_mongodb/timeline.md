# mongodb experiment: passed

commit a943107e2a16d42c65e64cdd34f3f3cb906926c9 (dirty tree: True)

| elapsed s | UTC time | event |
|---|---|---|
| -12.7 | 2026-12-15T15:05:06.301Z | preflight ok |
| -12.6 | 2026-12-15T15:05:06.353Z | baseline start |
| 0.0 | 2026-12-15T15:05:18.992Z | failure command |
| 0.4 | 2026-12-15T15:05:19.358Z | monitoring system up -> degraded |
| 0.4 | 2026-12-15T15:05:19.357Z | first failed read: 503 |
| 0.4 | 2026-12-15T15:05:19.358Z | first failed click: 503 |
| 0.4 | 2026-12-15T15:05:19.358Z | first failed write: 503 |
| 0.7 | 2026-12-15T15:05:19.723Z | failure returned |
| 2.4 | 2026-12-15T15:05:21.363Z | monitoring system degraded -> down |
| 8.9 | 2026-12-15T15:05:27.867Z | last failed write: 503 |
| 8.9 | 2026-12-15T15:05:27.867Z | last failed click: 503 |
| 9.0 | 2026-12-15T15:05:27.953Z | last failed read: 503 |
| 10.7 | 2026-12-15T15:05:29.713Z | primary seen: mongo3 -> mongo2 |
| 13.4 | 2026-12-15T15:05:32.359Z | monitoring system down -> degraded |
| 40.8 | 2026-12-15T15:05:59.763Z | new primary and writes seen |
| 40.8 | 2026-12-15T15:05:59.763Z | restart command |
| 41.3 | 2026-12-15T15:06:00.293Z | restart returned |
| 48.4 | 2026-12-15T15:06:07.359Z | monitoring system degraded -> up |
| 48.8 | 2026-12-15T15:06:07.808Z | recovered |

| check | result | detail |
|---|---|---|
| a new primary was elected | pass | mongo3 -> mongo2 |
| writes succeeded again | pass | 10118 |
| every acknowledged link readable with the right original_url | pass | 106 checked, unreadable [] |
| click total stable and acknowledged <= total <= acknowledged + uncertain | pass | {'acknowledged': 106, 'uncertain': 18, 'total': 106, 'lower': 106, 'upper': 124, 'within_bounds': True} |
| dead_letters did not grow | pass | 0 -> 0 |
| old primary rejoined as secondary | pass | secondary |
| system up at end | pass | up |
