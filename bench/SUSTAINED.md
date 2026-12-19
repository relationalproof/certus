# Sustained load and session pooling

**Start with a pool of four workers for this offline inbox workload.** At four workers the pool completed 25.69 jobs/s, about twice the fresh-process rate of 12.62 jobs/s. Its p99 latency fell from 587 to 326 ms. Each job still received a new Rattle session and QuickJS heap. The [batch CLI](../transport/BATCH.md) now uses the same lifecycle with one input line per job.

[Timing and memory tables](frameworks/sustained-results.md) · [Three rotating runs](frameworks/sustained.json) · [Extended 32-worker run](frameworks/long-run.json)

## Throughput and tail latency

Three runs per combination completed 4,581 timed jobs with no observed failures. Each job loads the same server-rendered page, hydrates it, and performs eleven verified interactions. Each table cell gives **jobs per second / p99 milliseconds**. The [full tables](frameworks/sustained-results.md) include p95, individual run ranges, and memory.

| Workers | Fresh process | Prewarmed pool | Same-owner session reuse |
| ---: | ---: | ---: | ---: |
| 1 | 5.80 / 330 | 9.44 / 181 | 9.04 / 211 |
| 4 | 12.62 / 587 | 25.69 / 326 | 25.07 / 330 |
| 8 | 16.62 / 1,114 | 22.83 / 1,111 | 19.33 / 1,283 |
| 16 | 15.03 / 1,955 | 28.30 / 2,689 | 20.71 / 1,775 |
| 32 | 13.43 / 6,077 | 22.55 / 4,738 | 21.23 / 3,353 |

The pool had the highest aggregate throughput at 16 workers. Compared with four workers, that gave about 10% more throughput while p95 increased from 277 to 1,865 ms. At 16 workers the pool also had a higher p99 than the fresh process. The four-worker point is a useful candidate when latency matters. It is not a production capacity limit.

**Run-to-run variation was large.** The shared host's one-minute load average before each run ranged from 80.71 to 156.48. At 32 workers, short pool trials ranged from 9.32 to 50.49 jobs/s. One worker in a short trial finished just one job. Higher throughput or lower latency in a single run cannot identify the cause of contention.

## Longer run at 32 workers

The follow-up added 2,135 timed jobs. Across both experiments, **6,716 timed jobs completed with zero observed failures and 80,592 inbox checks**. Warm-ups and memory checkpoint jobs are excluded from these counts.

