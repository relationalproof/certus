# Why the inbox slows down at 32 workers

**In the slowest 5% of profiled jobs at 32 workers, synchronous bridge calls occupied 890 ms of the average 1,584 ms job.** Each job made the same 565 calls. Linux also recorded much longer waits for runnable Python and QuickJS processes. The [follow-up benchmark](BRIDGE.md) reduced the request count to 357 by caching selectors and batching text reads. The measurements cannot assign the time in a call to IPC alone.

[Detailed results](frameworks/pool-profile-results.md) · [Raw measurements](frameworks/pool-profile.json) · [Earlier lifecycle comparison](SUSTAINED.md)

## Choosing a worker count

The regular QuickJS worker completed 3,054 jobs. The driver and workers shared logical CPUs 0–15. All job latencies start at admission and include the final session replacement.

| Workers | Jobs/s | Median (ms) | p95 (ms) | p99 (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 33.71 | 102.07 | 213.38 | 301.07 |
| 16 | 62.47 | 229.50 | 491.91 | 588.55 |
| 32 | 47.72 | 406.97 | 1,679.13 | 2,788.78 |

Four workers had the lowest p99. Sixteen delivered the highest aggregate throughput in this run. Doubling from 16 to 32 reduced throughput and increased p99 by a factor of 4.7. The Node.js main thread spent 72% of the 32-worker control interval runnable and waiting for a CPU, compared with 9% at four workers.

The host was shared. Its one-minute load average at the start of each run ranged from 27.41 to 77.86. The 32-worker controls ranged from 19.08 to 107.77 jobs/s. A short trial on this host cannot establish a capacity limit or reliably estimate instrumentation overhead. Use the controls above for ordinary execution. The profiled jobs below come from separate runs.

## Where slow jobs spend time

The profiling worker completed 3,600 jobs and counted 2,034,000 bridge calls. Across both versions all 6,654 jobs passed all 79,848 application checks and their isolation checks. Each row below uses means in milliseconds for the same jobs at 32 workers.

| Group | Jobs | Job time | Bridge wall | Driver and pipes | QuickJS CPU | QuickJS runnable wait | Python runnable wait |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 1,443 | 461.96 | 209.46 | 79.53 | 53.38 | 166.82 | 180.20 |
| Slowest 5% | 73 | 1,584.07 | 889.51 | 296.11 | 66.27 | 552.26 | 765.02 |

Bridge wall time increased by 680 ms between these groups. Of the 890 ms in the slow group, 390 ms were inside Rattle page round trips, 23 ms were in the rest of Python bridge handling, and 477 ms were outside that handler. The last interval includes socket traffic, framing, JSON conversion, and scheduling. Rattle itself used only 6.15 ms of CPU on average in the slow group.

The third run at 32 workers was particularly slow. Selecting the slowest 5% **within each run** still showed higher bridge times and longer QuickJS and Python runnable waits in all four runs. The [per-run table](frameworks/pool-profile-results.md#variation-within-each-profiled-run) shows the size of each change. These associations do not isolate a single cause.

## How the clocks fit together

The [driver](frameworks/pool-profile.cjs) uses the same offline React inbox, state checks, and fresh Rattle session per job as the [sustained pool](SUSTAINED.md). Every lane performs one verified warm-up. The driver then issues jobs until both five seconds and 96 admissions have passed, drains all workers, and tears them down. It rotates the widths over four rounds. At each width the control and profile runs are adjacent, each going first twice. There is no external queue, network request, or live browser in this workload.

The [report generator](frameworks/pool-profile-report.cjs) pools durations for each width and mode, uses nearest rank for p95 and p99, and divides total jobs by total timed seconds. It splits each profiled job before averaging. It rejects missing trials, failed jobs, mismatched counts, and negative residuals.

1. **Driver and pipes** is the Node.js job interval outside the [Python slot](frameworks/pool_profile.py) calls. It includes serialization on both ends, pipes, driver work, assertions, and delays between commands.
2. **Open and finish** includes document load, counter collection, teardown, and replenishment. The profiling adapter reads the native counters with one extra evaluation in finish. An independent Python call count must match the native count.
3. **Adapter** covers evaluation outside the transaction commands and the QuickJS exchange. **Begin and commit** covers the two transaction commands for each evaluation.
4. **Exchange outside bridge** includes worker startup, boot, JavaScript execution, framing, result handling, and waits outside synchronous DOM calls.
5. **Bridge transfer**, **bridge handling**, and **Rattle round trips** partition the [native bridge timer](../js/profile.h). Subtracting the Python handler gives transfer time. Subtracting its nested page commands gives handling time. Page commands include pipe I/O and Rattle work.

Linux scheduler counters overlap those intervals. Never add runnable waits to wall time or infer time spent blocked on a pipe from those counters. The adapter samples the new QuickJS process through the final checked evaluation and takes Rattle deltas from open to the same point. Python process CPU and runnable wait span open through replenishment. The Node.js main thread uses per-run scheduler deltas. The thread CPU timer in the native bridge separates QuickJS bridge CPU from other worker CPU, which includes startup and serialization. These clocks have slightly different sampling boundaries.

## Reproduction

Follow the [build instructions](../README.md#quick-start) and select CPUs available to the process. The [measured revision](https://github.com/relationalproof/certus/commit/092acf3) used an AMD Ryzen AI Max+ 395, Linux 7.2.15, Python 3.14.10, Node.js 26.13.1, and React 18.3.1. The JSON records source, bundle, and executable digests.

```sh
./build.sh --js
./bazelw build //js:certus_profile
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/pool*.test.cjs
taskset -c 0-15 node bench/frameworks/pool-profile.cjs
node bench/frameworks/pool-profile-report.cjs .work/pool-profile.json > .work/pool-profile-results.md
```

Use `--smoke` on the driver for one short pair at four workers. The report requires all 24 runs. To reproduce the published tables, pass `bench/frameworks/pool-profile.json` to the report generator.
