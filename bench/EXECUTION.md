# Where keyed list updates spend time

**Moving the last React row to the front cost 4.40× as much worker CPU time as moving the first row to the end.** Both edits preserved the same 1,024 rows. React called `appendChild` 1,023 times in one direction and once in the other. The more expensive direction used more CPU in all 21 control pairs.

[All medians and p95 values](frameworks/execution-results.md) · [Framework trials](frameworks/execution.json) · [React rotations](frameworks/rotation.json) · [JavaScript loops](frameworks/pure.json)

## Two rotations, no insertions or removals

The [rotation experiment](frameworks/rotation.cjs) preserved the keys and the number of children. It changed only the direction of a one-position rotation. The driver checked every row's order, label, and object identity after the initial mount and the rotation.

| Move | Appends | Bridge requests | Control CPU | Profile CPU | Renderer CPU | DOM CPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Last to first | 1,023 | 34 | 46.021 | 46.833 | 41.587 | 3.903 |
| First to last | 1 | 3 | 10.452 | 10.541 | 8.980 | 0.192 |

Times are medians in milliseconds. Controls used the standard worker. The profiling worker measured CPU inside the synchronous renderer and its DOM calls. The renderer column subtracts the measured DOM calls within each trial. The median paired difference in control CPU time was 35.830 ms.

