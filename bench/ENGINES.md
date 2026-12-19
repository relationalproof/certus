# QuickJS and Node V8 with a shared Rattle backend

**Keep QuickJS as the default.** It started faster in all 105 pairs and used less memory at all 252 paired snapshots. Node V8 had an advantage on repeated, CPU-intensive React updates. This experiment compares two worker implementations. Node startup, its runtime libraries, and the JavaScript framing adapter contribute to the results. An embedded V8 worker could have different costs.

[All timings and memory samples](frameworks/engine-results.md) · [Raw trials](frameworks/engines.json) · [Measured revision](https://github.com/relationalproof/certus/commit/4ec36ed)

The [React inbox benchmark](SPA.md) tests the same engine choice on a paginated application with Chromium as a third reference. It also measures the complete process tree and includes adapter startup.

## How much work pays for startup?

The tables show medians. Full list sessions include starting a worker, loading React and React DOM, setting up and mounting the list, moving one row and inserting another, and removing the moved row.

| Rows | QuickJS elapsed (ms) | Node V8 elapsed (ms) | Pairs with lower V8 elapsed time |
| ---: | ---: | ---: | ---: |
| 128 | 32.462 | 65.382 | 0/21 |
| 512 | 64.322 | 94.401 | 0/21 |
| 1,024 | 124.335 | 122.471 | 15/21 |

At 1,024 rows the Node worker spent an extra 27 ms starting up. It recovered much of that cost during the move and insertion. The two workers used almost identical median CPU time for the full list session, 99.376 ms for QuickJS and 99.264 ms for Node V8.

| Phase at 1,024 rows | QuickJS elapsed (ms) | Node V8 elapsed (ms) | QuickJS CPU (ms) | Node V8 CPU (ms) |
| --- | ---: | ---: | ---: | ---: |
| Worker startup | 3.960 | 31.097 | 2.796 | 26.769 |
| Start through mount | 62.825 | 94.714 | 44.441 | 75.521 |
| Move and insert | 54.062 | 22.411 | 46.777 | 18.557 |
| Remove | 9.265 | 6.469 | 8.389 | 5.334 |

## Repeated work on one page

A second workload repeatedly rotated 1,024 rows and restored their order. Each row below includes startup and all measured work through the end of that cycle.

| Cycles | QuickJS elapsed (ms) | Node V8 elapsed (ms) | Pairs with lower V8 elapsed time |
| ---: | ---: | ---: | ---: |
| 1 | 134.020 | 128.855 | 12/21 |
| 2 | 208.596 | 144.614 | 20/21 |
| 5 | 405.663 | 168.241 | 21/21 |

At five cycles Node V8 used 124.615 ms of worker CPU compared with 317.488 ms for QuickJS. On the fifth last-to-first rotation alone, median elapsed time was 5.223 ms for Node V8 and 54.669 ms for QuickJS. This specific rotation triggers a quadratic sibling search in React. Its speed ratio should not be generalized to ordinary page interactions.

### Continuous updates without validation gaps

The [follow-up driver](frameworks/continuous.cjs) issued the same 15 evaluations consecutively from Python. It took no intermediate memory samples and ran no validation scripts between edits. This [run](frameworks/continuous.json) used 21 additional pairs on [revision 75629e1](https://github.com/relationalproof/certus/commit/75629e1). It checked the request and write counts for every phase against the first experiment and verified the final row order and length. The first experiment supplies the per-edit identity checks.

| Cumulative from startup | QuickJS elapsed (ms) | Node V8 elapsed (ms) | QuickJS CPU (ms) | Node V8 CPU (ms) | Pairs with lower V8 elapsed time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Through mount | 61.364 | 97.172 | 43.670 | 74.112 | 1/21 |
| One cycle | 130.462 | 130.404 | 102.172 | 102.448 | 11/21 |
| Two cycles | 195.623 | 146.543 | 154.548 | 112.690 | 21/21 |
| Five cycles | 392.190 | 174.573 | 307.879 | 131.973 | 21/21 |

The first cycle was close to a tie. From the second cycle onward, Node V8 had lower cumulative elapsed and worker CPU time in all 21 pairs. At five cycles the elapsed ratio was **2.25×**. This result holds without validation gaps on this workload. It does not establish a general threshold for choosing an engine.

## Worker memory

| Snapshot at 1,024 rows | QuickJS PSS (MiB) | Node V8 PSS (MiB) | QuickJS RSS (MiB) | Node V8 RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Startup | 1.414 | 18.379 | 3.570 | 44.949 |
| After mount | 4.966 | 28.589 | 7.188 | 61.320 |
| After removal | 6.428 | 34.040 | 8.703 | 66.383 |
| After five rotations and returns | 6.677 | 37.515 | 8.887 | 70.324 |

The last row comes from the separate rotation experiment. Node V8's median PSS there was 5.6 times QuickJS's. For a browser serving many short sessions, the measured startup and memory costs favor QuickJS.

## What the prototype runs

The [V8 worker](frameworks/v8-worker.cjs) runs as a separate Node.js process using the same executable as the benchmark driver. It creates one V8 context per document and executes the standard [Certus DOM bootstrap](../js/dom.js). Both workers use the same socket protocol, Python [Session](../transport/session.py), transaction handling, 128-request budget, and Rattle page. The [adapter](frameworks/engine_worker.py) selects the worker only inside the benchmark. The Certus CLI continues to use QuickJS.

This prototype accepts **trusted local fixtures only**. A Node.js VM context provides no security boundary for untrusted code. The adapter supports offline bootstrap, synchronous evaluation, bridge requests, result serialization, flushing, and shutdown. It rejects Promise results and has no network, timer-driving, or host click frames. It does not reproduce the QuickJS heap, CPU, or job limits. In-page events dispatched by the fixtures still run.

The [live tests](frameworks/engine.test.cjs) exercise rendering, in-page events, keyed updates, and hydration for Preact 10.26.4, Vue 3.5.13, and React 18.3.1. They also cover writes during serialization, Unicode, oversized results, rollback, context reset, and request limits. The performance experiment uses React and React DOM 18.3.1 production bundles without renderer instrumentation.

## Workloads

The [driver](frameworks/engines.cjs) starts a new Python adapter, Rattle page, and JavaScript worker for each trial. A pair runs the same workload once on each engine. Cases rotate and pair order alternates each round. One warm-up round is discarded. The 21 recorded rounds contain 84 pairs, or 168 fresh workers.

- The [list workload](frameworks/list.cjs) mounts 128, 512, or 1,024 keyed rows, moves the last row to the front while inserting a new second row, then removes the moved row.
- A separate [rotation workload](frameworks/rotation.cjs) mounts 1,024 rows and keeps the same page and worker for five cycles. Each cycle moves the last row to the front and then restores the original order. It preserves every key. The two directions have different costs [inside React](SIBLINGS.md#where-react-spends-the-time).

After every render, [validation](frameworks/scale.cjs) checks label order, list length, and retained node identity. The 1,025-row intermediate state exceeds the selector snapshot limit, so validation walks host element links in groups of 32. The driver compares request counts and connected write counts across the pair. The [report generator](frameworks/engine-report.cjs) also checks each phase against expected counts, the schedule, positive timings, and memory bounds.

| Phase at 1,024 rows | Bridge requests per worker | Connected writes per worker |
| --- | ---: | ---: |
| Mount | 78 | 2 |
| Move and insert | 36 | 1,024 |
| Remove | 3 | 1 |
| Last to first | 34 | 1,023 |
| Return to original order | 3 | 1 |

## Reading the measurements

**Elapsed time** covers each Python `Session.run` call. Startup includes launching the worker, bootstrapping the DOM, and evaluating `void 0` on an already loaded page. Loading both React bundles, setting up the list, and rendering are separate phases. Python and Rattle startup, HTML parsing, the outer Node driver, and shutdown are excluded.

**Worker CPU time** comes from the Linux process CPU clock. It includes all worker threads, including V8 compilation and garbage collection during the measured phases. Startup uses cumulative worker CPU since launch. Later phases use differences. Python, Rattle, and time waiting for the CPU or IPC are outside this clock.

**Totals** in the first experiment sum phase times within each trial before computing medians and nearest-rank p95. They exclude validation, memory sampling, and gaps between calls. Validation can warm caches and give V8 time to compile between renders. The continuous experiment reads cumulative clocks directly from startup through each turn and includes the gaps between Python calls. Neither experiment measures live navigation latency.

**Memory** comes from the worker's Linux `smaps_rollup` after startup, mount, and the final edit. Proportional set size (PSS) divides shared pages among their users. Resident set size (RSS) counts shared pages in full. The Node driver and other processes can share pages with the V8 worker. Both metrics cover the worker process, including runtime libraries. They measure snapshots and exclude Python, Rattle, and the driver. Peak usage and JavaScript heap sizes were not measured.

## Reproduction

The measurements used logical CPU 14 on a shared AMD Ryzen AI Max+ 395 running Linux 7.2.15, Python 3.14.10, Rattle `3237c149`, QuickJS 2026-06-04, and Node.js 26.13.1 with V8 14.6.202.34-node.40. Host load was high. Pinning the workers keeps them on one logical CPU without reserving it. Compare paired observations within this run.

Follow the [Rattle setup](../README.md#quick-start) and run these commands from the repository root on Linux. Select a logical CPU available to your process. The temporary directory must allow executable files, and the Node executable path must contain no whitespace.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/engine.test.cjs bench/frameworks/continuous.test.cjs bench/frameworks/engine-report.test.cjs
taskset -c 14 node bench/frameworks/engines.cjs
taskset -c 14 node bench/frameworks/continuous.cjs
node bench/frameworks/engine-report.cjs .work/engines.json .work/continuous.json > .work/engine-results.md
```

For a shorter live check, append `--smoke` to either driver command. Each writes a separate file with the suffix `-smoke.json` and one recorded round. The report generator requires all 21 rounds. The archived tables can be regenerated by passing `bench/frameworks/engines.json` and `bench/frameworks/continuous.json` to the report generator.
