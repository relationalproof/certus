# Framework performance after DOM caching and batching

Each cell shows the median / p95 in milliseconds or MiB. Each framework and engine pair has 21 fresh sessions. Repeated calls use the median of 10 samples within each session before computing percentiles across sessions.

See the [method and interpretation](../FRAMEWORK-PERFORMANCE.md) and [raw samples](perf-replay.json).

## Fresh processes and memory

| Engine | Start (ms) | Ready PSS (MiB) | Mounted PSS (MiB) |
| --- | --- | --- | --- |
| Certus | 60.115 / 81.231 | 9.664 / 9.897 | 10.999 / 11.752 |
| Chromium | 140.582 / 185.499 | 153.445 / 165.499 | 167.537 / 179.942 |

## Counter application

| Framework | Engine | Bundles | Mount | First click | Repeated click | Constant | Mounted PSS (MiB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Preact | Certus | 1.914 / 4.092 | 1.978 / 4.500 | 0.737 / 0.970 | 0.326 / 0.399 | 0.098 / 0.119 | 9.734 / 9.987 |
| Preact | Chromium | 3.381 / 8.323 | 5.149 / 11.353 | 4.388 / 19.841 | 0.631 / 1.292 | 0.480 / 0.993 | 164.572 / 179.942 |
| Vue | Certus | 15.418 / 20.174 | 2.029 / 2.608 | 0.822 / 1.418 | 0.323 / 0.419 | 0.095 / 0.114 | 11.553 / 11.795 |
| Vue | Chromium | 15.915 / 35.492 | 8.183 / 17.596 | 4.576 / 13.521 | 0.877 / 1.816 | 0.591 / 1.609 | 167.648 / 175.391 |
| React | Certus | 17.902 / 28.645 | 2.620 / 3.720 | 1.261 / 2.764 | 0.567 / 0.662 | 0.094 / 0.113 | 10.999 / 11.366 |
| React | Chromium | 18.548 / 48.423 | 7.782 / 15.058 | 4.567 / 12.274 | 1.176 / 2.721 | 0.680 / 1.454 | 168.206 / 180.830 |

## Keyed lists

A dash means no successful timing. The last two columns count blocked trials and trials that stopped at a smaller size. Each timing includes only verified operations.

| Framework | Rows | Engine | Mount | Move and insert | Remove | Blocked at this size | Skipped |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Preact | 2 | Certus | 0.415 / 0.574 | 0.374 / 0.527 | 0.219 / 0.277 | 0 | 0 |
| Preact | 2 | Chromium | 0.714 / 2.426 | 0.716 / 3.485 | 0.762 / 9.892 | 0 | 0 |
| Preact | 8 | Certus | 0.714 / 0.878 | 0.439 / 1.454 | 0.283 / 0.332 | 0 | 0 |
| Preact | 8 | Chromium | 0.606 / 3.933 | 0.612 / 1.199 | 0.570 / 2.495 | 0 | 0 |
| Preact | 16 | Certus | 1.193 / 1.481 | 0.547 / 0.729 | 0.374 / 1.247 | 0 | 0 |
| Preact | 16 | Chromium | 0.700 / 3.678 | 0.797 / 3.588 | 0.720 / 2.974 | 0 | 0 |
| Preact | 24 | Certus | 2.235 / 38.225 | 0.697 / 0.957 | 0.536 / 0.930 | 0 | 0 |
| Preact | 24 | Chromium | 0.928 / 2.133 | 0.711 / 3.293 | 0.801 / 2.587 | 0 | 0 |
| Preact | 32 | Certus | 2.182 / 3.229 | 0.910 / 1.268 | 0.643 / 1.302 | 0 | 0 |
| Preact | 32 | Chromium | 1.734 / 4.188 | 1.604 / 2.381 | 1.947 / 4.304 | 0 | 0 |
| Preact | 64 | Certus | 4.817 / 7.918 | 1.516 / 1.902 | 1.275 / 1.423 | 0 | 0 |
| Preact | 64 | Chromium | 1.453 / 12.443 | 1.963 / 6.703 | 1.174 / 6.249 | 0 | 0 |
| Vue | 2 | Certus | 0.381 / 0.646 | 0.356 / 0.570 | 0.215 / 0.260 | 0 | 0 |
| Vue | 2 | Chromium | 0.841 / 2.272 | 0.921 / 4.351 | 1.072 / 12.698 | 0 | 0 |
| Vue | 8 | Certus | 0.689 / 0.857 | 0.406 / 0.532 | 0.263 / 0.324 | 0 | 0 |
| Vue | 8 | Chromium | 0.837 / 5.055 | 1.191 / 6.331 | 0.671 / 2.658 | 0 | 0 |
| Vue | 16 | Certus | 1.057 / 1.323 | 0.482 / 0.586 | 0.326 / 0.384 | 0 | 0 |
| Vue | 16 | Chromium | 0.805 / 1.692 | 0.655 / 2.953 | 0.684 / 2.737 | 0 | 0 |
| Vue | 24 | Certus | 1.726 / 36.722 | 0.610 / 1.037 | 0.423 / 0.797 | 0 | 0 |
| Vue | 24 | Chromium | 0.978 / 2.745 | 0.872 / 3.465 | 0.818 / 2.926 | 0 | 0 |
| Vue | 32 | Certus | 1.980 / 2.268 | 0.629 / 0.823 | 0.487 / 0.554 | 0 | 0 |
| Vue | 32 | Chromium | 0.617 / 1.997 | 0.681 / 4.475 | 0.929 / 3.503 | 0 | 0 |
| Vue | 64 | Certus | 3.837 / 6.527 | 1.077 / 1.395 | 0.798 / 2.481 | 0 | 0 |
| Vue | 64 | Chromium | 0.735 / 1.669 | 1.352 / 5.661 | 2.563 / 10.281 | 0 | 0 |
| React | 2 | Certus | 0.680 / 1.533 | 0.549 / 1.437 | 0.453 / 0.673 | 0 | 0 |
| React | 2 | Chromium | 0.998 / 4.052 | 0.856 / 3.471 | 1.391 / 4.640 | 0 | 0 |
| React | 8 | Certus | 1.308 / 1.854 | 0.817 / 0.962 | 0.480 / 0.737 | 0 | 0 |
| React | 8 | Chromium | 1.111 / 4.705 | 0.859 / 5.970 | 0.984 / 5.329 | 0 | 0 |
| React | 16 | Certus | 2.146 / 2.618 | 1.260 / 1.917 | 0.602 / 1.004 | 0 | 0 |
| React | 16 | Chromium | 1.421 / 2.877 | 1.493 / 5.436 | 1.011 / 4.707 | 0 | 0 |
| React | 24 | Certus | 3.362 / 131.489 | 1.866 / 3.851 | 0.755 / 1.128 | 0 | 0 |
| React | 24 | Chromium | 1.364 / 4.929 | 1.012 / 3.938 | 1.143 / 4.738 | 0 | 0 |
| React | 32 | Certus | 3.784 / 6.229 | 2.235 / 3.364 | 0.819 / 1.102 | 0 | 0 |
| React | 32 | Chromium | 0.919 / 2.686 | 1.162 / 4.017 | 1.526 / 9.441 | 0 | 0 |
| React | 64 | Certus | 7.226 / 9.601 | 4.083 / 4.954 | 1.204 / 2.270 | 0 | 0 |
| React | 64 | Chromium | 1.462 / 3.038 | 3.794 / 7.215 | 3.032 / 8.781 | 0 | 0 |
