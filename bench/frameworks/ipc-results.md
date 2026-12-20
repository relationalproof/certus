# Offline bytecode transport results

See [methods and interpretation](../IPC.md). All times are in milliseconds. Each throughput row covers six uninstrumented batches of 96 jobs. Latency percentiles pool all 576 service times. Separate batches supply traces and memory readings.

| Script | Source bytes | Serialized bytes |
| --- | ---: | ---: |
| DOM bootstrap | 27955 | 87474 |
| React | 10760 | 44025 |
| React DOM | 131844 | 556142 |
| Setup | 3951 | 13751 |

## Initial run

### Cold batches

Starting one-minute load averages ranged from 32.24 to 46.26.

| Workers | Mode | Jobs/s | p50 | p95 | p99 | CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 16 | source | 99.22 | 92.841 | 232.785 | 386.392 | 68.420 | 0.556 | 119.75, 63.27, 96.06, 125.92, 121.71, 102.63 |
| 16 | pipe | 79.17 | 107.796 | 283.370 | 476.784 | 67.057 | 0.995 | 117.61, 72.06, 60.36, 80.16, 98.68, 70.29 |
| 16 | memfd | 89.33 | 95.456 | 223.703 | 410.499 | 63.402 | 0.932 | 107.86, 82.76, 78.63, 85.82, 92.49, 94.10 |
| 32 | source | 72.54 | 186.106 | 581.563 | 804.576 | 84.587 | 0.665 | 86.21, 62.83, 72.40, 71.29, 65.59, 82.54 |
| 32 | pipe | 64.41 | 186.859 | 657.106 | 877.995 | 83.532 | 1.077 | 76.57, 60.53, 60.52, 58.46, 67.66, 65.98 |
| 32 | memfd | 62.74 | 187.301 | 579.838 | 803.779 | 83.625 | 1.042 | 69.18, 56.08, 73.16, 62.86, 62.50, 56.27 |

### Throughput change with memfd

| Workers | Baseline | Change | Faster rounds |
| ---: | --- | ---: | ---: |
| 16 | source | -9.97% | 1/6 |
| 16 | pipe | 12.84% | 4/6 |
| 32 | source | -13.51% | 1/6 |
| 32 | pipe | -2.60% | 2/6 |

### Average time per traced job

Each row covers 192 jobs. Lookup excludes the compile and wait columns. Decode CPU overlaps decode wall time.

| Workers | Mode | Source | Lookup | Compile | Wait | Reply | Forward | Map + unmap | Decode wall | Decode CPU | Total wall |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | pipe | 1.073 | 0.090 | 0.391 | 1.533 | 1.414 | 1.981 | 0.000 | 1.521 | 1.054 | 8.004 |
| 16 | memfd | 1.698 | 0.109 | 0.321 | 0.964 | 1.215 | 1.014 | 0.204 | 2.000 | 1.192 | 7.526 |
| 32 | pipe | 3.038 | 0.089 | 0.379 | 0.225 | 1.758 | 2.566 | 0.000 | 1.961 | 1.033 | 10.018 |
| 32 | memfd | 3.731 | 0.128 | 0.403 | 0.510 | 2.172 | 1.819 | 0.157 | 3.290 | 1.244 | 12.211 |

### Jobs with four cache hits

Delivery includes the reply, forwarding, mapping and unmapping. Total includes source transfer, lookup and decoding.

| Workers | Mode | Jobs | Source p50 | Source p95 | Delivery p50 | Delivery p95 | Total p50 | Total p95 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | pipe | 173 | 0.687 | 3.605 | 2.836 | 7.078 | 5.638 | 11.268 |
| 16 | memfd | 177 | 0.992 | 6.221 | 1.773 | 6.328 | 5.458 | 13.229 |
| 32 | pipe | 188 | 0.933 | 13.161 | 3.883 | 8.825 | 7.445 | 22.474 |
| 32 | memfd | 186 | 1.760 | 14.482 | 3.325 | 10.370 | 9.216 | 29.305 |

### Live memory in MiB

Each row is one checkpoint after the last script finished.

| Workers | Mode | Processes | Dispatcher PSS | Python PSS | Child PSS | Total PSS | Sealed pages | PSS + sealed pages |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 49 | 18.24 | 244.66 | 53.22 | 316.12 | 0.00 | 316.12 |
| 16 | pipe | 49 | 21.16 | 243.77 | 48.67 | 313.59 | 0.00 | 313.59 |
| 16 | memfd | 49 | 19.70 | 243.34 | 48.64 | 311.68 | 0.68 | 312.36 |
| 32 | source | 97 | 21.36 | 485.79 | 105.09 | 612.24 | 0.00 | 612.24 |
| 32 | pipe | 97 | 30.29 | 483.43 | 96.05 | 609.77 | 0.00 | 609.77 |
| 32 | memfd | 97 | 27.70 | 482.66 | 95.88 | 606.24 | 0.68 | 606.92 |

