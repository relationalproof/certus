# Pool profiling results

[Method and interpretation](../POOL-PROFILE.md) · [Per-job samples](pool-profile.json)

## Paired controls

Rates pool completed jobs and elapsed seconds across four runs. The range covers individual run rates. Latencies are in milliseconds. Driver CPU and runnable wait are percentages of elapsed time for the Node.js main thread.

| Workers | Mode | Jobs | Jobs/s | Range | Median | p95 | p99 | Driver CPU | Driver wait |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | control | 690 | 33.71 | 21.82–43.67 | 102.07 | 213.38 | 301.07 | 7.82% | 8.92% |
| 4 | profile | 670 | 32.74 | 24.93–37.39 | 112.48 | 190.86 | 256.14 | 7.78% | 8.37% |
| 16 | control | 1298 | 62.47 | 41.64–97.08 | 229.50 | 491.91 | 588.55 | 12.12% | 39.53% |
| 16 | profile | 1487 | 71.73 | 44.56–91.35 | 190.76 | 401.12 | 543.49 | 13.11% | 35.82% |
| 32 | control | 1066 | 47.72 | 19.08–107.77 | 406.97 | 1679.13 | 2788.78 | 8.80% | 71.99% |
| 32 | profile | 1443 | 67.61 | 28.20–102.24 | 373.57 | 950.34 | 2194.75 | 11.56% | 65.31% |

## Wall time by job

Mean milliseconds in the same jobs. The eight components sum to the job time before rounding. The slowest group takes the longest 5% of profiled jobs at each width, rounded up.

| Workers | Group | Jobs | Total | Driver and pipes | Open and finish | Adapter | Begin and commit | Exchange outside bridge | Bridge transfer | Bridge handling | Rattle round trips |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | All | 670 | 121.27 | 7.45 | 10.81 | 0.77 | 3.28 | 59.85 | 20.64 | 3.66 | 14.80 |
| 4 | Slowest 5% | 34 | 237.37 | 12.60 | 18.11 | 0.97 | 7.13 | 98.25 | 55.74 | 5.61 | 38.96 |
| 16 | All | 1487 | 220.06 | 20.19 | 16.46 | 1.14 | 8.85 | 83.86 | 49.68 | 5.27 | 34.62 |
| 16 | Slowest 5% | 75 | 476.35 | 44.70 | 32.34 | 1.90 | 21.30 | 147.81 | 129.22 | 9.31 | 89.77 |
| 32 | All | 1443 | 461.96 | 79.53 | 25.33 | 2.10 | 23.89 | 121.64 | 116.38 | 7.87 | 85.21 |
| 32 | Slowest 5% | 73 | 1584.07 | 296.11 | 62.64 | 4.07 | 79.99 | 251.75 | 477.02 | 22.53 | 389.96 |

## CPU and runnable wait

Mean milliseconds for the same groups. Each profiled job made 565 synchronous bridge calls. Bridge wall time spans the last three components above. CPU and runnable wait overlap the wall intervals.

| Workers | Group | Jobs | Bridge wall | QuickJS CPU outside bridge | Bridge CPU in QuickJS | Python CPU | Rattle CPU | QuickJS wait | Python wait | Rattle wait |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | All | 670 | 39.10 | 46.42 | 2.53 | 25.79 | 3.03 | 31.79 | 33.23 | 4.21 |
| 4 | Slowest 5% | 34 | 100.30 | 53.19 | 2.98 | 33.09 | 3.70 | 97.38 | 81.65 | 8.72 |
| 16 | All | 1487 | 89.56 | 46.72 | 2.92 | 30.54 | 3.27 | 78.66 | 76.42 | 8.86 |
| 16 | Slowest 5% | 75 | 228.30 | 55.01 | 3.78 | 41.80 | 4.31 | 198.99 | 196.14 | 20.11 |
| 32 | All | 1443 | 209.46 | 50.00 | 3.38 | 37.30 | 3.83 | 166.82 | 180.20 | 17.41 |
| 32 | Slowest 5% | 73 | 889.51 | 60.67 | 5.60 | 61.90 | 6.15 | 552.26 | 765.02 | 67.85 |

## Variation within each profiled run

Each pair shows mean milliseconds for all jobs and for the slowest 5% selected within that run. Load is the host one-minute load average at the start.

| Workers | Round | Load | Jobs | Total | Bridge | Driver and pipes | QuickJS CPU | QuickJS wait | Python wait |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 1 | 35.18 | 163 | 125.35 / 184.78 | 39.69 / 71.42 | 7.65 / 8.23 | 49.78 / 53.33 | 34.67 / 69.50 | 34.02 / 54.20 |
| 4 | 2 | 70.59 | 128 | 159.18 / 314.98 | 57.13 / 150.68 | 9.49 / 17.12 | 51.41 / 58.45 | 53.27 / 134.36 | 49.83 / 116.95 |
| 4 | 3 | 74.91 | 189 | 107.22 / 155.68 | 32.11 / 48.72 | 7.41 / 12.20 | 47.80 / 54.18 | 23.60 / 49.76 | 28.38 / 44.87 |
| 4 | 4 | 71.56 | 190 | 106.20 / 190.54 | 33.38 / 76.09 | 5.95 / 10.28 | 47.74 / 54.52 | 22.99 / 73.22 | 26.19 / 59.77 |
| 16 | 1 | 39.41 | 237 | 351.56 / 632.91 | 156.44 / 335.57 | 33.99 / 63.73 | 56.06 / 61.49 | 139.51 / 240.98 | 135.32 / 287.85 |
| 16 | 2 | 58.67 | 473 | 172.47 / 287.14 | 66.55 / 124.89 | 16.16 / 27.74 | 47.98 / 53.77 | 53.62 / 105.63 | 55.78 / 107.86 |
| 16 | 3 | 72.59 | 349 | 234.08 / 428.72 | 93.44 / 184.36 | 20.76 / 29.71 | 50.55 / 57.69 | 88.81 / 204.40 | 80.89 / 156.82 |
| 16 | 4 | 65.77 | 428 | 188.40 / 351.54 | 74.81 / 164.13 | 16.53 / 27.44 | 47.16 / 54.56 | 64.35 / 153.32 | 62.99 / 138.82 |
| 32 | 1 | 57.41 | 394 | 419.54 / 673.89 | 187.46 / 347.76 | 66.24 / 102.48 | 54.08 / 59.81 | 156.35 / 264.34 | 160.17 / 285.87 |
| 32 | 2 | 58.54 | 361 | 459.86 / 831.26 | 200.46 / 464.18 | 86.87 / 133.16 | 55.11 / 61.08 | 159.33 / 293.79 | 174.89 / 383.48 |
| 32 | 3 | 76.45 | 156 | 1097.60 / 2574.54 | 570.51 / 1607.79 | 212.62 / 434.46 | 61.09 / 74.21 | 388.62 / 915.58 | 496.58 / 1354.47 |
| 32 | 4 | 63.71 | 532 | 308.40 / 492.67 | 125.98 / 226.02 | 45.37 / 67.18 | 49.44 / 56.73 | 114.62 / 204.38 | 105.86 / 184.93 |
