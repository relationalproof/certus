# Offline batch bytecode cache results

See [methods and interpretation](../BATCH-CACHE.md). Each timed row pools four cold batches of 96 jobs. Per-job latency starts at dispatch to a Python worker. Durations and CPU are in milliseconds.

## Initial run

### Timed batches

| Workers | Mode | Jobs/s | p50 | p95 | p99 | Mean CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | source | 15.33 | 64.44 | 78.90 | 98.00 | 61.60 | 0.57 | 15.16, 15.02, 14.14, 17.35 |
| 1 | cached | 18.73 | 53.51 | 68.63 | 87.42 | 50.57 | 0.98 | 16.89, 24.22, 16.41, 19.16 |
| 4 | source | 57.57 | 63.06 | 100.83 | 155.70 | 59.49 | 0.49 | 51.59, 63.92, 45.15, 81.30 |
| 4 | cached | 67.02 | 50.22 | 109.72 | 172.39 | 50.00 | 0.89 | 84.19, 76.39, 49.22, 69.46 |
| 16 | source | 108.32 | 88.38 | 206.58 | 327.00 | 69.67 | 0.57 | 124.29, 94.21, 86.87, 148.02 |
| 16 | cached | 98.94 | 82.16 | 210.26 | 311.30 | 65.86 | 1.02 | 93.47, 92.29, 93.15, 122.54 |
| 32 | source | 77.64 | 168.93 | 523.18 | 752.62 | 83.49 | 0.64 | 79.54, 114.79, 61.97, 70.93 |
| 32 | cached | 69.51 | 177.22 | 522.68 | 672.31 | 85.09 | 1.15 | 92.32, 96.38, 53.34, 56.85 |

Starting one-minute load averages ranged from 51.95 to 78.95.

### Cache activity

Each cached batch started empty. The four distinct entries occupied 875,994 bytes out of the 12 MiB payload budget. No entries were evicted and no compiles failed.

| Workers | Requests | Hits | Waits for a pending compile | Compiles | Faster cached batches |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1536 | 1520 | 0 | 16 | 4/4 |
| 4 | 1536 | 1494 | 26 | 16 | 3/4 |
| 16 | 1536 | 1471 | 49 | 16 | 1/4 |
| 32 | 1536 | 1462 | 58 | 16 | 1/4 |

### Live process memory

One separate checkpoint per mode and width, in MiB of proportional set size. All jobs held a live page and JS heap.

| Workers | Mode | Processes | Dispatcher | Python workers | Rattle and QuickJS | Total |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | source | 4 | 15.32 | 15.52 | 4.41 | 35.26 |
| 1 | cached | 4 | 16.50 | 15.44 | 4.12 | 36.06 |
| 4 | source | 13 | 15.41 | 61.46 | 14.22 | 91.09 |
| 4 | cached | 13 | 17.33 | 61.18 | 13.08 | 91.58 |
| 16 | source | 49 | 18.12 | 242.76 | 53.20 | 314.08 |
| 16 | cached | 49 | 20.92 | 241.66 | 48.64 | 311.21 |
| 32 | source | 97 | 21.26 | 482.62 | 105.10 | 608.98 |
| 32 | cached | 97 | 30.40 | 480.39 | 95.98 | 606.76 |

## Repeat

### Timed batches

| Workers | Mode | Jobs/s | p50 | p95 | p99 | Mean CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | source | 13.12 | 72.51 | 98.48 | 131.06 | 68.24 | 0.60 | 13.48, 13.52, 12.55, 12.97 |
| 1 | cached | 15.19 | 62.56 | 83.93 | 137.15 | 58.51 | 1.24 | 15.88, 16.88, 13.33, 15.15 |
| 4 | source | 39.48 | 79.63 | 179.07 | 277.47 | 70.70 | 0.60 | 53.06, 47.57, 34.57, 30.74 |
| 4 | cached | 39.72 | 78.62 | 174.48 | 214.46 | 64.64 | 1.16 | 47.49, 49.66, 31.92, 35.47 |
| 16 | source | 43.31 | 212.76 | 651.69 | 1289.17 | 91.47 | 0.71 | 45.32, 51.17, 48.46, 33.21 |
| 16 | cached | 45.23 | 178.98 | 585.29 | 1579.21 | 84.71 | 1.19 | 48.01, 58.94, 44.63, 35.41 |
| 32 | source | 40.13 | 344.72 | 1215.38 | 1800.64 | 106.47 | 0.77 | 48.80, 52.48, 35.63, 31.18 |
| 32 | cached | 34.15 | 414.33 | 1232.19 | 1675.18 | 112.23 | 1.41 | 41.06, 38.02, 29.30, 30.92 |

Starting one-minute load averages ranged from 40.41 to 90.29.

### Cache activity

Each cached batch started empty. The four distinct entries occupied 875,994 bytes out of the 12 MiB payload budget. No entries were evicted and no compiles failed.

| Workers | Requests | Hits | Waits for a pending compile | Compiles | Faster cached batches |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1536 | 1520 | 0 | 16 | 4/4 |
| 4 | 1536 | 1500 | 20 | 16 | 2/4 |
| 16 | 1536 | 1494 | 26 | 16 | 3/4 |
| 32 | 1536 | 1502 | 18 | 16 | 0/4 |

### Live process memory

One separate checkpoint per mode and width, in MiB of proportional set size. All jobs held a live page and JS heap.

| Workers | Mode | Processes | Dispatcher | Python workers | Rattle and QuickJS | Total |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | source | 4 | 15.19 | 15.38 | 4.42 | 35.00 |
| 1 | cached | 4 | 16.41 | 15.36 | 4.11 | 35.87 |
| 4 | source | 13 | 15.50 | 61.30 | 14.22 | 91.02 |
| 4 | cached | 13 | 17.31 | 61.10 | 13.07 | 91.48 |
| 16 | source | 49 | 18.11 | 242.73 | 53.13 | 313.97 |
| 16 | cached | 49 | 20.92 | 241.73 | 48.56 | 311.21 |
| 32 | source | 97 | 21.27 | 482.74 | 105.01 | 609.02 |
| 32 | cached | 97 | 30.49 | 480.65 | 95.93 | 607.07 |
