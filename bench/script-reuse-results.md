# Script reuse results

See [protocol and interpretation](SCRIPT-REUSE.md). Positive savings mean lower modeled preparation CPU than compiling each input from source.

Measured 506 of 506 distinct source bodies across both modes. An input in both modes counts once in the timing set.

| Pass | UTC start | UTC end | Documents | Origins |
| --- | --- | --- | ---: | ---: |
| 1 | 2026-12-20T00:24:34.670265+00:00 | 2026-12-20T00:25:05.565417+00:00 | 83 | 83 |
| 2 | 2026-12-20T00:25:05.565443+00:00 | 2026-12-20T00:25:26.734533+00:00 | 81 | 81 |

Both passes obtained 81 of the same documents. Of these, 53 had identical HTML bytes.

## Classic scripts with same-origin downloads

| Pass | Pages with inputs | Complete with inputs | Blank | Inline | External | Unique bodies | Uncached CPU (ms) | Unique entries (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 49 | 12 | 0 | 123 | 77 | 195 | 161.740 | 11.03 |
| 2 | 47 | 12 | 0 | 107 | 77 | 179 | 158.061 | 10.75 |

First pass duplicates included 1 same-origin and 4 cross-origin occurrences. The latter accounted for 0.811 ms of compilation. On return, 181 of 184 inputs (98.4%) matched a first-pass body at the same origin (105 inline, 76 external). Storing both passes' unique entries takes 11.65 MiB.

| Collection outcome | First pass | Return |
| --- | ---: | ---: |
| collection-bridge-limit | 16 | 15 |
| collection-integrity-or-src | 4 | 4 |
| complete | 19 | 19 |
| document-http | 17 | 19 |
| resource-budget | 3 | 3 |
| resource-mime | 1 | 1 |
| resource-origin | 29 | 28 |
| resource-other | 2 | 2 |
| resource-size | 6 | 6 |
| source-limit | 3 | 3 |

### Original order

Retained hits count the first use of each surviving first-pass entry. Return hits include subsequent uses. Savings include measured lookup preparation, writes, and loads.

| Budget | First hits | Return hits | Return rate | Retained hits | Evictions | First saving (ms) | Return saving (ms) | Net saving (ms) | Net saving |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 KiB | 1 | 1 | 0.5% | 0 | 316 | -2.335 | -2.175 | -4.510 | -1.4% |
| 256 KiB | 1 | 1 | 0.5% | 0 | 316 | -10.833 | -10.591 | -21.424 | -6.7% |
| 1 MiB | 1 | 1 | 0.5% | 0 | 337 | -10.833 | -10.591 | -21.424 | -6.7% |
| 4 MiB | 1 | 1 | 0.5% | 0 | 312 | -10.833 | -10.591 | -21.424 | -6.7% |
| 8 MiB | 1 | 1 | 0.5% | 0 | 252 | -10.833 | -10.591 | -21.424 | -6.7% |
| 10 MiB | 1 | 1 | 0.5% | 0 | 219 | -10.833 | -10.591 | -21.424 | -6.7% |
| 11 MiB | 1 | 92 | 50.0% | 91 | 92 | -10.833 | 63.343 | 52.510 | 16.4% |
| 12 MiB | 1 | 181 | 98.4% | 180 | 0 | -10.833 | 139.063 | 128.230 | 40.1% |
| 16 MiB | 1 | 181 | 98.4% | 180 | 0 | -10.833 | 139.063 | 128.230 | 40.1% |

### Return order sensitivity

The first pass stays fixed for 100 shuffled second passes. The last column pairs each first visit immediately with its second capture. Savings cover both passes in milliseconds of CPU.

| Budget | Median return hits | p05 saving | Median saving | p95 saving | Positive runs | Immediate saving |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 KiB | 1.0 | -4.510 | -4.510 | -4.394 | 0 | 0.378 |
| 256 KiB | 3.0 | -21.424 | -21.391 | -21.215 | 0 | -2.737 |
| 1 MiB | 3.0 | -21.424 | -21.363 | -20.076 | 0 | 109.981 |
| 4 MiB | 21.0 | -21.200 | -16.074 | 3.566 | 9 | 128.230 |
| 8 MiB | 64.0 | -2.846 | 27.262 | 49.672 | 95 | 128.230 |
| 10 MiB | 108.5 | 35.773 | 66.260 | 90.211 | 99 | 128.230 |
| 11 MiB | 141.5 | 62.791 | 95.758 | 118.550 | 100 | 128.230 |
| 12 MiB | 181.0 | 128.230 | 128.230 | 128.230 | 100 | 128.230 |
| 16 MiB | 181.0 | 128.230 | 128.230 | 128.230 | 100 | 128.230 |

Restricting both passes to the 19 pages with complete collection on both visits leaves 55 and 55 measured inputs. With 16 MiB, 53 return inputs hit and both passes together save 51.996 ms (41.0%).

## Inline classic scripts only

| Pass | Pages with inputs | Complete with inputs | Blank | Inline | External | Unique bodies | Uncached CPU (ms) | Unique entries (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 63 | 61 | 5 | 437 | 0 | 421 | 85.727 | 8.59 |
| 2 | 61 | 58 | 5 | 407 | 0 | 391 | 74.492 | 8.11 |

First pass duplicates included 9 same-origin and 7 cross-origin occurrences. The latter accounted for 0.028 ms of compilation. On return, 396 of 407 inputs (97.3%) matched a first-pass body at the same origin (396 inline, 0 external). Storing both passes' unique entries takes 9.43 MiB.

| Collection outcome | First pass | Return |
| --- | ---: | ---: |
| collection-bridge-limit | 9 | 9 |
| complete | 72 | 69 |
| document-http | 17 | 19 |
| source-limit | 2 | 3 |

### Original order

Retained hits count the first use of each surviving first-pass entry. Return hits include subsequent uses. Savings include measured lookup preparation, writes, and loads.

| Budget | First hits | Return hits | Return rate | Retained hits | Evictions | First saving (ms) | Return saving (ms) | Net saving (ms) | Net saving |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 KiB | 9 | 9 | 2.2% | 0 | 773 | -2.306 | -2.017 | -4.323 | -2.7% |
| 256 KiB | 9 | 9 | 2.2% | 0 | 758 | -6.119 | -5.714 | -11.833 | -7.4% |
| 1 MiB | 9 | 9 | 2.2% | 0 | 790 | -6.119 | -5.714 | -11.833 | -7.4% |
| 4 MiB | 9 | 9 | 2.2% | 0 | 637 | -6.119 | -5.714 | -11.833 | -7.4% |
| 8 MiB | 9 | 9 | 2.2% | 0 | 439 | -6.119 | -5.714 | -11.833 | -7.4% |
| 10 MiB | 9 | 396 | 97.3% | 387 | 0 | -6.119 | 56.307 | 50.187 | 31.3% |
| 11 MiB | 9 | 396 | 97.3% | 387 | 0 | -6.119 | 56.307 | 50.187 | 31.3% |
| 12 MiB | 9 | 396 | 97.3% | 387 | 0 | -6.119 | 56.307 | 50.187 | 31.3% |
| 16 MiB | 9 | 396 | 97.3% | 387 | 0 | -6.119 | 56.307 | 50.187 | 31.3% |

### Return order sensitivity

The first pass stays fixed for 100 shuffled second passes. The last column pairs each first visit immediately with its second capture. Savings cover both passes in milliseconds of CPU.

| Budget | Median return hits | p05 saving | Median saving | p95 saving | Positive runs | Immediate saving |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 KiB | 9.0 | -4.323 | -4.323 | -4.323 | 0 | 2.989 |
| 256 KiB | 9.0 | -11.833 | -11.833 | -11.189 | 0 | 7.069 |
| 1 MiB | 9.0 | -11.833 | -11.833 | -11.189 | 0 | 28.184 |
| 4 MiB | 48.5 | -11.735 | -2.379 | 10.481 | 43 | 50.187 |
| 8 MiB | 260.5 | 16.034 | 29.229 | 38.899 | 100 | 50.187 |
| 10 MiB | 396.0 | 50.187 | 50.187 | 50.187 | 100 | 50.187 |
| 11 MiB | 396.0 | 50.187 | 50.187 | 50.187 | 100 | 50.187 |
| 12 MiB | 396.0 | 50.187 | 50.187 | 50.187 | 100 | 50.187 |
| 16 MiB | 396.0 | 50.187 | 50.187 | 50.187 | 100 | 50.187 |

Restricting both passes to the 69 pages with complete collection on both visits leaves 374 and 372 measured inputs. With 16 MiB, 363 return inputs hit and both passes together save 38.476 ms (34.7%).