| Mode | Jobs | Jobs/s | p95 (ms) | p99 (ms) | Occupied PSS before → after (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh | 740 | 23.85 | 2,258 | 3,294 | 350.67 → 351.33 |
| Pool | 846 | 26.91 | 2,181 | 2,676 | 351.29 → 353.30 |
| Reuse | 549 | 17.47 | 2,819 | 3,376 | 351.31 → 352.98 |

The pool completed 12.8% more jobs per second than fresh processes in this run. Its p99 was 18.8% lower. Each worker completed at least 15 jobs, giving the measurements more coverage beyond initial startup. The one-minute load averages at the start of the three runs were 83.27, 85.79, and 102.74, respectively. Reuse ran last under heavier load. This single comparison cannot establish that retaining the session caused the lower throughput.

The pool still had a p99 above 2.6 seconds at 32 workers. Eliminating repeated Python startup alone did not resolve the long delays at this width. The [follow-up profile](POOL-PROFILE.md) measures CPU scheduling, driver delays, and bridge round trips in the same jobs.

## Memory and ownership

In the separate four-worker series, pooled PSS went from 45.73 to 46.11 MiB between the first and fiftieth jobs per worker. Fresh processes changed by +0.08 MiB and same-owner reuse by +0.14 MiB. At 32 workers all three modes used about 350 MiB while occupied. At four workers pooling improved completion times while occupied memory stayed similar.

Keep a session for one owner when cookie and click-budget continuity is required. The short trials showed little difference in throughput at four workers between pooling and reuse, and their ranges overlapped. A fresh session per job avoids sharing that state across owners.

## What stays warm

This experiment used a benchmark-only prototype. A [later benchmark](../transport/BATCH.md#whole-command-benchmark) measures the public batch command. The MCP server and persistent session protocol are unchanged. The [driver](frameworks/sustained.cjs) assigns work to a fixed number of sequential [workers](frameworks/pool.cjs). Each worker has at most one active job.

| Mode | Before a job | At completion | Ownership |
| --- | --- | --- | --- |
| Fresh | Launch Python and create a Rattle session | Close the session and reap Python | New owner per job |
| Pool | Take an idle Python process with an unused Rattle session | Close the session and create a new one before accepting another job | New owner per job |
| Reuse | Load a new document into the same Python and Rattle session | Keep the session until the next load | One owner per worker |

Every job loads its own document and runs in a fresh QuickJS heap. The pool prestarts the Python adapter and Rattle session. It does not retain a page, React instance, or JavaScript globals between jobs. In reuse mode, the next document load shuts down the preceding QuickJS worker. The last shutdown happens at teardown.

### Isolation and failures

The [offline adapter](frameworks/pool_worker.py) accepts one active job token per worker. It rejects overlapping jobs, stale tokens, owner changes on a retained session, and commands outside its offline workload. The driver checks the initial click budget and verifies that the preceding job left no JavaScript or DOM marker in the new document. It writes a unique job marker into each and checks both again at completion. Every workflow also checks the 12 [inbox states](SPA.md) including server node identity, submitted text, and retained edits.

A failed job retires the worker. The next job starts a clean process. No failed job is retried. An isolation check failure, a missing process in a memory snapshot, or a failed checkpoint invalidates the experiment.

The [lifecycle tests](frameworks/pool_isolation.py) seed a cookie marker, consume a click, change the base URL, and install a variable, a DOM edit, a listener, and a timer. They check that the pool discards the prior session, restores the initial budget, and clears the cookie list. For the same owner, document replacement drops the JavaScript heap and invalidates the prior snapshot while **preserving cookies and the remaining click budget**. The inbox uses scripted events, so it does not spend that session budget. Separate [failure tests](frameworks/pool.test.cjs) exercise task rejection and clean restarts.

Owner labels and job tokens are local test inputs. They do not authenticate users. These checks cover controlled offline state transitions. They do not establish tenant isolation for untrusted browsing, network resources, or a shared service.

## What the clocks cover

The earlier [batch benchmark](CONCURRENCY.md) released every page together after hydration. Here a worker starts its next job as soon as it finishes the current one. It never waits for another worker during the timed run. The driver generates no external arrival queue. Throughput describes a fixed set of busy workers, and latency excludes queueing before admission.

Each job loads the same React inbox with 4,800 local tickets, hydrates eight visible rows, and performs the same eleven interactions. The Node.js monotonic clock includes process work specific to the mode, the adapter round trips, the isolation probes, every state check, and the handoff back to the worker. In particular, pool replenishment is timed. The preparation table reports the initial cost of bringing all pooled workers online separately.

Each concurrency level has three independent runs per mode. Each mode goes first, second, and third once at each level. A verified warm-up job runs on every worker before the timer starts. The driver continues admitting jobs until at least five seconds have passed and at least 48 jobs have started. All in-flight jobs finish before the timer stops. The driver tears down the workers between runs.

A [separate follow-up](frameworks/long-run.cjs) on [revision 8788913](https://github.com/relationalproof/certus/commit/8788913) ran 32 workers for at least 30 seconds and at least 320 jobs per mode. The three modes ran once each in fresh, pool, reuse order. The longer window lets each worker run more jobs. Changes in host load during this fixed order may affect comparisons. The follow-up uses the same lifecycle and timings but has a separate results table.

The [report generator](frameworks/sustained-report.cjs) divides total successes by total measured seconds across the three runs. The range gives the minimum and maximum individual run rates. The median, p95, and p99 pool successful job durations. Percentiles use nearest rank. A small sample puts p99 near the maximum. Jobs on the same worker also share resource and scheduling conditions. These short runs cannot establish long-term service capacity.

## Memory sampling

Before and after each timed run, the driver holds one fully checked job open on every worker. It sums Linux proportional set size (PSS) across the Python, Rattle, and QuickJS processes, excluding the Node.js driver. Every checkpoint must contain three processes per worker. Samples are taken outside the timer. A separate four-worker run checks memory at job 1, 10, 25, and 50 per worker, for 200 jobs per mode. These are occupied snapshots. They do not measure idle or peak memory and cannot rule out slow leaks.

## Reproduction

The [measured revision](https://github.com/relationalproof/certus/commit/9027fd2) used logical CPUs 0–15 on a shared AMD Ryzen AI Max+ 395 running Linux 7.2.15. The software was Rattle `3237c149`, QuickJS 2026-06-04, Python 3.14.10, Node.js 26.13.1, and React and React DOM 18.3.1. Follow the [Rattle setup](../README.md#quick-start). Choose a CPU set available to the process. The full run uses up to 32 concurrent local workers.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/pool.test.cjs bench/frameworks/sustained*.test.cjs
taskset -c 0-15 node bench/frameworks/sustained.cjs
taskset -c 0-15 node bench/frameworks/long-run.cjs
node bench/frameworks/sustained-report.cjs .work/sustained.json .work/long-run.json > .work/sustained-results.md
```

Append `--smoke` to the `sustained.cjs` command for a short check at one and four workers and two memory checkpoints. This writes `.work/sustained-smoke.json`. The report generator requires all 45 timed runs and the complete memory series. To reproduce the published tables, pass `bench/frameworks/sustained.json` and `bench/frameworks/long-run.json` to the generator.
