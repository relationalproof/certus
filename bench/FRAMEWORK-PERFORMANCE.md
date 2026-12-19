# Offline framework performance

On December 19, 2026, a fresh Certus session reached its first JavaScript result in **60.10 ms** at the median. Headless Chromium took **163.62 ms**. After mounting the counter application, median process-tree memory was **11.14 MiB** for Certus and **166.38 MiB** for Chromium. These measurements cover a single offline page in a new process on one Linux host.

The advantage depended on the operation. Certus mounted the small counter application and completed the first click sooner in all three frameworks. Chromium mounted the separate eight-row list sooner in all three. Certus also encountered a hard limit on larger lists.

[Median and p95 tables](frameworks/results.md) · [Raw nanosecond and memory samples](frameworks/perf.json) · [DOM call counts](frameworks/calls.json) · [Timing driver](frameworks/perf.cjs) · [Compatibility checks](FRAMEWORKS.md)

## Counter and click latency

Each cell shows median milliseconds for **Certus / Chromium**. Bundle loading and mounting are separate operations.

| Framework | Load bundles | Mount counter | First click | Repeated click | Evaluate `1` |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preact 10.26.4 | 1.89 / 5.03 | 2.74 / 5.28 | 1.44 / 3.77 | 1.06 / 0.90 | 0.10 / 0.70 |
| Vue 3.5.13 | 16.57 / 16.67 | 2.22 / 7.88 | 1.02 / 4.86 | 0.62 / 0.93 | 0.09 / 0.69 |
| React and React DOM 18.3.1 | 18.41 / 24.34 | 2.94 / 8.80 | 1.55 / 8.16 | 1.22 / 1.29 | 0.10 / 0.81 |

A repeated Preact click took longer in Certus. Vue clicks took less time in Certus. The React medians were close. The constant expression gives a reference for the cost of one driver round trip. It includes the protocol and execution overhead of each stack. All timings retain this cost.

## Keyed list scaling

The [list workload](frameworks/list.cjs) creates a separate root for each size. It mounts numbered rows, moves the last row to the front and inserts a new row second, then removes the moved row. The driver checks every label in order and the identity of each surviving row after every operation.

| Framework | Eight-row mount, ms (Certus / Chromium) | Largest size completed in Certus | First blocked mount | DOM calls for eight-row mount |
| --- | ---: | ---: | ---: | ---: |
| Preact | 2.75 / 0.82 | 8 | 16 | 70 |
| Vue | 1.12 / 0.80 | 32 | 64 | 26 |
| React | 1.97 / 1.01 | 24 | 32 | 42 |

The driver tested 2, 8, 16, 24, 32, and 64 rows in ascending order. Chromium completed every size. For each framework, all 21 Certus sessions hit the same first blocked size. Each failure reset the JavaScript context, so the driver skipped larger sizes for that session. The sampled sizes bound the failure point. They do not establish the exact maximum.

The [untimed trace](frameworks/calls.cjs) counted requests at the Python bridge, including the rejected request. Each blocked mount tried a 129th DOM call in a single evaluation. The [128-call limit](../js/README.md#runtime-limits) stayed in effect. The failed operation has no timing in the summary. Earlier verified operations keep their timings.

- Preact used 19 child queries and 17 parent queries during the eight-row mount. Those 36 reads made up just over half of the 70 calls.
- Vue used nine element creations, eight text assignments, and nine appends. At every completed size its move and insert took four calls and removal took two.
- React used ten tag reads during a 22-call counter click. Its eight-row list mount used five tag reads and eight child queries.

These counts suggest testing fewer parent, child, and tag lookups across the bridge. Call counts alone cannot determine how much time those lookups took.

## Measurement boundaries

- **Environment.** The [measured revision](https://github.com/relationalproof/certus/commit/05254c8) ran on an AMD Ryzen AI Max+ 395 with Linux 7.2.15, logical CPUs 0–31 available, Python 3.14.10, Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. The Rattle and QuickJS executables and production bundle digests match the [compatibility replay](frameworks/replay.json). No engine code or resource limits changed for this benchmark.
- **Sampling.** One warm-up round preceded 21 measured rounds. Each round ran one fresh session per engine and framework, sequentially. Framework order rotated and the engine that ran first in a pair alternated across rounds. Each engine contributed 63 measured starts. The operating system file cache stayed warm. No trial was discarded as an outlier.
- **Startup.** An already running Node.js driver started its monotonic timer before spawning the [Python session adapter](frameworks/worker.py) or calling Playwright's `chromium.launch()`. Timing ended after loading the same empty application container and returning `1` from JavaScript. Certus includes Python imports, the Rattle page process, and QuickJS startup. Chromium includes browser launch and creation of an offline page. The shared driver and its Playwright import are outside the timer.
- **Application.** The driver used the [same counter](frameworks/app.cjs) and local bundles as the compatibility run. Loading includes source transfer and execution. Mounting starts with the application script after bundle loading. A click includes finding the button and invoking its synthetic click handler. React uses `flushSync`. Timings end at the evaluation response. The next evaluation checks DOM text and identity outside the timer. No timer advance, screenshot, layout check, or paint wait is included. These methods measure observable DOM work through the two automation interfaces.
- **Repeated operations.** After the first click, each session alternated ten constant evaluations with ten more clicks. Each click had to increment the counter once. The report uses the median of the ten measurements of each type per session. List operations run once per size after the clicks with the same loaded framework. Earlier roots are detached. Prior activity and retained objects can affect later sizes.
- **Memory.** The driver summed proportional set size (PSS) from Linux `/proc/<pid>/smaps_rollup` across the engine process and all descendants, excluding the common Node driver. Mounted samples covered three Certus processes and six Chromium processes. The two snapshots follow the first constant evaluation and the initial counter validation. They measure resident memory at those points. They cannot establish peak usage or incremental memory per additional tab.
- **Statistics.** The [report generator](frameworks/report.cjs) uses the median and nearest-rank p95. For a group of 21, p95 is the twentieth sorted value. The small sample and normal system scheduling make tail estimates variable. The results apply to this offline workload. Live sites, external scripts, hydration cost, rendering pixels, parallel tabs, and sustained throughput remain unmeasured.

## Reproduce

Follow the [framework setup](FRAMEWORKS.md#reproduce-the-comparison) first. Run on Linux with permission to read the task and memory accounting files of the engine processes. The timing driver expects to be the sole parent of one engine at a time. Run these commands from the repository root.

```sh
node --test bench/frameworks/*.test.cjs
node bench/frameworks/perf.cjs --smoke
node bench/frameworks/perf.cjs
node bench/frameworks/report.cjs .work/framework-perf.json > .work/framework-perf.md
node bench/frameworks/calls.cjs > .work/framework-calls.json
```

The smoke run writes `.work/framework-smoke.json` after one warm-up and one measured round. The full run writes `.work/framework-perf.json`. Only an explicit DOM call limit error during a list operation counts as a blocked sample. Other errors and failed observations stop the run. CI validates the recorded report and runs the untimed workload, leaving timing measurements to a dedicated run.
