# Sibling navigation and placement results

See the [method and raw data](../SIBLINGS.md). Times show median / nearest-rank p95 in milliseconds. Ratios divide the baseline median by the candidate median. Counts compare the candidate with the baseline within each round.

## Complete walks in worker CPU time

| Rows | Walk | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| 64 | First | 0.027 / 0.028 | 0.022 / 0.023 | 1.20× | 21 / 0 / 0 |
| 64 | Repeated | 0.024 / 0.025 | 0.017 / 0.018 | 1.37× | 21 / 0 / 0 |
| 64 | Reverse | 0.025 / 0.026 | 0.019 / 0.019 | 1.35× | 21 / 0 / 0 |
| 64 | After move | 0.024 / 0.025 | 0.020 / 0.021 | 1.19× | 20 / 0 / 1 |
| 128 | First | 0.058 / 0.107 | 0.040 / 0.056 | 1.45× | 21 / 0 / 0 |
| 128 | Repeated | 0.055 / 0.095 | 0.033 / 0.057 | 1.67× | 20 / 0 / 1 |
| 128 | Reverse | 0.057 / 0.099 | 0.035 / 0.063 | 1.64× | 21 / 0 / 0 |
| 128 | After move | 0.056 / 0.095 | 0.038 / 0.055 | 1.47× | 21 / 0 / 0 |
| 256 | First | 0.146 / 0.260 | 0.075 / 0.077 | 1.93× | 21 / 0 / 0 |
| 256 | Repeated | 0.142 / 0.284 | 0.065 / 0.075 | 2.20× | 21 / 0 / 0 |
| 256 | Reverse | 0.145 / 0.257 | 0.067 / 0.070 | 2.17× | 21 / 0 / 0 |
| 256 | After move | 0.144 / 0.273 | 0.072 / 0.079 | 1.99× | 21 / 0 / 0 |
| 512 | First | 0.429 / 0.801 | 0.146 / 0.235 | 2.93× | 21 / 0 / 0 |
| 512 | Repeated | 0.420 / 0.779 | 0.127 / 0.219 | 3.30× | 21 / 0 / 0 |
| 512 | Reverse | 0.431 / 0.814 | 0.132 / 0.220 | 3.26× | 21 / 0 / 0 |
| 512 | After move | 0.425 / 0.792 | 0.143 / 0.238 | 2.96× | 21 / 0 / 0 |
| 1024 | First | 2.129 / 2.871 | 0.361 / 0.502 | 5.90× | 21 / 0 / 0 |
| 1024 | Repeated | 1.528 / 2.651 | 0.262 / 0.453 | 5.83× | 21 / 0 / 0 |
| 1024 | Reverse | 1.459 / 2.665 | 0.281 / 0.464 | 5.18× | 21 / 0 / 0 |
| 1024 | After move | 1.494 / 3.064 | 0.291 / 0.484 | 5.14× | 21 / 0 / 0 |

## Preact full index rebuilds at 1,024 rows

| Version | Operation | Rebuilds | Slots written by rebuilds | Rebuilds at tail |
| --- | --- | ---: | ---: | ---: |
| first | Mount | 2049 | 525825 | 2049 |
| first | Move and insert | 3 | 2050 | 1 |
| first | Remove | 1 | 1024 | 0 |
| final | Mount | 0 | 0 | 0 |
| final | Move and insert | 1 | 1025 | 0 |
| final | Remove | 1 | 1024 | 0 |

## Final index at 1,024 rows in worker CPU time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 12.427 / 13.178 | 11.419 / 19.699 | 1.09× | 18 / 0 / 3 |
| Preact | Move and insert | 6.137 / 7.768 | 4.867 / 6.379 | 1.26× | 19 / 0 / 2 |
| Preact | Remove | 7.273 / 9.035 | 5.489 / 7.387 | 1.33× | 20 / 0 / 1 |
| Vue | Mount | 8.767 / 11.224 | 8.826 / 9.453 | 0.99× | 11 / 0 / 10 |
| Vue | Move and insert | 3.765 / 7.130 | 3.744 / 4.634 | 1.01× | 13 / 0 / 8 |
| Vue | Remove | 2.861 / 3.578 | 2.826 / 3.295 | 1.01× | 13 / 0 / 8 |
| React | Mount | 11.172 / 14.209 | 11.264 / 15.216 | 0.99× | 8 / 0 / 13 |
| React | Move and insert | 24.995 / 37.414 | 25.167 / 30.900 | 0.99× | 6 / 0 / 15 |
| React | Remove | 3.076 / 4.805 | 3.256 / 3.737 | 0.94× | 13 / 0 / 8 |

