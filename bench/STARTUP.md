# QuickJS startup and precompiled scripts

**Compiling React DOM took more CPU than any other startup step.** In the offline [React inbox](SPA.md), loading its precompiled object reduced median preparation CPU from 8.949 to 0.717 ms on one logical CPU and from 8.438 to 0.661 ms on another. Executing the prepared React DOM code still took about 0.8 ms. Creating the QuickJS runtime and context used less than 0.2 ms in both runs.

[Stage timings and full job results](frameworks/startup-results.md) · [CPU 14 samples](frameworks/startup-14.json) · [CPU 6 samples](frameworks/startup-6.json)

## Full jobs

The four controls completed the same work in a fresh page and JavaScript process. Each cell shows the median over 48 jobs. The source control uses the production worker. The other controls select which scripts the benchmark worker can load from embedded bytecode.

| Precompiled scripts | CPU 14, CPU time (ms) | CPU 14, elapsed (ms) | CPU 6, CPU time (ms) | CPU 6, elapsed (ms) |
| --- | ---: | ---: | ---: | ---: |
| None | 51.781 | 68.955 | 50.443 | 77.093 |
| DOM bootstrap | 49.222 | 69.357 | 46.837 | 72.432 |
| React and React DOM | 42.104 | 58.033 | 39.212 | 58.777 |
| All three | 40.993 | 56.851 | 38.121 | 59.969 |

Precompiling all three reduced median full job CPU by 20.8% and 24.4%. Elapsed medians fell by 17.6% and 22.2%. Across both runs, this version used less CPU in 90 of 96 rounds and finished sooner in 85. The median paired CPU savings were 10.462 and 10.029 ms. Paired savings compare jobs within each round and can differ from the gap between two medians.

The DOM bootstrap alone saved 1.506 and 1.635 ms of CPU in the median pair. Its elapsed median rose slightly on CPU 14. On CPU 6 the React bundles alone had the lowest elapsed median. Small differences between configurations are sensitive to scheduling on this shared host.

## What to ship

**Keep the prototype in the benchmark.** The results support precompiling known scripts for repeated, fixed applications. Most of the savings came from two exact React 18.3.1 production bundles. A different release, build, or wrapper can miss both. The ordinary worker continues to evaluate source. There is no persistent cache, bytecode input API, or extra npm dependency for ordinary sessions.

The [build tool](../js/precompile.c) compiles three local scripts with the pinned QuickJS library. The [benchmark worker](../js/startup.h) compares frame type, length, and every source byte before loading a built-in object. Only the offline DOM bootstrap and the two exact bundle evaluations qualify. A miss uses source. The network bootstrap, application setup, isolation markers, and page state stay outside the cache. The adapter still sends the full source and enforces the same source limits. The [tests](frameworks/startup.test.cjs) cover changed source of the same length, longer source, isolation, and rejection of the benchmark protocol by the regular workers.

The three serialized objects occupy 687,641 bytes. Embedding both source and bytecode increased executable size from 1,059,856 to 1,920,480 bytes. In the separate instrumented runs, the median proportional memory of the QuickJS process after app setup increased by 473 and 487 KiB, rounded to the nearest KiB. Those readings compare two modes of the same benchmark binary with one active JavaScript process. They do not predict the memory overhead of a concurrent pool.

A useful next test is to measure how often the same script bytes recur across representative offline jobs and how much compilation CPU those repeats account for. Include misses, cache preparation time, and a memory budget before deciding whether a general cache would pay for itself.

## What the clocks include

- The [driver](frameworks/startup.cjs) verified the entire 29-turn request and state trace against the [hydration baseline](HYDRATION.md) in separate untimed runs. Each timed job hydrated 4,800 tickets, performed eleven interactions, and passed twelve state checks and two isolation probes. The offline workload excludes network requests, layout, and paint.
- On each logical CPU, the driver warmed each of six modes once, then ran 48 rounds with one job per mode. A six-round schedule balances positions and immediate predecessors. The two runs completed 576 measured jobs in total. Full job time includes the Node.js client round trip from admission through worker replacement. CPU includes Python and its two reaped children. Node.js CPU, one-time compilation at build time, and worker pool warm-up are excluded.
- Two modes collect finer timings with the [instrumented worker](frameworks/startup_worker.py). For the first five script frames, QuickJS separates compilation or object loading from execution. The in-process timers use monotonic elapsed time and thread CPU. Execution includes synchronous DOM calls and ends before the microtask checkpoint and result serialization. Bootstrap and isolation share the first Python evaluation.
- The Python timers span evaluation transactions, including IPC, startup on the first turn, and the final commit. They record elapsed time and separate process CPU for Python, QuickJS, and Rattle. The four evaluation turns through app setup took 23.067 → 8.969 ms and 24.035 → 9.218 ms in the median. Hydration follows these turns and showed little change in QuickJS CPU. The memory sample runs between setup and hydration. The report keeps instrumented jobs separate from the full job controls.
- The [report](frameworks/startup-report.cjs) checks the schedules, trace digests, worker fingerprints, source and object lengths, hit locations, and timing boundaries. Per-stage medians need not add up to the median total.

## Reproduce

Use Linux and the [measurement revision](https://github.com/relationalproof/certus/commit/bea1d3e) for matching driver sources. The report script is available in the [results revision](https://github.com/relationalproof/certus/commit/f560daa) and later. Install npm dependencies before building the benchmark worker. Choose two available logical CPU IDs and run the commands sequentially.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
./bazelw build //js:certus_profile //js:certus_startup
taskset -c 14 node bench/frameworks/startup.cjs
cp .work/startup.json .work/startup-first.json
taskset -c 6 node bench/frameworks/startup.cjs
node bench/frameworks/startup-report.cjs .work/startup-first.json .work/startup.json
node --test bench/frameworks/startup*.test.cjs
```
