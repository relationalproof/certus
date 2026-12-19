# Concurrent React inbox results

[Method](../CONCURRENCY.md) · [Raw batches](concurrency.json)

Each row covers 21 batches. Time and memory cells show median / nearest-rank p95. The batch clock starts before launch and stops at the last result. Rates divide completed sessions by total measured seconds.

## Throughput and failures

| Sessions | Engine | Attempts | Failed | Failure rate | Completed/s | Batch time (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Certus | 21 | 0 | 0.00% | 7.03 | 131.83 / 197.37 |
| 1 | Chromium | 21 | 0 | 0.00% | 3.63 | 275.31 / 442.09 |
| 4 | Certus | 84 | 0 | 0.00% | 16.33 | 233.31 / 357.27 |
| 4 | Chromium | 84 | 0 | 0.00% | 7.71 | 552.89 / 874.68 |
| 8 | Certus | 168 | 0 | 0.00% | 16.48 | 468.73 / 862.76 |
| 8 | Chromium | 168 | 0 | 0.00% | 9.99 | 849.13 / 1191.44 |
| 16 | Certus | 336 | 0 | 0.00% | 20.54 | 758.20 / 1292.92 |
| 16 | Chromium | 336 | 0 | 0.00% | 12.64 | 1144.91 / 2008.32 |
| 32 | Certus | 672 | 0 | 0.00% | 17.53 | 1569.52 / 3213.87 |
| 32 | Chromium | 672 | 0 | 0.00% | 13.63 | 1750.65 / 4083.28 |

## Successful session latency

Times pool individual sessions. The ready clock ends after hydration checks. The last column starts when all sessions are ready or have failed to start.

| Sessions | Engine | Ready (ms) | Start to completion (ms) | Eleven interactions (ms) |
| ---: | --- | ---: | ---: | ---: |
| 1 | Certus | 87.62 / 153.96 | 131.83 / 197.37 | 43.69 / 58.23 |
| 1 | Chromium | 202.11 / 351.57 | 275.31 / 442.09 | 69.76 / 146.52 |
| 4 | Certus | 109.31 / 223.06 | 211.66 / 350.64 | 66.21 / 172.88 |
| 4 | Chromium | 334.39 / 553.99 | 547.95 / 874.68 | 133.83 / 411.69 |
| 8 | Certus | 163.62 / 402.17 | 419.17 / 862.18 | 147.09 / 490.17 |
| 8 | Chromium | 497.87 / 699.24 | 837.13 / 1191.44 | 291.18 / 561.46 |
| 16 | Certus | 282.00 / 503.50 | 675.86 / 1254.27 | 298.86 / 694.61 |
| 16 | Chromium | 689.88 / 1350.80 | 1138.98 / 2008.32 | 469.02 / 913.76 |
| 32 | Certus | 556.18 / 948.29 | 1418.80 / 3119.46 | 701.14 / 2213.60 |
| 32 | Chromium | 1315.32 / 2569.25 | 1725.57 / 4083.18 | 458.04 / 1587.71 |

## After hydration

The interaction rate counts completed eleven-action workflows per second after the synchronized release. PSS covers all engine descendants held open after the last result. Only fully successful batches have a memory sample.

| Sessions | Engine | Workflows/s | PSS samples | Total PSS (MiB) | PSS per session (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Certus | 21.88 | 21 | 12.53 / 12.82 | 12.53 / 12.82 |
| 1 | Chromium | 14.05 | 21 | 190.94 / 202.40 | 190.94 / 202.40 |
| 4 | Certus | 42.39 | 21 | 46.16 / 46.58 | 11.54 / 11.65 |
| 4 | Chromium | 21.29 | 21 | 254.95 / 264.11 | 63.74 / 66.03 |
| 8 | Certus | 36.93 | 21 | 90.45 / 91.12 | 11.31 / 11.39 |
| 8 | Chromium | 26.27 | 21 | 336.51 / 346.43 | 42.06 / 43.30 |
| 16 | Certus | 41.29 | 21 | 178.16 / 178.60 | 11.14 / 11.16 |
| 16 | Chromium | 31.14 | 21 | 501.20 / 508.43 | 31.32 / 31.78 |
| 32 | Certus | 28.29 | 21 | 352.39 / 353.43 | 11.01 / 11.04 |
| 32 | Chromium | 38.74 | 21 | 834.08 / 842.27 | 26.07 / 26.32 |

## Paired timing comparisons

Counts show how often Certus finished sooner / tied / finished later than Chromium in the same round. Only pairs with all sessions successful in both batches are included.

| Sessions | Through release | Release through last result | Full batch |
| ---: | ---: | ---: | ---: |
| 1 | 21 / 0 / 0 | 16 / 0 / 5 | 21 / 0 / 0 |
| 4 | 21 / 0 / 0 | 19 / 0 / 2 | 21 / 0 / 0 |
| 8 | 21 / 0 / 0 | 16 / 0 / 5 | 20 / 0 / 1 |
| 16 | 20 / 0 / 1 | 15 / 0 / 6 | 19 / 0 / 2 |
| 32 | 20 / 0 / 1 | 7 / 0 / 14 | 16 / 0 / 5 |
