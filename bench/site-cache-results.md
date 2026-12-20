# Offline site replay results

See [method and limits](SITE-CACHE.md).

## HTML outcomes

| Outcome | All downloads | Within the input limit |
| --- | ---: | ---: |
| ok | 23 | 21 |
| Of which, zero scripts | 11 | 10 |
| bridge-limit | 10 | 7 |
| exception | 2 | 2 |
| reference | 18 | 18 |
| type | 30 | 25 |

Each CLI mode returned 42 successes, 104 page errors and 20 oversized line errors over two visits.

## Whole trials

Each row summarizes four rounds. Throughput counts attempts, including failures. Change is the median of within-round throughput changes from source. Wins count faster rounds. The p95 uses nearest rank per round. Other columns show medians of round statistics.

| Workload | Mode | Jobs/s | Change | Wins | CPU ms/job | p95 ms | Visit 1 ms | Visit 2 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| HTML execution | source | 18.84 | — | — | 51.60 | 86.28 | 4782.2 | 4199.7 |
| HTML execution | memfd | 22.18 | +1.4% | 2/4 | 44.85 | 75.10 | 3951.7 | 3603.6 |
| HTML execution | local | 22.64 | +1.7% | 3/4 | 43.34 | 67.01 | 3623.5 | 3710.5 |
| HTML execution | hybrid | 20.29 | -8.9% | 1/4 | 48.67 | 76.31 | 4192.2 | 4005.3 |
| Mixed scripts | source | 100.17 | — | — | 9.17 | 24.07 | 513.2 | 444.6 |
| Mixed scripts | memfd | 65.77 | -32.3% | 0/4 | 14.48 | 35.46 | 752.3 | 688.8 |
| Mixed scripts | local | 73.50 | -24.2% | 0/4 | 13.07 | 31.90 | 675.2 | 615.5 |
| Mixed scripts | hybrid | 64.57 | -32.1% | 0/4 | 14.74 | 34.88 | 763.3 | 705.7 |
| Mixed, paired | source | 116.38 | — | — | 7.76 | 21.29 | 425.5 | 382.2 |
| Mixed, paired | memfd | 98.84 | -16.5% | 1/4 | 9.53 | 30.84 | 679.2 | 276.0 |
| Mixed, paired | local | 100.52 | -16.5% | 0/4 | 9.22 | 31.03 | 646.9 | 294.0 |
| Mixed, paired | hybrid | 97.22 | -17.2% | 0/4 | 9.64 | 32.08 | 695.7 | 273.7 |
| Inline scripts | source | 149.08 | — | — | 5.85 | 13.32 | 434.4 | 372.5 |
| Inline scripts | memfd | 96.19 | -35.4% | 0/4 | 9.72 | 19.48 | 711.7 | 566.9 |
| Inline scripts | local | 92.41 | -37.2% | 0/4 | 10.08 | 21.21 | 726.3 | 596.1 |
| Inline scripts | hybrid | 95.76 | -38.4% | 0/4 | 9.76 | 18.68 | 682.1 | 600.2 |

## Reuse by size on the second visit

Counts below are per round. The script columns show hits over eligible lookups. Worker and shared hits are disjoint. Evictions cover both visits, including bootstrap entries.

| Workload | Mode | Bootstrap | 1–<16 KiB | 16–<64 KiB | 64–256 KiB | Worker hits | Shared hits | Worker evictions | Shared evictions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| HTML execution | memfd | 73/73 | 41/41 | 4/4 | 8/8 | 0 | 53 | 0 | 0 |
| HTML execution | local | 0/73 | 0/41 | 0/4 | 0/8 | 0 | 0 | 0 | 0 |
| HTML execution | hybrid | 73/73 | 41/41 | 4/4 | 8/8 | 0 | 53 | 0 | 0 |
| Mixed scripts | memfd | 0/47 | 0/80 | 0/9 | 0/17 | 0 | 0 | 0 | 186 |
| Mixed scripts | local | 0/47 | 0/80 | 0/9 | 0/17 | 0 | 0 | 295 | 0 |
| Mixed scripts | hybrid | 0/47 | 0/80 | 0/9 | 0/17 | 0 | 0 | 295 | 186 |
| Mixed, paired | memfd | 47/47 | 79/80 | 9/9 | 14/17 | 0 | 102 | 0 | 41 |
| Mixed, paired | local | 46/47 | 77/80 | 9/9 | 13/17 | 99 | 0 | 151 | 0 |
| Mixed, paired | hybrid | 47/47 | 79/80 | 9/9 | 14/17 | 99 | 3 | 151 | 41 |
| Inline scripts | memfd | 0/61 | 5/112 | 0/9 | 0/12 | 0 | 5 | 0 | 213 |
| Inline scripts | local | 0/61 | 5/112 | 0/9 | 0/12 | 5 | 0 | 379 | 0 |
| Inline scripts | hybrid | 0/61 | 5/112 | 0/9 | 0/12 | 5 | 0 | 379 | 213 |

## Script hits under alternative cache budgets

The size-only model checks both observed LRUs before changing the shared budget or omitting the bootstrap. Each cell counts second-visit script hits. The last two columns are projections without timing measurements.

| Workload | 1 MiB | 12 MiB | 16 MiB | 12 MiB without bootstrap |
| --- | ---: | ---: | ---: | ---: |
| Mixed scripts | 0 | 0 | 102 | 102 |
| Mixed, paired | 99 | 102 | 102 | 102 |
| Inline scripts | 5 | 5 | 123 | 123 |
