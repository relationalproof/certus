# Hydration on one logical CPU

See [methods and interpretation](../HYDRATION.md). All durations are in milliseconds.

| Requests | Before | After |
| --- | ---: | ---: |
| Hydration | 74 | 20 |
| Application | 167 | 113 |
| Full job | 284 | 230 |

Positive savings favor the subtree read. Each pair ran in alternating order.

| Measurement | Median before | Median after | Median paired saving | Pairs faster | p95 before | p95 after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hydration elapsed | 5.897 | 4.038 | 2.174 | 35/40 | 8.238 | 6.340 |
| Hydration CPU | 5.798 | 3.920 | 2.014 | 38/40 | 6.897 | 4.645 |
| Hydration Python CPU | 2.163 | 0.964 | 1.240 | 40/40 | 2.745 | 1.253 |
| Hydration QuickJS CPU | 3.389 | 2.832 | 0.572 | 36/40 | 3.839 | 3.303 |
| Hydration Rattle CPU | 0.250 | 0.128 | 0.123 | 38/40 | 0.314 | 0.163 |
| Full job CPU | 70.662 | 70.441 | 1.934 | 26/40 | 78.517 | 76.971 |
