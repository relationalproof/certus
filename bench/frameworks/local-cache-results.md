# Worker-local bytecode cache results

See [methods and interpretation](../LOCAL-CACHE.md). Each timed row pools six batches of 96 jobs. Times are in milliseconds. The memfd rows use one shared cache. The local rows use one cache per worker.

## Initial run

### Cold batches

Starting one-minute load averages ranged from 112.96 to 141.8.

| Workers | Mode | Jobs/s | p50 | p95 | p99 | CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 16 | source | 42.47 | 240.99 | 643.14 | 1075.40 | 89.64 | 0.68 | 39.27, 44.13, 38.34, 48.09, 46.27, 40.57 |
| 16 | memfd | 37.27 | 229.96 | 829.38 | 1229.14 | 85.57 | 1.15 | 31.63, 32.89, 35.79, 46.28, 45.09, 36.69 |
| 16 | local | 37.51 | 221.97 | 845.06 | 1446.19 | 89.60 | 0.70 | 36.52, 34.38, 38.64, 34.98, 45.25, 37.17 |
| 32 | source | 31.36 | 476.11 | 1531.77 | 2233.59 | 111.54 | 0.82 | 29.20, 29.94, 35.56, 37.05, 29.12, 29.20 |
| 32 | memfd | 26.72 | 552.51 | 1826.01 | 2196.90 | 114.55 | 1.35 | 26.46, 23.70, 27.03, 28.63, 32.06, 24.14 |
| 32 | local | 25.57 | 510.48 | 2042.02 | 2550.85 | 121.89 | 0.87 | 25.85, 25.04, 24.34, 30.63, 22.82, 25.98 |

### Throughput change with local caching

| Workers | Baseline | Change | Faster rounds |
| ---: | --- | ---: | ---: |
| 16 | source | -11.68% | 1/6 |
| 16 | memfd | 0.66% | 5/6 |
| 32 | source | -18.46% | 0/6 |
| 32 | memfd | -4.32% | 3/6 |

### First and subsequent jobs on each worker

Service times include worker startup when it overlaps the first request. The counts cover all six batches.

| Workers | Mode | First jobs | First p50 | First p95 | Later jobs | Later p50 | Later p95 | Compiles | Waits | Hits |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 96 | 474.52 | 1092.46 | 480 | 215.22 | 517.79 | — | — | — |
| 16 | memfd | 96 | 597.81 | 1260.06 | 480 | 208.57 | 482.57 | 24 | 20 | 2260 |
| 16 | local | 96 | 650.92 | 1492.26 | 480 | 197.34 | 423.61 | 384 | 0 | 1920 |
| 32 | source | 192 | 851.82 | 2027.40 | 384 | 353.15 | 1134.85 | — | — | — |
| 32 | memfd | 192 | 1137.74 | 2137.96 | 384 | 363.08 | 1041.99 | 24 | 58 | 2222 |
| 32 | local | 192 | 1258.10 | 2413.83 | 384 | 341.98 | 1073.90 | 768 | 0 | 1536 |

### Live memory in MiB

Each checkpoint covers one held page per worker. Sealed pages count each retained object once per cache.

| Workers | Mode | Processes | Dispatcher PSS | Python PSS | Child PSS | Total PSS | Sealed pages | PSS + sealed pages |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 49 | 18.33 | 170.26 | 53.08 | 241.68 | 0.00 | 241.68 |
| 16 | local | 49 | 16.22 | 170.13 | 48.53 | 234.88 | 10.81 | 245.69 |
| 16 | memfd | 49 | 20.12 | 168.27 | 48.52 | 236.92 | 0.68 | 237.59 |
| 32 | source | 97 | 21.59 | 338.38 | 105.01 | 464.98 | 0.00 | 464.98 |
| 32 | local | 97 | 21.62 | 339.21 | 95.78 | 456.61 | 21.63 | 478.23 |
| 32 | memfd | 97 | 27.44 | 335.36 | 95.77 | 458.58 | 0.68 | 459.25 |

## Repeat

### Cold batches

Starting one-minute load averages ranged from 101.93 to 128.73.

| Workers | Mode | Jobs/s | p50 | p95 | p99 | CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 16 | source | 53.04 | 184.48 | 473.61 | 626.44 | 85.41 | 0.67 | 45.98, 39.38, 48.87, 59.24, 65.70, 74.55 |
| 16 | memfd | 50.84 | 147.34 | 558.55 | 840.12 | 80.37 | 1.13 | 38.27, 54.53, 47.88, 54.58, 54.33, 62.72 |
| 16 | local | 50.01 | 141.62 | 559.31 | 1230.97 | 83.15 | 0.70 | 39.33, 55.93, 45.64, 62.83, 44.54, 60.98 |
| 32 | source | 38.41 | 337.47 | 1166.09 | 1760.77 | 106.23 | 0.81 | 29.78, 31.99, 41.55, 36.60, 50.84, 49.21 |
| 32 | memfd | 34.59 | 321.41 | 1244.85 | 1702.23 | 106.97 | 1.34 | 27.89, 31.07, 34.72, 32.31, 42.46, 45.23 |
| 32 | local | 31.82 | 328.64 | 1548.92 | 1882.01 | 116.55 | 0.90 | 27.81, 37.08, 28.57, 34.52, 33.26, 31.63 |

### Throughput change with local caching

| Workers | Baseline | Change | Faster rounds |
| ---: | --- | ---: | ---: |
| 16 | source | -5.72% | 2/6 |
| 16 | memfd | -1.63% | 3/6 |
| 32 | source | -17.16% | 1/6 |
| 32 | memfd | -8.02% | 2/6 |

### First and subsequent jobs on each worker

Service times include worker startup when it overlaps the first request. The counts cover all six batches.

| Workers | Mode | First jobs | First p50 | First p95 | Later jobs | Later p50 | Later p95 | Compiles | Waits | Hits |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 96 | 309.58 | 593.62 | 480 | 162.69 | 411.51 | — | — | — |
| 16 | memfd | 96 | 428.73 | 880.54 | 480 | 133.09 | 350.39 | 24 | 44 | 2236 |
| 16 | local | 96 | 458.65 | 1237.26 | 480 | 128.34 | 302.72 | 384 | 0 | 1920 |
| 32 | source | 192 | 545.55 | 1544.29 | 384 | 251.77 | 888.95 | — | — | — |
| 32 | memfd | 192 | 618.65 | 1578.14 | 384 | 251.82 | 816.23 | 24 | 36 | 2244 |
| 32 | local | 192 | 900.81 | 1859.67 | 384 | 218.10 | 620.87 | 768 | 0 | 1536 |

### Live memory in MiB

Each checkpoint covers one held page per worker. Sealed pages count each retained object once per cache.

| Workers | Mode | Processes | Dispatcher PSS | Python PSS | Child PSS | Total PSS | Sealed pages | PSS + sealed pages |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 49 | 18.51 | 171.07 | 53.15 | 242.74 | 0.00 | 242.74 |
| 16 | local | 49 | 16.54 | 171.30 | 48.58 | 236.42 | 10.81 | 247.23 |
| 16 | memfd | 49 | 19.96 | 169.49 | 48.54 | 237.99 | 0.68 | 238.67 |
| 32 | source | 97 | 21.65 | 339.45 | 105.05 | 466.15 | 0.00 | 466.15 |
| 32 | local | 97 | 21.81 | 340.31 | 95.76 | 457.87 | 21.63 | 479.50 |
| 32 | memfd | 97 | 27.70 | 336.35 | 95.81 | 459.86 | 0.68 | 460.53 |
