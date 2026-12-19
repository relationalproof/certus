# Append and list scaling samples

See the [method and findings](../APPEND.md). Each timing shows median / nearest-rank p95 in milliseconds.

## Direct arena construction

| Rows | Before | After | Ratio of medians |
| ---: | ---: | ---: | ---: |
| 64 | 0.256 / 0.456 | 0.028 / 0.032 | 9.17× |
| 128 | 0.511 / 0.746 | 0.034 / 0.038 | 14.88× |
| 256 | 1.709 / 2.949 | 0.054 / 0.062 | 31.51× |
| 512 | 9.178 / 10.763 | 0.091 / 0.164 | 100.88× |
| 1024 | 33.061 / 46.600 | 0.156 / 0.171 | 212.20× |

## Paired Certus mounts

Each pair uses the same round, framework, and list size. Both mounts must complete to count.

| Framework | Rows | Faster after | Tied | Slower after |
| --- | ---: | ---: | ---: | ---: |
| Preact | 64 | 10 | 0 | 11 |
| Preact | 128 | 13 | 0 | 8 |
| Vue | 64 | 16 | 0 | 5 |
| Vue | 128 | 15 | 0 | 6 |
| React | 64 | 18 | 0 | 3 |

## Single framework lists

Every size starts on a fresh page. A dash means no verified timing. A blocked mount prevents the two updates on that page.

| Framework | Rows | Engine | Mount | Move and insert | Remove | Blocked |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| Preact | 64 | Certus before | 4.138 / 52.357 | 1.286 / 1.533 | 1.174 / 1.780 | 0 |
| Preact | 64 | Certus after | 4.023 / 8.005 | 1.278 / 2.035 | 1.193 / 2.576 | 0 |
| Preact | 64 | Chromium | 2.377 / 3.272 | 1.494 / 2.656 | 0.881 / 4.131 | 0 |
| Preact | 128 | Certus before | 8.097 / 69.280 | 2.375 / 2.624 | 2.084 / 2.346 | 0 |
| Preact | 128 | Certus after | 7.488 / 13.010 | 2.543 / 3.770 | 1.978 / 2.479 | 0 |
| Preact | 128 | Chromium | 2.867 / 6.953 | 1.729 / 2.487 | 1.721 / 7.853 | 0 |
| Preact | 256 | Certus before | — | — | — | mount × 21 |
| Preact | 256 | Certus after | — | — | — | mount × 21 |
| Preact | 256 | Chromium | 3.757 / 9.855 | 3.622 / 10.595 | 2.384 / 9.573 | 0 |
| Preact | 512 | Certus before | — | — | — | mount × 21 |
| Preact | 512 | Certus after | — | — | — | mount × 21 |
| Preact | 512 | Chromium | 5.671 / 22.362 | 3.146 / 13.119 | 1.969 / 5.520 | 0 |
| Preact | 1024 | Certus before | — | — | — | mount × 21 |
| Preact | 1024 | Certus after | — | — | — | mount × 21 |
| Preact | 1024 | Chromium | 7.710 / 29.578 | 6.474 / 27.649 | 3.285 / 7.517 | 0 |
| Vue | 64 | Certus before | 3.899 / 90.591 | 0.972 / 1.250 | 0.625 / 0.775 | 0 |
| Vue | 64 | Certus after | 3.342 / 4.957 | 0.936 / 1.203 | 0.650 / 1.458 | 0 |
| Vue | 64 | Chromium | 2.406 / 5.604 | 1.927 / 6.433 | 1.006 / 3.798 | 0 |
| Vue | 128 | Certus before | 6.991 / 21.556 | 1.470 / 3.436 | 1.103 / 1.289 | 0 |
| Vue | 128 | Certus after | 5.643 / 7.313 | 1.360 / 2.027 | 1.059 / 1.260 | 0 |
| Vue | 128 | Chromium | 2.612 / 7.497 | 2.353 / 5.536 | 1.642 / 7.344 | 0 |
| Vue | 256 | Certus before | — | — | — | mount × 21 |
| Vue | 256 | Certus after | — | — | — | mount × 21 |
| Vue | 256 | Chromium | 4.067 / 13.726 | 4.675 / 10.981 | 2.471 / 8.783 | 0 |
| Vue | 512 | Certus before | — | — | — | mount × 21 |
| Vue | 512 | Certus after | — | — | — | mount × 21 |
| Vue | 512 | Chromium | 6.443 / 13.411 | 3.654 / 17.096 | 1.616 / 2.810 | 0 |
| Vue | 1024 | Certus before | — | — | — | mount × 21 |
| Vue | 1024 | Certus after | — | — | — | mount × 21 |
| Vue | 1024 | Chromium | 6.845 / 15.386 | 5.776 / 20.333 | 2.910 / 6.225 | 0 |
| React | 64 | Certus before | 7.226 / 81.518 | 3.658 / 4.482 | 0.906 / 1.168 | 0 |
| React | 64 | Certus after | 6.173 / 8.687 | 3.465 / 4.686 | 0.951 / 1.391 | 0 |
| React | 64 | Chromium | 5.200 / 7.843 | 2.543 / 4.372 | 1.622 / 5.387 | 0 |
| React | 128 | Certus before | — | — | — | mount × 21 |
| React | 128 | Certus after | — | — | — | mount × 21 |
| React | 128 | Chromium | 5.575 / 15.361 | 3.270 / 6.171 | 2.240 / 9.487 | 0 |
| React | 256 | Certus before | — | — | — | mount × 21 |
| React | 256 | Certus after | — | — | — | mount × 21 |
| React | 256 | Chromium | 6.504 / 14.163 | 5.087 / 14.124 | 2.994 / 6.308 | 0 |
| React | 512 | Certus before | — | — | — | mount × 21 |
| React | 512 | Certus after | — | — | — | mount × 21 |
| React | 512 | Chromium | 8.497 / 19.592 | 8.095 / 14.374 | 2.507 / 6.937 | 0 |
| React | 1024 | Certus before | — | — | — | mount × 21 |
| React | 1024 | Certus after | — | — | — | mount × 21 |
| React | 1024 | Chromium | 11.571 / 22.711 | 11.740 / 19.592 | 3.980 / 6.992 | 0 |

## Untimed Certus mount requests

Counts include the first rejected request. A blocked attempt gives a lower bound on the work needed to mount.

| Framework | Rows | Attempts | Construction batches | Individual appends | Text assignments | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Preact | 64 | 34 | 32 | 2 | 0 | Completed |
| Preact | 128 | 66 | 64 | 2 | 0 | Completed |
| Preact | 256 | 129 | 128 | 1 | 0 | Blocked |
| Preact | 512 | 129 | 128 | 1 | 0 | Blocked |
| Preact | 1024 | 129 | 128 | 1 | 0 | Blocked |
| Vue | 64 | 34 | 32 | 2 | 0 | Completed |
| Vue | 128 | 66 | 64 | 2 | 0 | Completed |
| Vue | 256 | 129 | 128 | 1 | 0 | Blocked |
| Vue | 512 | 129 | 128 | 1 | 0 | Blocked |
| Vue | 1024 | 129 | 128 | 1 | 0 | Blocked |
| React | 64 | 112 | 22 | 65 | 22 | Completed |
| React | 128 | 129 | 43 | 44 | 42 | Blocked |
| React | 256 | 129 | 65 | 0 | 64 | Blocked |
| React | 512 | 129 | 65 | 0 | 64 | Blocked |
| React | 1024 | 129 | 65 | 0 | 64 | Blocked |
