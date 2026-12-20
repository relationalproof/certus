# Worker-local bytecode at 16 and 32 workers

[Generated tables](frameworks/local-cache-results.md) · [Initial samples](frameworks/local-cache.json) · [Repeat samples](frameworks/local-cache-repeat.json) · [CLI options](../transport/BATCH.md#choosing-a-cache-mode)

**Leave the cache off for 96-job batches at these widths.** Local caching reduced median service time on subsequent jobs in both runs. First requests were slower, and source execution finished more jobs per second in all four comparisons.

| Workers | Run | Source jobs/s | Shared memfd jobs/s | Local jobs/s | Local vs. shared | Local vs. source |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 16 | Initial | 42.47 | 37.27 | 37.51 | +0.66% | −11.68% |
| 16 | Repeat | 53.04 | 50.84 | 50.01 | −1.63% | −5.72% |
| 32 | Initial | 31.36 | 26.72 | 25.57 | −4.32% | −18.46% |
| 32 | Repeat | 38.41 | 34.59 | 31.82 | −8.02% | −17.16% |

- **16 workers.** Median service time after each worker's first job fell from 215 to 197 ms initially and from 163 to 128 ms on repeat compared with source. Across all jobs, local p95 rose from 643 to 845 ms and from 474 to 559 ms.
- **32 workers.** Each worker handled only three jobs on average. The median first request took 1,258 and 901 ms with local caching, compared with 852 and 546 ms using source. The local p95 across all jobs exceeded 1.5 seconds in both runs.
- **Memory.** Live memory with local caching exceeded the shared cache by 8.1–8.6 MiB at 16 workers and about 19 MiB at 32. The table below separates sealed storage from the full process measurements in the [results](frameworks/local-cache-results.md).
- **Variability.** The host's one-minute load average ranged from 101.93 to 141.80. Compare modes within these runs. The previous transport study used different host loads and a different memory sampling wrapper. These measurements cover one offline workload with repeated scripts at one origin. They cannot predict results on live sites.

## Cache ownership

The [previous experiment](IPC.md) compared two transports for a shared cache. Here both cache modes send sealed Linux descriptors to a fresh QuickJS process. The [local implementation](../transport/bytecode.py) moves the lookup and compiler to each Python worker. A local hit avoids sending 174,510 source bytes per inbox job back to the dispatcher. The dispatcher still supplies the full JSON job. QuickJS still maps and decodes the serialized objects, then releases each mapping before execution.

The shared cache holds up to 12 MiB across the batch. Each local cache has a 1 MiB payload limit. Both limits fit all four entries for this workload, which take 875,994 bytes including their keys. Each key uses the normalized origin, frame type and exact source bytes. Successful jobs can reuse code on the same worker. A failed job discards that worker's cache. The [worker](../transport/batch_worker.py) opens a new descriptor queue for each labeled job and shares no live document or JavaScript heap across jobs.

| Per 96-job batch | Shared memfd | Local, 16 workers | Local, 32 workers |
| --- | ---: | ---: | ---: |
| Compiles | 4 | 64 | 128 |
| Subsequent uses including waits | 380 | 320 | 256 |
| Sealed storage (MiB) | 0.68 | 10.81 | 21.63 |

The shared cache can serve concurrent requests for the same key from one compiler. A local worker must populate its own cache before reuse. The four scripts are the DOM bootstrap, React, React DOM and the inbox setup. Each individual cache holds 701,392 bytes of compiled code, or 708,608 bytes after rounding each object to the system page size.

## Method

- The [driver](frameworks/local-cache.cjs) ran twice at [revision ad7681c](https://github.com/relationalproof/certus/commit/ad7681c) on logical CPUs 0–15 of a shared Linux host. Each run used all six orders of the three modes at both widths. Worker count order alternated by round. Each batch started empty with 96 jobs and no warm-up.
- The [adapter](frameworks/batch_cache.py) uses the CLI dispatcher. Each job hydrates the [4,800-ticket inbox](SPA.md) and performs eleven interactions. The [verifier](frameworks/batch.cjs) checks the snapshots, job marker and budget. All 6,912 timed jobs and 288 separate memory jobs passed. The cache counters recorded no failures, evictions or descriptor fallbacks.
- Throughput divides total jobs by total dispatcher time, including startup, input generation, worker shutdown and output flushing. It excludes launching the outer interpreter and verifying outputs. Each local [benchmark worker](frameworks/cache_worker.py) also returns one small counter summary at shutdown. This cost falls inside batch time and outside individual service times. CPU includes the dispatcher and reaped descendants.
- Service time runs from assignment to a worker through decoding its reply. The raw `durations` array groups jobs by worker in processing order. The corresponding `laneJobs` counts delimit those groups. The [report](frameworks/local-cache-report.cjs) checks each worker's elapsed time and local counters, then separates each worker's first request from its remaining requests. The first request can overlap interpreter startup. Later requests can overlap other workers' first requests. The [sustained throughput study](CACHE-THROUGHPUT.md) measures completion rates after all workers have processed their first jobs. Percentiles use nearest ranks for p95 and p99.
- Each memory checkpoint samples one completed job per worker with all pages and heaps still live. The report adds page-rounded sealed bytes to Linux proportional set size (PSS) because the file descriptors remain open after the mappings have been released. It counts each local copy separately. This estimate excludes kernel metadata, short-lived compilers and the external verifier. Peak usage can be higher.

## Reproduce

Use Linux with Python support for `os.memfd_create` and an available CPU set. Add `--smoke` to the driver for a short four-worker check. The report requires two complete runs.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/local-cache*.test.cjs
taskset -c 0-15 node bench/frameworks/local-cache.cjs
cp .work/local-cache.json .work/local-first.json
taskset -c 0-15 node bench/frameworks/local-cache.cjs
node bench/frameworks/local-cache-report.cjs .work/local-first.json .work/local-cache.json
```
