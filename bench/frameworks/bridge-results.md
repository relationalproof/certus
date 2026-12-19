# DOM read comparison

[Method and interpretation](../BRIDGE.md) · [Raw samples](bridge.json)

## Requests per job

Two separate untimed replays per version had identical counts. Application includes setup, hydration, and eleven interactions. Checks are the twelve inbox inspections. Isolation covers the two job marker probes.

| Operation | Application before | Checks before | Isolation before | Total before | Application after | Checks after | Isolation after | Total after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| append | 40 | 0 | 0 | 40 | 40 | 0 | 0 | 40 |
| append-many | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 10 |
| attr | 2 | 0 | 2 | 4 | 2 | 0 | 2 | 4 |
| build | 26 | 0 | 0 | 26 | 26 | 0 | 0 | 26 |
| children | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 29 |
| connected | 10 | 0 | 0 | 10 | 10 | 0 | 0 | 10 |
| lookup | 45 | 168 | 2 | 215 | 24 | 72 | 2 | 98 |
| lookup-text | 0 | 0 | 0 | 0 | 1 | 10 | 0 | 11 |
| parent | 3 | 0 | 0 | 3 | 3 | 0 | 0 | 3 |
| remove | 40 | 0 | 0 | 40 | 40 | 0 | 0 | 40 |
| set-attr | 0 | 0 | 1 | 1 | 0 | 0 | 1 | 1 |
| set-text | 12 | 0 | 0 | 12 | 12 | 0 | 0 | 12 |
| tag | 29 | 0 | 0 | 29 | 29 | 0 | 0 | 29 |
| text | 22 | 124 | 0 | 146 | 14 | 30 | 0 | 44 |
| **Total** | 268 | 292 | 5 | 565 | 240 | 112 | 5 | 357 |

## Closed-loop throughput and latency

Each row pools four runs. Rate uses total jobs divided by total seconds. The range shows individual run rates. Latency percentiles use nearest rank.

| Workers | Version | Jobs | Jobs/s | Range | Median (ms) | p95 (ms) | p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | before | 474 | 22.26 | 15.74–27.73 | 161.28 | 316.16 | 422.64 |
| 4 | after | 459 | 21.66 | 17.30–28.16 | 171.33 | 322.64 | 420.87 |
| 16 | before | 482 | 18.66 | 11.44–28.86 | 692.19 | 1784.65 | 2244.90 |
| 16 | after | 502 | 22.97 | 17.12–30.63 | 632.71 | 1099.31 | 1274.62 |
| 32 | before | 412 | 12.93 | 8.25–21.45 | 1926.63 | 4762.24 | 6305.28 |
| 32 | after | 399 | 15.66 | 13.24–18.46 | 1911.99 | 2982.86 | 3413.82 |

## Adjacent pairs

Each pair shows before / after, regardless of which ran first. Load is the starting one-minute host load average.

| Workers | Round | First | Load | Jobs/s | p95 (ms) | p99 (ms) |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 4 | 1 | before | 116.09 / 119.09 | 15.74 / 17.54 | 422.64 / 420.87 | 516.64 / 490.43 |
| 4 | 2 | after | 135.22 / 139.94 | 25.18 / 17.30 | 267.21 / 335.12 | 308.51 / 413.35 |
| 4 | 3 | before | 136.29 / 133.22 | 21.73 / 24.37 | 269.33 / 250.56 | 368.72 / 323.65 |
| 4 | 4 | after | 121.56 / 125.18 | 27.73 / 28.16 | 210.89 / 199.92 | 236.23 / 209.03 |
| 16 | 1 | after | 124.10 / 120.13 | 11.44 / 17.12 | 2244.90 / 1276.46 | 2728.79 / 1468.46 |
| 16 | 2 | before | 133.75 / 136.17 | 14.24 / 18.96 | 1736.63 / 1110.88 | 1942.65 / 1182.09 |
| 16 | 3 | after | 128.68 / 130.16 | 28.86 / 25.66 | 751.17 / 938.72 | 885.71 / 1059.69 |
| 16 | 4 | before | 116.47 / 116.14 | 25.35 / 30.63 | 928.63 / 752.15 | 1136.12 / 874.59 |
| 32 | 1 | before | 127.03 / 132.11 | 8.25 / 13.24 | 6305.28 / 3284.47 | 7076.07 / 3788.84 |
| 32 | 2 | after | 138.49 / 135.60 | 15.06 / 14.05 | 2790.09 / 3249.22 | 3072.32 / 3778.44 |
| 32 | 3 | before | 132.16 / 132.40 | 11.88 / 17.90 | 3675.54 / 2668.27 | 4703.12 / 2997.76 |
| 32 | 4 | after | 114.13 / 116.21 | 21.45 / 18.46 | 1842.12 / 2231.87 | 1920.03 / 2285.71 |

## Single-CPU pairs

Median CPU milliseconds in 40 alternating [job pairs](bridge-cpu.json). The paired column takes the median of after minus before. The total adds both costs within each job before taking medians.

| Process | Before | After | Paired difference | Lower after |
| --- | ---: | ---: | ---: | ---: |
| Python | 21.16 | 16.72 | -4.22 | 40 / 40 |
| Rattle and QuickJS | 54.02 | 52.55 | -1.12 | 31 / 40 |
| Total | 75.46 | 69.41 | -5.16 | 38 / 40 |
