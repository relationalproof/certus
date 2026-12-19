# Batched list edits

See the [method and findings](../MUTATIONS.md), [timings](scale-replay.json), and [request trace](scale-replay-calls.json).

Each cell shows the median / nearest-rank p95 in milliseconds across 21 verified trials.

| Framework | Rows | Engine | Mount | Move and insert | Remove |
| --- | ---: | --- | ---: | ---: | ---: |
| Preact | 64 | Certus | 2.550 / 5.207 | 1.337 / 1.724 | 1.217 / 1.370 |
| Preact | 64 | Chromium | 2.825 / 7.956 | 1.992 / 7.996 | 1.288 / 16.340 |
| Preact | 128 | Certus | 4.964 / 8.122 | 2.174 / 3.155 | 1.797 / 2.535 |
| Preact | 128 | Chromium | 4.197 / 10.492 | 2.408 / 7.330 | 3.391 / 9.516 |
| Preact | 256 | Certus | 8.181 / 15.467 | 3.791 / 5.186 | 3.934 / 5.472 |
| Preact | 256 | Chromium | 5.273 / 8.544 | 4.948 / 10.096 | 3.766 / 7.207 |
| Preact | 512 | Certus | 18.097 / 27.588 | 8.955 / 11.664 | 6.984 / 7.983 |
| Preact | 512 | Chromium | 7.913 / 13.094 | 7.434 / 25.585 | 3.300 / 6.621 |
| Preact | 1024 | Certus | 39.729 / 54.868 | 20.659 / 24.207 | 20.134 / 22.860 |
| Preact | 1024 | Chromium | 10.182 / 26.425 | 11.388 / 24.818 | 5.483 / 9.148 |
| Vue | 64 | Certus | 2.187 / 4.006 | 1.098 / 2.589 | 0.655 / 0.837 |
| Vue | 64 | Chromium | 3.312 / 10.546 | 2.839 / 4.895 | 1.145 / 2.516 |
| Vue | 128 | Certus | 3.644 / 6.223 | 1.540 / 2.941 | 1.139 / 1.641 |
| Vue | 128 | Chromium | 4.545 / 18.426 | 2.798 / 26.206 | 1.749 / 6.232 |
| Vue | 256 | Certus | 7.641 / 9.510 | 2.488 / 3.025 | 2.110 / 4.301 |
| Vue | 256 | Chromium | 4.629 / 9.366 | 6.178 / 28.909 | 2.986 / 9.848 |
| Vue | 512 | Certus | 13.666 / 17.986 | 6.287 / 8.446 | 3.800 / 4.273 |
| Vue | 512 | Chromium | 9.182 / 17.776 | 5.699 / 16.198 | 2.200 / 7.704 |
| Vue | 1024 | Certus | 30.328 / 39.606 | 13.408 / 20.594 | 7.532 / 10.000 |
| Vue | 1024 | Chromium | 10.846 / 18.557 | 7.336 / 44.637 | 3.624 / 6.659 |
| React | 64 | Certus | 2.830 / 3.681 | 1.861 / 2.390 | 1.059 / 1.798 |
| React | 64 | Chromium | 6.654 / 18.212 | 3.388 / 10.326 | 2.412 / 6.778 |
| React | 128 | Certus | 5.875 / 8.680 | 3.516 / 4.819 | 1.624 / 2.030 |
| React | 128 | Chromium | 7.765 / 22.476 | 5.163 / 13.766 | 2.589 / 5.875 |
| React | 256 | Certus | 10.566 / 14.674 | 8.016 / 9.585 | 2.697 / 4.030 |
| React | 256 | Chromium | 7.228 / 13.388 | 6.726 / 26.405 | 5.247 / 8.950 |
| React | 512 | Certus | 21.351 / 29.799 | 21.988 / 26.738 | 4.781 / 7.452 |
| React | 512 | Chromium | 10.769 / 47.924 | 12.409 / 19.067 | 5.106 / 9.385 |
| React | 1024 | Certus | 55.597 / 64.217 | 73.114 / 83.898 | 9.556 / 11.228 |
| React | 1024 | Chromium | 15.460 / 48.240 | 17.835 / 45.678 | 4.683 / 10.320 |

## Untimed Certus request counts

Each operation has its own 128-request budget. The last two columns count the append-many requests included in the totals.

| Framework | Rows | Mount | Move and insert | Remove | Mount batches of appends | Move and insert batches of appends |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preact | 64 | 4 | 3 | 1 | 0 | 0 |
| Preact | 128 | 7 | 3 | 1 | 0 | 0 |
| Preact | 256 | 12 | 3 | 1 | 0 | 0 |
| Preact | 512 | 22 | 3 | 1 | 0 | 0 |
| Preact | 1024 | 43 | 3 | 1 | 0 | 0 |
| Vue | 64 | 4 | 3 | 1 | 0 | 0 |
| Vue | 128 | 7 | 3 | 1 | 0 | 0 |
| Vue | 256 | 12 | 3 | 1 | 0 | 0 |
| Vue | 512 | 22 | 3 | 1 | 0 | 0 |
| Vue | 1024 | 43 | 3 | 1 | 0 | 0 |
| React | 64 | 10 | 6 | 3 | 2 | 2 |
| React | 128 | 15 | 8 | 3 | 4 | 4 |
| React | 256 | 24 | 12 | 3 | 8 | 8 |
| React | 512 | 42 | 20 | 3 | 16 | 16 |
| React | 1024 | 78 | 36 | 3 | 32 | 32 |
