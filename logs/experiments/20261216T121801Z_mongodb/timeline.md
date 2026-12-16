# mongodb experiment: passed

commit 4deb13e93db2b4b3398e7724a59addfb364b2401 (dirty tree: True)

| elapsed s | UTC time | event |
|---|---|---|
| -12.0 | 2026-12-16T12:18:01.665Z | preflight ok |
| -12.0 | 2026-12-16T12:18:01.681Z | baseline start |
| 0.0 | 2026-12-16T12:18:13.669Z | failure command |
| 0.2 | 2026-12-16T12:18:13.885Z | first failed read: 503 |
| 0.2 | 2026-12-16T12:18:13.905Z | failure returned |
| 0.5 | 2026-12-16T12:18:14.182Z | first failed write: 503 |
| 0.5 | 2026-12-16T12:18:14.182Z | first failed click: 503 |
| 1.0 | 2026-12-16T12:18:14.682Z | monitoring system up -> down |
| 9.5 | 2026-12-16T12:18:23.182Z | last failed write: 503 |
| 9.5 | 2026-12-16T12:18:23.185Z | last failed click: 503 |
| 9.8 | 2026-12-16T12:18:23.485Z | last failed read: 503 |
| 11.3 | 2026-12-16T12:18:24.997Z | primary seen: mongo1 -> mongo3 |
| 13.0 | 2026-12-16T12:18:26.683Z | monitoring system down -> degraded |
| 40.4 | 2026-12-16T12:18:54.100Z | new primary and writes seen |
| 40.4 | 2026-12-16T12:18:54.101Z | restart command |
| 40.7 | 2026-12-16T12:18:54.402Z | restart returned |
| 55.0 | 2026-12-16T12:19:08.683Z | monitoring system degraded -> up |
| 55.3 | 2026-12-16T12:19:09.012Z | recovered |

| check | result | detail |
|---|---|---|
| a new primary was elected | pass | mongo1 -> mongo3 |
| writes succeeded again | pass | 10910 |
| write outage at most 30 s | pass | 10910 |
| monitoring reported not up within 15 s | pass | 1012 |
| every acknowledged link readable with the right original_url | pass | 117 checked, unreadable [] |
| click total stable and acknowledged <= total <= acknowledged + uncertain | pass | {'acknowledged': 117, 'uncertain': 19, 'total': 117, 'lower': 117, 'upper': 136, 'within_bounds': True} |
| dead_letters did not grow | pass | 0 -> 0 |
| old primary rejoined as secondary | pass | secondary |
| system up at end | pass | up |
