# Sustained throughput with worker-local bytecode

[Generated tables](frameworks/cache-throughput-results.md) · [Raw samples](frameworks/cache-throughput.json) · [Cache options](../transport/BATCH.md#choosing-a-cache-mode)

**At 16 workers, 384 jobs was the smallest tested batch where local caching beat source execution on aggregate throughput.** At 32 workers, source execution beat local caching at every tested size. Keep the cache off by default. For a repeated workload like this inbox, try local caching at 16 workers and shared memfd at 32 workers with long batches.

| Workers | Jobs/batch | Source jobs/s | Shared memfd jobs/s | Local jobs/s | Local vs. source | Local wins vs. source |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 96 | 37.47 | 38.90 | 34.86 | −6.96% | 0/3 |
| 16 | 384 | 62.27 | 61.55 | 67.88 | +9.01% | 2/3 |
| 16 | 1,536 | 86.04 | 89.17 | 91.99 | +6.92% | 2/3 |
| 32 | 96 | 31.48 | 27.62 | 30.03 | −4.61% | 1/3 |
| 32 | 384 | 56.37 | 50.54 | 54.20 | −3.86% | 1/3 |
| 32 | 1,536 | 61.47 | 72.96 | 60.39 | −1.77% | 1/3 |

At 16 workers and 384 jobs, the local cache cut CPU per job from 75.63 to 66.94 ms compared with source. The p95 improved from 540 to 513 ms, but p99 rose from 831 to 976 ms. At 1,536 jobs, the warm rates for local and shared caching were within 0.33% of each other. Local caching beat shared caching in only one of the three long batches.

At 32 workers and 1,536 jobs, shared memfd beat source execution in all three batches. Its p95 was 1,036 ms compared with 1,299 ms for source and 1,300 ms for local caching. At the final completion, local throughput was 0.19% above source. The extra time through shutdown reversed that small lead. The final interval includes output flushing, local counter collection and worker teardown.

![Cumulative throughput of local caching relative to source, shown separately for 16 and 32 workers](frameworks/cache-throughput.svg)

The curves show why an exact break-even point would be misleading. The starting one-minute load average ranged from 68.29 to 184.06. Mode order rotated, but a shared host still exposed successive batches to different loads. Only three rounds ran per configuration. These results describe one offline inbox with repeated scripts from one origin.

The [hybrid follow-up](HYBRID-CACHE.md) compares a fourth mode that combines shared compilation with worker-local descriptor reuse.

## What changes as a batch grows

The [96-job study](LOCAL-CACHE.md) found that a worker's later requests often completed faster with local caching. Each worker still paid to compile the same four scripts on its first job. The new experiment repeats the short batch alongside longer ones to measure when that cost pays off.

All batches start cold. The source control runs scripts directly. The shared control uses a 12 MiB cache in the dispatcher. The local mode uses a separate 1 MiB cache in each Python worker. Both caches deliver sealed Linux descriptors to a fresh QuickJS process. Local hits avoid a trip to the dispatcher. Both modes still decode compiled objects in each job's heap.

| Jobs per batch | Average jobs per worker at 16 / 32 | Local hit rate at 16 | Local hit rate at 32 |
| ---: | ---: | ---: | ---: |
| 96 | 6 / 3 | 83.33% | 66.67% |
| 384 | 24 / 12 | 95.83% | 91.67% |
| 1,536 | 96 / 48 | 98.96% | 97.92% |

Every job uses the same origin and four cacheable scripts. A shared cache compiles four times per batch. Local caches compile 64 times at 16 workers and 128 times at 32. The four entries fit within each cache. Larger batches increase reuse without increasing the number of keys. The earlier study includes [live memory measurements](frameworks/local-cache-results.md) for this fixture.

## How to read the timings

- **Whole batch** includes worker startup, input generation, dispatch, output flushing and shutdown. The clock starts just before the Python adapter calls the dispatcher. It excludes the outer interpreter launch and verification in Node.js. Local workers send their counters once at shutdown, inside the batch timer. Aggregate throughput divides completed jobs by total elapsed time across rounds.
- **After warm-up** uses the same run with no pause in dispatch. Start at the later of the 96th completion and the last worker's first completion. End at completion number `batch size − worker count` to exclude the final drain. Divide completions after the start through the end by the length of that window. Pool counts and elapsed time separately. The 96-job batches have no warm window. Late first completions shifted the start as far as job 674 in one 32-worker shared batch. See the [timing boundaries](frameworks/cache-throughput-results.md#timing-boundaries) for every round.
- **Service time** starts when a worker receives an assignment and ends when the dispatcher decodes its reply. It excludes time waiting for an available worker. The warm percentiles use full service times for jobs that finish inside the window, including work in flight at the start. The report pools job samples and uses nearest ranks for p95 and p99. CPU time covers the dispatcher and its reaped descendants.
- **Progress checkpoints** measure elapsed time from dispatcher start to every 96th completion in the 1,536-job batches. These checkpoints show whether an early lead survived as work continued. They share observations. Intermediate checkpoints include concurrent work on later requests and omit shutdown, so use the independent whole batches for sizing decisions.

## Measurement and validation

The [driver](frameworks/cache-throughput.cjs) used logical CPUs 0–15 on a shared Linux host at [revision f096aaf](https://github.com/relationalproof/certus/commit/f096aaf). Three rounds rotated batch sizes and mode order. Each mode ran first, second and third once at each size and worker count. The two worker counts used opposite mode orders. Each combination ran three times.

The [adapter](frameworks/batch_cache.py) used the production dispatcher with a lazily numbered JSON template. Each job hydrated the [4,800-ticket React inbox](SPA.md) and completed eleven interactions. The [verifier](frameworks/batch.cjs) checked every snapshot, job marker, pending promise flag and click budget across 36,288 jobs in 54 batches. All passed. The cached batches had no compile failures, evictions or transport fallbacks. The [report](frameworks/cache-throughput-report.cjs) checks the schedule, cache counters and the worker timelines. The raw `laneJobs` counts partition the parallel `durations` and `finished` arrays by worker. Each completion offset is relative to the same monotonic batch clock, in nanoseconds.

## Reproduce

Use Linux with Python support for `os.memfd_create` and choose an available CPU set. Add `--smoke` to the driver for a two-worker protocol check. After verifying each batch, the driver saves its timings and cache counters. Use `--resume` with the same revision, environment and CPU affinity to continue after an interruption.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/cache-throughput*.test.cjs
taskset -c 0-15 node bench/frameworks/cache-throughput.cjs
node bench/frameworks/cache-throughput-report.cjs .work/cache-throughput.json
node bench/frameworks/cache-throughput-chart.cjs .work/cache-throughput.json > .work/cache-throughput.svg
```