## Final index at 1,024 rows in elapsed time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 16.543 / 17.641 | 15.560 / 26.868 | 1.06× | 18 / 0 / 3 |
| Preact | Move and insert | 6.526 / 8.341 | 5.231 / 6.895 | 1.25× | 19 / 0 / 2 |
| Preact | Remove | 7.582 / 9.605 | 5.753 / 7.821 | 1.32× | 20 / 0 / 1 |
| Vue | Mount | 12.758 / 16.582 | 12.789 / 13.646 | 1.00× | 11 / 0 / 10 |
| Vue | Move and insert | 4.138 / 8.392 | 4.160 / 5.075 | 0.99× | 12 / 0 / 9 |
| Vue | Remove | 3.099 / 3.964 | 3.066 / 3.623 | 1.01× | 11 / 0 / 10 |
| React | Mount | 15.653 / 20.086 | 15.647 / 21.595 | 1.00× | 10 / 0 / 11 |
| React | Move and insert | 26.446 / 40.544 | 26.511 / 33.167 | 1.00× | 7 / 0 / 14 |
| React | Remove | 3.409 / 5.306 | 3.607 / 4.169 | 0.95× | 13 / 0 / 8 |

## Repeated final index at 1,024 rows in worker CPU time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 13.312 / 22.997 | 12.035 / 20.254 | 1.11× | 17 / 0 / 4 |
| Preact | Move and insert | 7.653 / 9.826 | 6.303 / 12.008 | 1.21× | 16 / 0 / 5 |
| Preact | Remove | 8.526 / 13.140 | 7.320 / 15.241 | 1.16× | 17 / 0 / 4 |
| Vue | Mount | 8.977 / 15.558 | 9.400 / 14.330 | 0.96× | 9 / 0 / 12 |
| Vue | Move and insert | 5.129 / 8.073 | 5.115 / 9.820 | 1.00× | 11 / 0 / 10 |
| Vue | Remove | 3.292 / 6.700 | 3.179 / 6.569 | 1.04× | 12 / 0 / 9 |
| React | Mount | 11.554 / 17.105 | 11.343 / 21.556 | 1.02× | 13 / 0 / 8 |
| React | Move and insert | 26.973 / 40.427 | 27.900 / 45.222 | 0.97× | 7 / 0 / 14 |
| React | Remove | 3.541 / 7.854 | 3.586 / 4.271 | 0.99× | 12 / 0 / 9 |

## Repeated final index at 1,024 rows in elapsed time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 18.023 / 33.811 | 16.519 / 27.172 | 1.09× | 17 / 0 / 4 |
| Preact | Move and insert | 8.173 / 10.746 | 6.834 / 13.233 | 1.20× | 14 / 0 / 7 |
| Preact | Remove | 9.030 / 14.084 | 7.708 / 16.157 | 1.17× | 15 / 0 / 6 |
| Vue | Mount | 13.226 / 22.390 | 13.751 / 21.105 | 0.96× | 9 / 0 / 12 |
| Vue | Move and insert | 5.591 / 9.135 | 5.608 / 10.970 | 1.00× | 11 / 0 / 10 |
| Vue | Remove | 3.619 / 7.578 | 3.494 / 7.502 | 1.04× | 12 / 0 / 9 |
| React | Mount | 16.406 / 23.452 | 15.984 / 29.701 | 1.03× | 12 / 0 / 9 |
| React | Move and insert | 28.565 / 44.599 | 29.796 / 50.268 | 0.96× | 6 / 0 / 15 |
| React | Remove | 3.955 / 8.887 | 4.011 / 4.921 | 0.99× | 12 / 0 / 9 |

