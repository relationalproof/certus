# Framework performance samples

Each cell shows the median / p95 in milliseconds or MiB. Each framework and engine pair has 21 fresh sessions. Repeated calls use the median of 10 samples within each session before computing percentiles across sessions.

See the [method and interpretation](../FRAMEWORK-PERFORMANCE.md) and [raw samples](perf.json).

## Fresh processes and memory

| Engine | Start (ms) | Ready PSS (MiB) | Mounted PSS (MiB) |
| --- | --- | --- | --- |
| Certus | 60.101 / 76.838 | 9.536 / 9.591 | 11.140 / 11.489 |
| Chromium | 163.622 / 283.580 | 152.968 / 172.291 | 166.375 / 181.610 |

## Counter application

| Framework | Engine | Bundles | Mount | First click | Repeated click | Constant | Mounted PSS (MiB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Preact | Certus | 1.887 / 3.382 | 2.739 / 5.724 | 1.435 / 2.903 | 1.061 / 1.614 | 0.100 / 0.122 | 9.643 / 9.694 |
| Preact | Chromium | 5.028 / 12.432 | 5.275 / 12.538 | 3.766 / 11.465 | 0.897 / 3.616 | 0.701 / 2.989 | 165.709 / 187.096 |
| Vue | Certus | 16.571 / 22.309 | 2.216 / 3.712 | 1.022 / 1.171 | 0.616 / 0.702 | 0.089 / 0.110 | 11.460 / 11.501 |
| Vue | Chromium | 16.672 / 36.192 | 7.876 / 20.082 | 4.856 / 10.099 | 0.930 / 1.837 | 0.685 / 1.474 | 163.034 / 175.960 |
| React | Certus | 18.408 / 26.800 | 2.938 / 4.397 | 1.549 / 2.732 | 1.223 / 1.509 | 0.103 / 0.130 | 11.140 / 11.259 |
| React | Chromium | 24.343 / 41.976 | 8.795 / 18.946 | 8.162 / 16.041 | 1.288 / 2.999 | 0.808 / 1.409 | 168.123 / 178.409 |

## Keyed lists

A dash means no successful timing. The last two columns count blocked trials and trials that stopped at a smaller size. Each timing includes only verified operations.

| Framework | Rows | Engine | Mount | Move and insert | Remove | Blocked at this size | Skipped |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Preact | 2 | Certus | 1.000 / 3.404 | 1.101 / 2.081 | 0.636 / 0.857 | 0 | 0 |
| Preact | 2 | Chromium | 0.910 / 3.978 | 0.833 / 5.489 | 1.244 / 5.916 | 0 | 0 |
| Preact | 8 | Certus | 2.746 / 5.138 | 1.992 / 3.946 | 1.621 / 2.984 | 0 | 0 |
| Preact | 8 | Chromium | 0.818 / 3.082 | 0.828 / 5.441 | 0.698 / 3.733 | 0 | 0 |
| Preact | 16 | Certus | — | — | — | mount × 21 | 0 |
| Preact | 16 | Chromium | 0.866 / 4.516 | 1.010 / 3.913 | 0.744 / 2.514 | 0 | 0 |
| Preact | 24 | Certus | — | — | — | 0 | 21 |
| Preact | 24 | Chromium | 1.080 / 4.394 | 0.749 / 7.066 | 0.639 / 5.234 | 0 | 0 |
| Preact | 32 | Certus | — | — | — | 0 | 21 |
| Preact | 32 | Chromium | 2.372 / 8.141 | 2.417 / 9.172 | 2.376 / 9.994 | 0 | 0 |
| Preact | 64 | Certus | — | — | — | 0 | 21 |
| Preact | 64 | Chromium | 1.994 / 5.844 | 2.367 / 7.953 | 2.094 / 7.323 | 0 | 0 |
| Vue | 2 | Certus | 0.463 / 0.603 | 0.362 / 0.391 | 0.234 / 0.268 | 0 | 0 |
| Vue | 2 | Chromium | 1.398 / 6.369 | 1.223 / 8.201 | 1.241 / 3.436 | 0 | 0 |
| Vue | 8 | Certus | 1.120 / 2.725 | 0.400 / 0.562 | 0.282 / 0.363 | 0 | 0 |
| Vue | 8 | Chromium | 0.798 / 4.625 | 0.773 / 3.510 | 0.635 / 1.987 | 0 | 0 |
| Vue | 16 | Certus | 2.028 / 3.037 | 0.634 / 33.580 | 0.397 / 0.536 | 0 | 0 |
| Vue | 16 | Chromium | 0.804 / 4.642 | 0.836 / 4.519 | 0.730 / 2.945 | 0 | 0 |
| Vue | 24 | Certus | 2.940 / 3.531 | 0.598 / 0.788 | 0.441 / 0.598 | 0 | 0 |
| Vue | 24 | Chromium | 0.962 / 10.213 | 1.055 / 9.814 | 1.380 / 7.466 | 0 | 0 |
| Vue | 32 | Certus | 3.850 / 5.175 | 0.693 / 0.830 | 0.534 / 0.627 | 0 | 0 |
| Vue | 32 | Chromium | 2.268 / 12.819 | 1.493 / 7.905 | 1.530 / 4.952 | 0 | 0 |
| Vue | 64 | Certus | — | — | — | mount × 21 | 0 |
| Vue | 64 | Chromium | 1.029 / 7.081 | 2.068 / 8.874 | 4.068 / 10.051 | 0 | 0 |
| React | 2 | Certus | 1.053 / 1.269 | 0.816 / 1.601 | 0.653 / 0.988 | 0 | 0 |
| React | 2 | Chromium | 1.134 / 4.150 | 1.084 / 3.038 | 1.423 / 5.007 | 0 | 0 |
| React | 8 | Certus | 1.970 / 2.831 | 1.061 / 1.325 | 0.663 / 0.842 | 0 | 0 |
| React | 8 | Chromium | 1.011 / 3.923 | 0.921 / 3.153 | 1.218 / 3.376 | 0 | 0 |
| React | 16 | Certus | 3.249 / 19.317 | 1.465 / 1.959 | 0.793 / 0.903 | 0 | 0 |
| React | 16 | Chromium | 1.619 / 3.816 | 1.513 / 4.484 | 1.187 / 5.353 | 0 | 0 |
| React | 24 | Certus | 4.302 / 5.295 | 1.920 / 3.520 | 0.883 / 1.241 | 0 | 0 |
| React | 24 | Chromium | 1.397 / 3.419 | 1.088 / 3.849 | 1.027 / 4.287 | 0 | 0 |
| React | 32 | Certus | — | — | — | mount × 21 | 0 |
| React | 32 | Chromium | 1.062 / 2.687 | 1.596 / 4.413 | 1.391 / 3.644 | 0 | 0 |
| React | 64 | Certus | — | — | — | 0 | 21 |
| React | 64 | Chromium | 1.724 / 5.384 | 3.194 / 8.233 | 4.019 / 6.773 | 0 | 0 |
