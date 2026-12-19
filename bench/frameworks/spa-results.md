# React inbox results

[Method](../SPA.md) · [All sessions and bridge counts](spa.json)

Cells show median / nearest-rank p95 over 21 rounds. Time is elapsed milliseconds. Totals sum phases within each session and exclude the no-op, observations, memory sampling, and teardown. The last column counts rounds in which each engine had the lowest value, followed by ties.

## 240 tickets

| Phase | QuickJS | Node V8 | Chromium | Lowest Q / V / C / ties |
| --- | ---: | ---: | ---: | ---: |
| Start through hydration | 136.328 / 274.472 | 164.406 / 248.203 | 263.618 / 454.109 | 18 / 3 / 0 / 0 |
| Eleven interactions | 20.342 / 54.283 | 33.608 / 62.887 | 43.923 / 115.251 | 18 / 1 / 2 / 0 |
| Full session | 156.443 / 328.755 | 196.323 / 306.299 | 308.166 / 556.902 | 19 / 2 / 0 / 0 |
| Cold start | 113.308 / 220.882 | 135.603 / 202.156 | 222.031 / 339.986 | 19 / 2 / 0 / 0 |
| Evaluate 1 | 0.229 / 0.379 | 0.343 / 0.505 | 0.835 / 3.094 | 20 / 1 / 0 / 0 |
| Load React | 1.381 / 3.513 | 1.073 / 2.134 | 2.988 / 11.146 | 3 / 18 / 0 / 0 |
| Load React DOM | 14.830 / 32.122 | 8.754 / 14.629 | 18.923 / 73.135 | 0 / 21 / 0 / 0 |
| Prepare inbox | 1.833 / 4.759 | 2.941 / 5.147 | 4.906 / 19.443 | 19 / 2 / 0 / 0 |
| Hydrate | 4.617 / 8.954 | 14.826 / 23.173 | 14.553 / 42.952 | 21 / 0 / 0 / 0 |
| Search | 2.602 / 5.908 | 8.063 / 15.861 | 8.916 / 32.595 | 21 / 0 / 0 / 0 |
| Filter open | 1.672 / 4.395 | 3.050 / 6.428 | 4.954 / 16.242 | 20 / 1 / 0 / 0 |
| Next page | 2.655 / 6.207 | 3.717 / 7.066 | 4.999 / 13.172 | 16 / 1 / 4 / 0 |
| Star first ticket | 1.218 / 3.670 | 1.915 / 3.792 | 4.525 / 8.775 | 17 / 3 / 1 / 0 |
| Reject empty note | 0.975 / 2.356 | 1.416 / 3.074 | 2.800 / 11.651 | 19 / 2 / 0 / 0 |
| Type note | 0.918 / 3.036 | 1.306 / 2.576 | 2.417 / 5.682 | 16 / 4 / 1 / 0 |
| Submit note | 0.972 / 3.124 | 2.228 / 4.992 | 1.921 / 8.778 | 17 / 1 / 3 / 0 |
| Previous page | 2.503 / 6.143 | 3.832 / 7.731 | 2.779 / 5.429 | 9 / 1 / 11 / 0 |
| Return to edited page | 2.658 / 7.053 | 2.792 / 6.181 | 2.406 / 8.520 | 4 / 6 / 11 / 0 |
| Search with no matches | 1.238 / 4.820 | 1.855 / 4.380 | 1.398 / 7.552 | 10 / 4 / 7 / 0 |
| Clear search | 2.121 / 5.775 | 1.995 / 4.594 | 1.698 / 5.569 | 4 / 6 / 11 / 0 |
| Final process tree PSS (MiB) | 19.635 / 19.950 | 49.455 / 49.887 | 187.146 / 189.789 | 21 / 0 / 0 / 0 |

## 4,800 tickets

