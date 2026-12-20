# QuickJS startup and precompiled scripts

See [methods and interpretation](../STARTUP.md). Durations are in milliseconds. Each group has 48 jobs per run.

| Script | Source bytes | Bytecode bytes |
| --- | ---: | ---: |
| DOM | 27955 | 87474 |
| React | 10760 | 44025 |
| React DOM | 131844 | 556142 |

Worker sizes in bytes are 1059856 for production and 1920480 for the benchmark.

## Logical CPU 14

### Full jobs without per-frame probes

Savings are median within-round differences from source. Wins count strictly lower times.

| Embedded scripts | Median CPU | CPU saving | CPU wins | Median elapsed | Elapsed saving | Elapsed wins | p95 elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Source | 51.781 | — | — | 68.955 | — | — | 128.256 |
| DOM only | 49.222 | 1.506 | 32 | 69.357 | 1.741 | 32 | 111.432 |
| React bundles | 42.104 | 8.328 | 44 | 58.033 | 8.454 | 42 | 96.286 |
| All three | 40.993 | 10.462 | 44 | 56.851 | 12.006 | 42 | 90.842 |

### Profile medians, source → all three

From the start of main through context setup, QuickJS used 0.178 → 0.181 ms of CPU and 0.180 → 0.182 ms of elapsed time.

| Script | Compile or load CPU | Execute CPU | Compile or load elapsed | Execute elapsed |
| --- | ---: | ---: | ---: | ---: |
| DOM | 1.358 → 0.120 | 0.134 → 0.125 | 1.626 → 0.122 | 0.135 → 0.126 |
| Isolation marker | 0.019 → 0.051 | 0.075 → 0.082 | 0.019 → 0.051 | 0.331 → 0.327 |
| React | 0.812 → 0.110 | 0.041 → 0.045 | 0.835 → 0.110 | 0.041 → 0.045 |
| React DOM | 8.949 → 0.717 | 0.912 → 0.842 | 11.138 → 0.727 | 1.058 → 0.921 |
| App setup | 0.298 → 0.299 | 1.774 → 1.741 | 0.301 → 0.300 | 2.654 → 2.536 |

The next table includes Python transaction handling and communication. The first turn includes process launch, initialization, DOM setup and the marker.

| Turn | Elapsed | Python CPU | QuickJS CPU | Rattle CPU |
| --- | ---: | ---: | ---: | ---: |
| Cold start | 3.966 → 2.247 | 0.682 → 0.626 | 2.366 → 1.153 | 0.062 → 0.052 |
| React | 1.085 → 0.253 | 0.114 → 0.075 | 0.877 → 0.164 | 0.011 → 0.008 |
| React DOM | 12.929 → 2.236 | 0.386 → 0.197 | 9.923 → 1.653 | 0.042 → 0.022 |
| App setup | 3.209 → 3.153 | 0.422 → 0.370 | 2.099 → 2.050 | 0.067 → 0.057 |
| Hydration | 3.058 → 3.434 | 0.702 → 0.694 | 2.035 → 2.047 | 0.091 → 0.089 |
| Through app setup | 23.067 → 8.969 | 1.655 → 1.297 | 15.700 → 5.115 | 0.191 → 0.142 |

Median worker PSS after setup (KiB) was 3365 → 3837.5.

## Logical CPU 6

### Full jobs without per-frame probes

Savings are median within-round differences from source. Wins count strictly lower times.

| Embedded scripts | Median CPU | CPU saving | CPU wins | Median elapsed | Elapsed saving | Elapsed wins | p95 elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Source | 50.443 | — | — | 77.093 | — | — | 137.433 |
| DOM only | 46.837 | 1.635 | 32 | 72.432 | 4.062 | 32 | 123.471 |
| React bundles | 39.212 | 8.349 | 44 | 58.777 | 11.943 | 46 | 116.541 |
| All three | 38.121 | 10.029 | 46 | 59.969 | 15.465 | 43 | 102.166 |

### Profile medians, source → all three

From the start of main through context setup, QuickJS used 0.164 → 0.171 ms of CPU and 0.172 → 0.175 ms of elapsed time.

| Script | Compile or load CPU | Execute CPU | Compile or load elapsed | Execute elapsed |
| --- | ---: | ---: | ---: | ---: |
| DOM | 1.280 → 0.110 | 0.121 → 0.117 | 1.553 → 0.110 | 0.122 → 0.118 |
| Isolation marker | 0.019 → 0.049 | 0.086 → 0.081 | 0.019 → 0.049 | 0.350 → 0.292 |
| React | 0.771 → 0.108 | 0.044 → 0.042 | 0.791 → 0.108 | 0.044 → 0.042 |
| React DOM | 8.438 → 0.661 | 0.872 → 0.775 | 11.669 → 0.667 | 1.033 → 0.857 |
| App setup | 0.270 → 0.279 | 1.636 → 1.532 | 0.271 → 0.283 | 2.654 → 2.669 |

The next table includes Python transaction handling and communication. The first turn includes process launch, initialization, DOM setup and the marker.

| Turn | Elapsed | Python CPU | QuickJS CPU | Rattle CPU |
| --- | ---: | ---: | ---: | ---: |
| Cold start | 4.738 → 2.679 | 0.657 → 0.613 | 2.311 → 1.201 | 0.059 → 0.051 |
| React | 1.009 → 0.254 | 0.101 → 0.077 | 0.829 → 0.158 | 0.010 → 0.008 |
| React DOM | 14.239 → 2.219 | 0.352 → 0.210 | 9.388 → 1.550 | 0.040 → 0.024 |
| App setup | 3.706 → 3.782 | 0.375 → 0.339 | 1.929 → 1.821 | 0.059 → 0.053 |
| Hydration | 4.037 → 4.193 | 0.637 → 0.621 | 1.827 → 1.839 | 0.083 → 0.081 |
| Through app setup | 24.035 → 9.218 | 1.508 → 1.242 | 14.608 → 4.763 | 0.176 → 0.144 |

Median worker PSS after setup (KiB) was 3354 → 3840.5.