## First index at 1,024 rows in worker CPU time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 26.659 / 29.753 | 44.366 / 47.213 | 0.60× | 0 / 0 / 21 |
| Preact | Move and insert | 17.136 / 19.409 | 15.478 / 17.380 | 1.11× | 17 / 0 / 4 |
| Preact | Remove | 18.684 / 20.289 | 16.533 / 17.904 | 1.13× | 20 / 0 / 1 |
| Vue | Mount | 18.743 / 21.755 | 19.338 / 20.881 | 0.97× | 10 / 0 / 11 |
| Vue | Move and insert | 10.732 / 12.009 | 11.279 / 12.126 | 0.95× | 5 / 0 / 16 |
| Vue | Remove | 6.387 / 7.207 | 6.490 / 6.937 | 0.98× | 13 / 0 / 8 |
| React | Mount | 24.189 / 27.640 | 23.949 / 27.082 | 1.01× | 12 / 0 / 9 |
| React | Move and insert | 45.532 / 48.144 | 47.093 / 48.399 | 0.97× | 6 / 0 / 15 |
| React | Remove | 8.281 / 9.357 | 8.046 / 9.507 | 1.03× | 10 / 0 / 11 |

## First index at 1,024 rows in elapsed time

| Framework | Operation | Baseline | Candidate | Ratio | Faster / tied / slower |
| --- | --- | ---: | ---: | ---: | ---: |
| Preact | Mount | 36.394 / 46.046 | 57.077 / 66.294 | 0.64× | 0 / 0 / 21 |
| Preact | Move and insert | 19.104 / 23.321 | 17.887 / 21.930 | 1.07× | 17 / 0 / 4 |
| Preact | Remove | 20.553 / 25.697 | 17.893 / 20.219 | 1.15× | 19 / 0 / 2 |
| Vue | Mount | 26.979 / 38.409 | 28.524 / 36.504 | 0.95× | 6 / 0 / 15 |
| Vue | Move and insert | 12.691 / 14.404 | 13.026 / 15.742 | 0.97× | 7 / 0 / 14 |
| Vue | Remove | 7.306 / 8.507 | 7.330 / 9.353 | 1.00× | 14 / 0 / 7 |
| React | Mount | 32.658 / 45.575 | 32.936 / 41.870 | 0.99× | 11 / 0 / 10 |
| React | Move and insert | 50.248 / 65.674 | 51.941 / 56.590 | 0.97× | 7 / 0 / 14 |
| React | Remove | 9.410 / 11.970 | 9.309 / 10.819 | 1.01× | 9 / 0 / 12 |

## React synchronous update CPU

Search share is the median of the within-trial CPU fractions. Requests cover the whole update including its final flush. The separate counting run found zero requests inside every search.

| Rows | Edit | Searches | Fiber sibling steps | Requests | Control | Timed | Search | Search share |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | Last to first | 127 | 8001 | 6 | 0.9859 / 1.5129 | 1.0168 / 1.1007 | 0.3106 / 0.3316 | 30.4% |
| 128 | First to last | 1 | 0 | 3 | 0.5976 / 1.1369 | 0.5864 / 0.8492 | 0.0005 / 0.0011 | 0.1% |
| 128 | Move and insert | 128 | 8128 | 8 | 1.0450 / 1.8652 | 1.0713 / 1.2585 | 0.3176 / 0.3302 | 29.8% |
| 512 | Last to first | 511 | 130305 | 18 | 7.2419 / 12.7883 | 7.4252 / 9.0083 | 4.8207 / 5.6810 | 65.4% |
| 512 | First to last | 1 | 0 | 3 | 2.0383 / 3.3069 | 2.0442 / 2.4245 | 0.0006 / 0.0008 | 0.0% |
| 512 | Move and insert | 512 | 130816 | 20 | 7.3605 / 9.8497 | 7.4558 / 12.7090 | 4.8598 / 7.0096 | 65.3% |
| 1024 | Last to first | 1023 | 522753 | 34 | 26.3554 / 32.4881 | 25.4288 / 32.9578 | 19.5970 / 24.1366 | 77.1% |
| 1024 | First to last | 1 | 0 | 3 | 4.3261 / 7.8084 | 4.0268 / 9.5383 | 0.0007 / 0.0019 | 0.0% |
| 1024 | Move and insert | 1024 | 523776 | 36 | 25.1488 / 31.3233 | 25.6808 / 38.0886 | 19.8430 / 28.1244 | 76.6% |