## Repeat

### Cold batches

Starting one-minute load averages ranged from 43.85 to 49.25.

| Workers | Mode | Jobs/s | p50 | p95 | p99 | CPU/job | Dispatcher CPU/job | Jobs/s by round |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 16 | source | 104.45 | 87.030 | 209.637 | 303.749 | 70.904 | 0.591 | 130.20, 124.61, 101.87, 110.53, 85.70, 89.23 |
| 16 | pipe | 85.77 | 90.110 | 247.431 | 302.703 | 68.270 | 1.067 | 104.83, 84.22, 106.94, 91.37, 70.72, 70.88 |
| 16 | memfd | 92.78 | 81.208 | 209.092 | 311.457 | 64.572 | 0.936 | 91.53, 92.55, 91.42, 120.03, 81.62, 87.60 |
| 32 | source | 72.62 | 191.885 | 506.341 | 863.013 | 88.347 | 0.666 | 72.54, 88.32, 54.94, 64.31, 79.63, 89.25 |
| 32 | pipe | 72.06 | 163.115 | 513.399 | 769.614 | 82.541 | 1.108 | 81.74, 74.77, 70.67, 61.77, 74.58, 71.92 |
| 32 | memfd | 66.43 | 175.533 | 527.405 | 650.014 | 82.716 | 1.073 | 80.90, 77.04, 64.50, 59.15, 57.49, 65.89 |

### Throughput change with memfd

| Workers | Baseline | Change | Faster rounds |
| ---: | --- | ---: | ---: |
| 16 | source | -11.17% | 1/6 |
| 16 | pipe | 8.18% | 4/6 |
| 32 | source | -8.53% | 2/6 |
| 32 | pipe | -7.82% | 1/6 |

### Average time per traced job

Each row covers 192 jobs. Lookup excludes the compile and wait columns. Decode CPU overlaps decode wall time.

| Workers | Mode | Source | Lookup | Compile | Wait | Reply | Forward | Map + unmap | Decode wall | Decode CPU | Total wall |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | pipe | 0.991 | 0.095 | 0.365 | 1.716 | 1.477 | 2.025 | 0.000 | 1.678 | 1.083 | 8.347 |
| 16 | memfd | 1.247 | 0.097 | 0.359 | 0.355 | 0.770 | 1.168 | 0.138 | 1.732 | 1.178 | 5.867 |
| 32 | pipe | 2.569 | 0.099 | 0.423 | 0.953 | 2.149 | 3.012 | 0.000 | 2.177 | 1.053 | 11.381 |
| 32 | memfd | 2.979 | 0.103 | 0.553 | 0.263 | 1.986 | 1.843 | 0.156 | 2.731 | 1.182 | 10.614 |

### Jobs with four cache hits

Delivery includes the reply, forwarding, mapping and unmapping. Total includes source transfer, lookup and decoding.

| Workers | Mode | Jobs | Source p50 | Source p95 | Delivery p50 | Delivery p95 | Total p50 | Total p95 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | pipe | 172 | 0.560 | 3.302 | 2.981 | 8.244 | 5.453 | 12.859 |
| 16 | memfd | 186 | 0.499 | 4.029 | 1.689 | 4.154 | 4.338 | 9.886 |
| 32 | pipe | 183 | 1.543 | 8.182 | 4.253 | 11.686 | 8.721 | 19.985 |
| 32 | memfd | 187 | 1.116 | 13.195 | 2.869 | 12.338 | 7.619 | 27.884 |

### Live memory in MiB

Each row is one checkpoint after the last script finished.

| Workers | Mode | Processes | Dispatcher PSS | Python PSS | Child PSS | Total PSS | Sealed pages | PSS + sealed pages |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | source | 49 | 18.27 | 245.38 | 53.25 | 316.91 | 0.00 | 316.91 |
| 16 | pipe | 49 | 21.08 | 244.33 | 48.68 | 314.09 | 0.00 | 314.09 |
| 16 | memfd | 49 | 19.36 | 243.77 | 48.59 | 311.72 | 0.68 | 312.40 |
| 32 | source | 97 | 21.37 | 486.08 | 105.06 | 612.51 | 0.00 | 612.51 |
| 32 | pipe | 97 | 30.41 | 483.78 | 96.01 | 610.20 | 0.00 | 610.20 |
| 32 | memfd | 97 | 27.69 | 482.66 | 95.83 | 606.18 | 0.68 | 606.85 |