| Phase | QuickJS | Node V8 | Chromium | Lowest Q / V / C / ties |
| --- | ---: | ---: | ---: | ---: |
| Start through hydration | 138.985 / 224.744 | 172.562 / 334.374 | 274.791 / 490.913 | 20 / 1 / 0 / 0 |
| Eleven interactions | 33.332 / 56.895 | 42.363 / 89.019 | 53.135 / 105.465 | 19 / 2 / 0 / 0 |
| Full session | 174.209 / 297.444 | 221.506 / 427.478 | 329.318 / 594.163 | 20 / 1 / 0 / 0 |
| Cold start | 107.845 / 181.188 | 139.999 / 267.424 | 232.981 / 350.509 | 19 / 2 / 0 / 0 |
| Evaluate 1 | 0.215 / 0.308 | 0.380 / 1.563 | 0.787 / 3.396 | 19 / 2 / 0 / 0 |
| Load React | 1.303 / 3.094 | 1.028 / 2.760 | 1.950 / 7.007 | 3 / 18 / 0 / 0 |
| Load React DOM | 14.940 / 25.887 | 9.463 / 16.908 | 20.163 / 37.782 | 1 / 20 / 0 / 0 |
| Prepare inbox | 4.074 / 7.828 | 6.538 / 16.380 | 5.753 / 16.988 | 17 / 1 / 3 / 0 |
| Hydrate | 5.732 / 11.480 | 16.440 / 33.483 | 16.572 / 53.975 | 21 / 0 / 0 / 0 |
| Search | 3.537 / 7.303 | 9.838 / 20.620 | 9.786 / 20.211 | 21 / 0 / 0 / 0 |
| Filter open | 2.659 / 4.900 | 3.938 / 9.441 | 6.225 / 23.443 | 19 / 2 / 0 / 0 |
| Next page | 3.610 / 6.575 | 3.940 / 7.480 | 4.789 / 22.297 | 11 / 4 / 6 / 0 |
| Star first ticket | 2.035 / 2.816 | 2.906 / 6.243 | 4.572 / 9.831 | 15 / 3 / 3 / 0 |
| Reject empty note | 1.834 / 2.899 | 2.719 / 7.863 | 4.378 / 11.686 | 14 / 6 / 1 / 0 |
| Type note | 1.975 / 4.863 | 2.424 / 6.358 | 2.755 / 19.947 | 10 / 9 / 2 / 0 |
| Submit note | 2.093 / 3.540 | 2.840 / 6.102 | 2.807 / 10.624 | 11 / 3 / 7 / 0 |
| Previous page | 4.030 / 6.618 | 4.519 / 8.387 | 2.523 / 8.276 | 6 / 2 / 13 / 0 |
| Return to edited page | 3.831 / 7.230 | 3.256 / 7.180 | 2.174 / 7.688 | 3 / 5 / 13 / 0 |
| Search with no matches | 2.079 / 5.063 | 2.250 / 4.265 | 1.999 / 6.557 | 6 / 7 / 8 / 0 |
| Clear search | 2.604 / 7.559 | 3.225 / 7.138 | 1.647 / 6.064 | 4 / 4 / 13 / 0 |
| Final process tree PSS (MiB) | 20.671 / 20.895 | 54.785 / 55.345 | 193.783 / 202.070 | 21 / 0 / 0 / 0 |

## Certus bridge activity

Both dataset sizes and both Certus workers produced the same counts in separate sessions.

| Phase | Requests | Connected writes |
| --- | ---: | ---: |
| Load React | 0 | 0 |
| Load React DOM | 1 | 0 |
| Prepare inbox | 18 | 0 |
| Hydrate | 75 | 0 |
| Search | 26 | 13 |
| Filter open | 11 | 6 |
| Next page | 28 | 17 |
| Star first ticket | 5 | 1 |
| Reject empty note | 5 | 1 |
| Type note | 4 | 0 |
| Submit note | 6 | 2 |
| Previous page | 28 | 17 |
| Return to edited page | 28 | 17 |
| Search with no matches | 13 | 9 |
| Clear search | 20 | 9 |
