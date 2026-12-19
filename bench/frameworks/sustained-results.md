# Sustained inbox results

[Method and interpretation](../SUSTAINED.md) · [Raw timings and memory samples](sustained.json)

Each row combines three closed-loop trials. Rates count successes per measured second, including the time spent on failures and draining active jobs. Latency percentiles pool successful jobs only.

## Throughput and latency

| Workers | Mode | Jobs | Failures | Jobs/s | Range across runs | Median (ms) | p95 (ms) | p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Fresh | 144 | 0 | 5.80 | 5.16–6.26 | 163.56 | 212.20 | 329.50 |
| 1 | Pool | 146 | 0 | 9.44 | 9.21–9.89 | 101.29 | 148.80 | 181.27 |
| 1 | Reuse | 145 | 0 | 9.04 | 8.59–9.72 | 107.63 | 142.11 | 211.46 |
| 4 | Fresh | 196 | 0 | 12.62 | 10.98–14.46 | 295.94 | 492.11 | 587.15 |
| 4 | Pool | 394 | 0 | 25.69 | 20.69–32.39 | 139.05 | 276.71 | 326.16 |
| 4 | Reuse | 385 | 0 | 25.07 | 18.45–29.91 | 143.76 | 284.06 | 330.01 |
| 8 | Fresh | 273 | 0 | 16.62 | 10.53–25.23 | 412.76 | 871.67 | 1113.76 |
| 8 | Pool | 369 | 0 | 22.83 | 13.99–35.56 | 265.42 | 669.36 | 1110.71 |
| 8 | Reuse | 304 | 0 | 19.33 | 11.89–29.66 | 349.49 | 762.20 | 1282.79 |
| 16 | Fresh | 261 | 0 | 15.03 | 11.92–21.16 | 937.32 | 1665.67 | 1954.53 |
| 16 | Pool | 513 | 0 | 28.30 | 15.43–58.87 | 342.34 | 1865.16 | 2689.25 |
| 16 | Reuse | 354 | 0 | 20.71 | 12.43–34.55 | 609.12 | 1433.73 | 1775.26 |
| 32 | Fresh | 265 | 0 | 13.43 | 7.86–18.92 | 1980.18 | 4916.04 | 6076.89 |
| 32 | Pool | 419 | 0 | 22.55 | 9.32–50.49 | 816.82 | 3526.24 | 4738.28 |
| 32 | Reuse | 413 | 0 | 21.23 | 15.38–28.81 | 1323.28 | 2767.88 | 3353.28 |

## Preparation and occupied memory

Preparation is the median time to start all idle adapters and Rattle sessions. Fresh jobs pay for startup inside the timer. PSS values cover all occupied workers. Changes are medians of within-run differences.

| Workers | Mode | Preparation (ms) | Before (MiB) | After (MiB) | Change (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Fresh | — | 12.36 | 12.31 | -0.02 |
| 1 | Pool | 60.10 | 12.26 | 12.34 | 0.08 |
| 1 | Reuse | 52.95 | 12.27 | 12.37 | 0.10 |
| 4 | Fresh | — | 45.37 | 45.43 | -0.01 |
| 4 | Pool | 72.00 | 45.41 | 45.72 | 0.32 |
| 4 | Reuse | 86.44 | 45.42 | 45.65 | 0.38 |
| 8 | Fresh | — | 89.68 | 89.70 | 0.02 |
| 8 | Pool | 223.41 | 89.57 | 90.12 | 0.55 |
| 8 | Reuse | 327.86 | 89.68 | 90.04 | 0.34 |
| 16 | Fresh | — | 176.93 | 176.89 | 0.09 |
| 16 | Pool | 454.57 | 177.10 | 177.89 | 0.75 |
| 16 | Reuse | 491.12 | 176.99 | 177.78 | 0.67 |
| 32 | Fresh | — | 350.00 | 349.58 | -0.26 |
| 32 | Pool | 673.31 | 349.76 | 351.26 | 1.50 |
| 32 | Reuse | 541.80 | 350.42 | 351.60 | 1.17 |

## Separate four-worker memory run

Each point is one combined PSS snapshot in MiB while all four documents are still open.

| Mode | Job 1 | Job 10 | Job 25 | Job 50 | Last minus first |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh | 45.67 | 45.81 | 45.89 | 45.75 | 0.08 |
| Pool | 45.73 | 45.92 | 45.92 | 46.11 | 0.38 |
| Reuse | 45.93 | 46.03 | 46.06 | 46.07 | 0.14 |

## Extended run at 32 workers

Each mode ran once for at least 30 seconds and admitted at least 320 jobs. The [extended samples](long-run.json) are separate from the three-run tables above.

| Mode | Jobs | Failures | Seconds | Jobs/s | Median (ms) | p95 (ms) | p99 (ms) | Jobs per worker (min–max) | PSS before / after (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fresh | 740 | 0 | 31.03 | 23.85 | 1192.88 | 2258.04 | 3294.30 | 21–25 | 350.67 / 351.33 |
| Pool | 846 | 0 | 31.44 | 26.91 | 1037.08 | 2180.73 | 2676.10 | 24–29 | 351.29 / 353.30 |
| Reuse | 549 | 0 | 31.43 | 17.47 | 1752.79 | 2818.55 | 3376.05 | 15–20 | 351.31 / 352.98 |