This workload exposed a large difference in the work React scheduled for two visually similar changes. A [follow-up placement probe](SIBLINGS.md#where-react-spends-the-time) counted 522,753 Fiber sibling steps for the last-to-first rotation and zero for the reverse rotation.

## Standard move and insertion

The [framework experiment](frameworks/execution.cjs) used the same [keyed list](frameworks/list.cjs) as the [cache benchmark](CACHE.md). It mounted the list, moved the last row to the front and inserted a new second row, then removed the moved row. The table reports median worker CPU time in milliseconds for the middle operation at 1,024 rows.

| Framework | Control | Profile | View | Renderer | DOM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preact | 18.852 | 21.118 | 6.594 | 8.425 | 5.882 |
| Vue | 11.597 | 12.042 | 7.441 | 4.345 | 0.241 |
| React | 46.018 | 46.802 | 1.323 | 41.551 | 4.011 |

- **Preact** read `nextSibling` 2,051 times. The [sibling benchmark](SIBLINGS.md) measures complete walks and the effect of caching positions on this update.
- **Vue** spent more CPU time building the view than running the synchronous renderer. It called `insertBefore` twice.
- **React** called `appendChild` 1,024 times. The renderer outside measured DOM calls accounted for a median 88.5% of profiled worker CPU, computed as a fraction within each trial.

### What the clocks cover

The [benchmark worker](../js/profile.h) adds a thread CPU clock and bridge counters in a separate `certus_profile` binary. The regular `certus_js` binary omits both. The [adapter](frameworks/execution_worker.py) instruments a private copy of the DOM bootstrap before the prototypes are frozen. Both modes load the same unmodified production bundles, use the same Rattle page host, and retain the ordinary request and execution limits.

The **view** interval includes preparing labels and creating virtual nodes, ending immediately after the outer `h()` call. The **DOM** interval sums outermost calls to [wrapped methods and accessors](frameworks/dom-probes.js) on the node, element, text, event target, and HTML element prototypes and document methods. Nested DOM calls count once. Nonconfigurable properties and direct field reads are outside these probes. The **renderer** interval includes reconciliation, commit work, wrapper overhead outside the timed calls, and any unwrapped operations through the return of the synchronous render. The timers cannot isolate reconciliation from the rest of that work.

Total worker CPU uses Linux `/proc/<pid>/schedstat` around the evaluation. It includes work outside the synchronous renderer, such as result serialization, queued jobs, and final batch flushing. Phase CPU uses `CLOCK_THREAD_CPUTIME_ID`. Individual medians need not add up. Probes have a cost, particularly on frequent small calls. For example, Preact mount CPU at 1,024 rows rose from 27.539 ms in the control to 36.376 ms with probes. Use controls when estimating ordinary execution cost.

## Bridge and IPC

The following numbers are **elapsed milliseconds** for the standard move and insertion at 1,024 rows. They overlap the CPU measurements above. The Python timer covers `Session.run` and excludes the Node.js driver, framework loading, setup, and validation.

| Framework | Requests | Control elapsed | Profile elapsed | Bridge total | Page command | Python handling | Transfer and other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preact | 3 | 20.369 | 24.233 | 0.826 | 0.348 | 0.100 | 0.334 |
| Vue | 3 | 13.016 | 13.920 | 0.743 | 0.328 | 0.100 | 0.301 |
| React | 36 | 56.353 | 54.268 | 6.276 | 2.417 | 0.815 | 3.126 |

For each evaluation, the C worker timed all synchronous DOM exchanges through receipt of the reply, including requests made during the final flush. The Python adapter measured the nested `Bridge.call` and `Page.command` intervals. The report computes three components before taking percentiles.

1. Page command time includes pipe I/O and Rattle work during bridge requests. It excludes transaction begin and commit.
2. Python handling is the time in `Bridge.call` outside page commands.
3. Transfer and other time is the bridge total outside `Bridge.call`. It includes worker framing, socket traffic, JSON conversion in the adapter, and scheduling delays. The experiment cannot separate pure IPC latency from these costs.

System load was high. React's bridge p95 was 27.062 ms against a median of 6.276 ms. Profiles and controls alternate, but the scheduler can still affect them differently. A lower elapsed median with probes does not imply that the probes accelerate execution.

## QuickJS and V8 without a DOM

The [pure JavaScript experiment](frameworks/pure.cjs) ran the same closure with the same labels in a fresh QuickJS worker and a fresh Node.js V8 context. No framework bundle was loaded. QuickJS had to report zero DOM requests. Both engines read the same Linux thread CPU clock, using a [Node-API helper](frameworks/thread-clock.c) on V8. The timer excludes setup, one warm-up invocation per loop, and output checks. The table reports median microseconds per iteration at 1,024 rows.

| Loop | QuickJS | Node.js V8 | Ratio of medians |
| --- | ---: | ---: | ---: |
| Create row objects | 248.436 | 22.709 | 10.94× |
| Match keys with a map | 337.438 | 64.510 | 5.23× |
| Scan forward per placement | 11,887.249 | 446.483 | 26.62× |
| Track the next stable sibling in one backward pass | 52.126 | 11.173 | 4.67× |

The model marks a key for placement when it is new or its old index falls below the highest index already seen. Moving the last key to the front leaves a suffix of keys marked for placement. The forward loop repeatedly scans that suffix. The backward loop remembers the next stable position as it walks. Both return the same checked positions for this input. The forward case ran three iterations per sample and the other loops ran 32. The benchmark divides the measured batch by the iteration count.

These loops illustrate sensitivity to algorithm and engine. They do not execute React internals or establish a general QuickJS-to-V8 speed ratio. V8 runs inside Node.js with its default compilation behavior. Thread CPU excludes work done by other threads. No Chromium rendering, layout, paint, or live website activity enters this comparison.

## Sampling and reproduction

All experiments used one warm-up round and 21 recorded rounds on logical CPU 14 of an AMD Ryzen AI Max+ 395 running Linux 7.2.15. The framework and pure JavaScript runs rotated 128, 512, and 1,024 rows and alternated pair order. The rotation experiment alternated direction and worker order at 1,024 rows. All 378 framework, 84 rotation, and 126 pure JavaScript trials passed their checks. The nearest-rank p95 is the twentieth sorted value in a group of 21.

The runs used Rattle at `3237c149`, QuickJS 2026-06-04, Python 3.14.10, Node.js 26.13.1 with V8 14.6.202.34-node.40, Preact 10.26.4, Vue 3.5.13, and React with React DOM 18.3.1. The raw files record binary and source digests for the [framework](https://github.com/relationalproof/certus/commit/60e1942), [pure JavaScript](https://github.com/relationalproof/certus/commit/250d615), and [rotation](https://github.com/relationalproof/certus/commit/36da455) drivers.

Follow the [Rattle setup](../README.md#quick-start). Use Linux with task scheduling statistics, Node.js with development headers, and a C compiler. Select a logical CPU available to the process. Run from the repository root.

```sh
./build.sh --js
./bazelw build //js:certus_profile
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
taskset -c 14 node bench/frameworks/execution.cjs
taskset -c 14 node bench/frameworks/pure.cjs
taskset -c 14 node bench/frameworks/rotation.cjs
node bench/frameworks/execution-report.cjs .work/execution.json .work/pure.json .work/rotation.json > .work/execution-results.md
./bazelw build //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

Each driver accepts `--smoke` for one warm-up and one recorded round with a separate output file. The [report generator](frameworks/execution-report.cjs) requires full schedules, matching runtime inputs, valid nested intervals, and consistent write counts. CI checks the published tables and runs smaller live cases without timing thresholds.
