# Sibling edit comparison

[Method and interpretation](../EDITS.md) · [Raw samples](edits.json)

## Requests per job

Two separate untimed replays per version had identical counts. Application includes setup, hydration, and eleven interactions. Checks are the twelve inbox inspections. Isolation covers the two job marker probes.

| Operation | Application before | Checks before | Isolation before | Total before | Application after | Checks after | Isolation after | Total after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| append | 40 | 0 | 0 | 40 | 0 | 0 | 0 | 0 |
| append-many | 10 | 0 | 0 | 10 | 11 | 0 | 0 | 11 |
| attr | 2 | 0 | 2 | 4 | 2 | 0 | 2 | 4 |
| build | 26 | 0 | 0 | 26 | 26 | 0 | 0 | 26 |
| children | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 29 |
| connected | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 10 |
| edit-many | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 6 |
| lookup | 24 | 72 | 2 | 98 | 24 | 72 | 2 | 98 |
| lookup-text | 1 | 10 | 0 | 11 | 1 | 10 | 0 | 11 |
| parent | 3 | 0 | 0 | 3 | 3 | 0 | 0 | 3 |
| remove | 40 | 0 | 0 | 40 | 0 | 0 | 0 | 0 |
| set-attr | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 |
| set-text | 12 | 0 | 0 | 12 | 12 | 0 | 0 | 12 |
| tag | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 29 |
| text | 14 | 30 | 0 | 44 | 14 | 30 | 0 | 44 |
| **Total** | 240 | 112 | 5 | 357 | 167 | 112 | 5 | 284 |

## Transactions with sibling edits

Each row compares the same evaluation. The two request columns include all operations in the turn. Removals and appends count individual actions after expanding groups. Writes include other connected edits, such as text changes.

| Turn | Requests before | Requests after | Removals | Appends | Writes | Epoch |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| search | 25 | 14 | 6 | 8 | 13 | 3 |
| filter | 10 | 7 | 2 | 2 | 6 | 4 |
| next | 27 | 12 | 8 | 10 | 17 | 5 |
| previous | 27 | 12 | 8 | 10 | 17 | 9 |
| return | 27 | 12 | 8 | 10 | 17 | 10 |
| empty | 11 | 4 | 8 | 0 | 9 | 11 |
| clear | 19 | 12 | 0 | 10 | 9 | 12 |

## Closed-loop throughput and latency

Each row pools four runs. Rate uses total jobs divided by total seconds. The range shows individual run rates. Latency percentiles use nearest rank.

| Workers | Version | Jobs | Jobs/s | Range | Median (ms) | p95 (ms) | p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | before | 1214 | 60.09 | 51.50–69.35 | 64.75 | 85.28 | 97.23 |
| 4 | after | 1301 | 64.51 | 52.65–72.64 | 59.61 | 81.73 | 93.29 |
| 16 | before | 2704 | 132.77 | 111.56–142.63 | 114.21 | 173.83 | 215.11 |
| 16 | after | 2322 | 113.13 | 77.01–146.59 | 122.76 | 257.16 | 348.96 |
| 32 | before | 2064 | 99.83 | 71.69–117.85 | 291.85 | 527.23 | 776.54 |
| 32 | after | 2534 | 122.10 | 81.83–143.72 | 238.55 | 436.77 | 531.75 |

## Adjacent pairs

Each pair shows before / after, regardless of which ran first. Load is the starting one-minute host load average.

| Workers | Round | First | Load | Jobs/s | p95 (ms) | p99 (ms) |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 4 | 1 | before | 20.87 / 22.40 | 58.22 / 68.41 | 86.77 / 69.37 | 94.79 / 71.88 |
| 4 | 2 | after | 40.22 / 42.07 | 51.50 / 52.65 | 95.43 / 93.29 | 112.04 / 103.52 |
| 4 | 3 | before | 42.60 / 41.67 | 61.35 / 64.44 | 79.88 / 74.44 | 89.86 / 79.54 |
| 4 | 4 | after | 38.45 / 40.41 | 69.35 / 72.64 | 70.17 / 66.73 | 79.24 / 80.21 |
| 16 | 1 | after | 23.03 / 21.73 | 136.35 / 146.59 | 166.39 / 138.05 | 195.77 / 157.80 |
| 16 | 2 | before | 33.26 / 33.88 | 142.63 / 77.01 | 147.33 / 326.65 | 170.95 / 372.00 |
| 16 | 3 | after | 40.62 / 40.50 | 140.50 / 125.08 | 155.73 / 172.28 | 172.63 / 196.62 |
| 16 | 4 | before | 38.33 / 39.11 | 111.56 / 104.96 | 211.08 / 255.80 | 250.29 / 384.72 |
| 32 | 1 | before | 25.83 / 29.63 | 103.24 / 141.57 | 442.95 / 289.15 | 500.57 / 339.15 |
| 32 | 2 | after | 39.29 / 36.61 | 71.69 / 81.83 | 780.93 / 544.85 | 882.53 / 604.00 |
| 32 | 3 | before | 38.36 / 41.52 | 106.43 / 121.94 | 463.21 / 354.91 | 601.68 / 456.45 |
| 32 | 4 | after | 38.99 / 39.18 | 117.85 / 143.72 | 430.24 / 293.71 | 487.59 / 330.43 |

## Follow-up at 16 workers

The [eight new pairs](edits-repeat.json) are separate from the first four. Values show before / after. The final row pools jobs and elapsed seconds for throughput and individual durations for percentiles.

| Round | First | Load | Jobs | Jobs/s | p95 (ms) | p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | after | 76.28 / 72.30 | 128 / 106 | 23.10 / 18.36 | 960.35 / 1306.28 | 1032.63 / 1449.31 |
| 2 | before | 82.85 / 84.78 | 173 / 144 | 33.26 / 26.77 | 841.23 / 1181.68 | 1236.26 / 1272.88 |
| 3 | after | 88.95 / 88.16 | 255 / 213 | 47.33 / 41.11 | 524.53 / 724.19 | 690.03 / 817.53 |
| 4 | before | 86.13 / 83.24 | 376 / 275 | 73.44 / 53.31 | 302.33 / 435.53 | 364.29 / 486.41 |
| 5 | after | 86.62 / 84.50 | 199 / 316 | 37.52 / 56.92 | 604.49 / 630.30 | 667.04 / 814.38 |
| 6 | before | 89.09 / 90.52 | 173 / 125 | 32.24 / 22.90 | 676.83 / 964.17 | 729.84 / 1122.40 |
| 7 | after | 103.94 / 93.92 | 154 / 166 | 27.54 / 31.33 | 903.44 / 719.25 | 1005.01 / 944.59 |
| 8 | before | 105.30 / 107.78 | 180 / 214 | 33.38 / 39.73 | 674.77 / 561.50 | 1006.25 / 749.90 |
| All | — | — | 1638 / 1559 | 38.18 / 36.10 | 758.48 / 897.03 | 973.04 / 1233.87 |

## Single-CPU pairs

Median CPU milliseconds in 40 alternating [job pairs](edits-cpu.json). The paired column takes the median of after minus before. The total adds both costs within each job before taking medians.

| Process | Before | After | Paired difference | Lower after |
| --- | ---: | ---: | ---: | ---: |
| Python | 13.31 | 11.79 | -1.40 | 38 / 40 |
| Rattle and QuickJS | 36.64 | 35.10 | -0.96 | 27 / 40 |
| Total | 50.15 | 46.55 | -2.38 | 29 / 40 |
