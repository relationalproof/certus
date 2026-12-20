# Batched DOM edits at 1,024 rows

Preact, Vue, and React completed **315 of 315** Certus trials across five list sizes. Each trial checked the initial mount, a move combined with an insertion, and a removal. Chromium also completed 315 of 315. At 1,024 rows, Chromium had lower median times for all nine framework operations.

[All medians and p95 values](frameworks/mutation-results.md) · [Raw trials](frameworks/scale-replay.json) · [Request counts](frameworks/scale-replay-calls.json)

## Median time at 1,024 rows

All times are in milliseconds. Each operation used one evaluation with its own request budget.

| Framework | Engine | Mount | Move and insert | Remove |
| --- | --- | ---: | ---: | ---: |
| Preact | Certus | 39.729 | 20.659 | 20.134 |
| Preact | Chromium | 10.182 | 11.388 | 5.483 |
| Vue | Certus | 30.328 | 13.408 | 7.532 |
| Vue | Chromium | 10.846 | 7.336 | 3.624 |
| React | Certus | 55.597 | 73.114 | 9.556 |
| React | Chromium | 15.460 | 17.835 | 4.683 |

The result depends on list size. At 64 rows, Certus had lower medians for all nine operations in this run. At 1,024 rows, the largest absolute difference was the React move and insertion. Its Certus median grew from 21.988 ms at 512 rows to 73.114 ms at 1,024. The corresponding p95 values were 26.738 and 83.898 ms.

## What changed

The optimized build in the [previous append benchmark](APPEND.md) completed 105 of 315 Certus trials. It reached 128 rows for Preact and Vue and 64 for React. The other mounts stopped at the 129th request. The two runs used the same production bundles, list program, and sizes. They were recorded separately, so the comparison establishes which workloads finished. It does not provide paired timing estimates.

The [new protocol](../js/README.md#dom-caching-and-construction-batches) still allows **128 bridge requests per evaluation**. Each request can do more work. A construction frame can now create up to 32 element and text pairs and attach them in order. A separate request can append up to 32 existing nodes to one parent. Both share the page transaction. An invalid tree edit late in a group rolls back earlier writes in the turn. The [protocol tests](../tests/test_dom_batch.py) exercise full frames, invalid references, and rollback.

A separate [untimed run](frameworks/scale-calls.cjs) counted bridge requests at 1,024 rows.

| Framework | Mount | Move and insert | Remove |
| --- | ---: | ---: | ---: |
| Preact | 43 | 3 | 1 |
| Vue | 43 | 3 | 1 |
| React | 78 | 36 | 3 |

Preact and Vue each used 42 construction requests and one append to mount. React used 41 construction requests and 32 grouped appends among its 78 mount requests. Its move and insertion also used 32 grouped appends. At this revision the [host](https://github.com/relationalproof/certus/blob/ffa8dce/parse/src/session.rt) resolved handles and relocated each child individually. The [subsequent paired benchmark](REORDER.md) isolates those moves and compares two host implementations. The trace counts requests and does not measure time inside the host.

## Method

The [driver](frameworks/scale.cjs) created a fresh offline page for each engine, framework, and size. It rotated the five sizes (64, 128, 256, 512, and 1,024) and three frameworks across rounds. Each Certus trial ran before its Chromium counterpart. One warm-up round preceded 21 measured rounds. The report retains all measured trials. With 21 samples per group, the nearest-rank p95 is the twentieth sorted value and can vary with system load.

The [list program](frameworks/list.cjs) mounted numbered rows, moved the last row to the front and inserted a new second row, then removed the moved row. The Node.js driver timed each evaluation round trip, including framework execution and bridge traffic. Startup, bundle loading, setup, and verification were outside the timer. The benchmark does not wait for layout or paint or run scripts from live websites.

After each operation, the driver checked the exact label sequence and the JavaScript identity of surviving rows. Normally it selected the rows and read them in groups of 64. The largest insertion produced 1,025 rows, exceeding the 1,024-result selector limit. In both engines the verifier walked the list using `firstElementChild` and `nextElementSibling` in groups of 32. It checked each element's tag, text, and identity and required the walk to end exactly after the final row. Certus reads these two properties from the Rattle tree. The selector and child snapshot limits stayed at 1,024.

The [recorded revision](https://github.com/relationalproof/certus/commit/ffa8dce) ran on an AMD Ryzen AI Max+ 395 with Linux 7.2.15, CPUs 0–31 available, Node.js 26.13.1, Python 3.14.10, Playwright 1.58.2, and Chromium 145.0.7632.6. The bundles were Preact 10.26.4, Vue 3.5.13, React 18.3.1, and React DOM 18.3.1. The raw data labels the current Certus build `after` for consistency with the previous schedule. Replay omits the old executable because it cannot process the new frames.

## Reproduce

Follow the [Rattle setup](../README.md#quick-start) and run these commands from the repository root on Linux.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
bench/frameworks/node_modules/.bin/playwright install chromium
node bench/frameworks/scale.cjs --replay --smoke
node bench/frameworks/scale.cjs --replay
node bench/frameworks/scale-calls.cjs --edits > .work/scale-replay-calls.json
node bench/frameworks/mutation-report.cjs .work/scale-replay.json .work/scale-replay-calls.json > .work/mutation-results.md
./bazelw build //js:certus_profile //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

The smoke run writes a separate file after one measured round. The [report generator](frameworks/mutation-report.cjs) requires a complete 21-round schedule, three positive timings per trial, and a matching set of untimed operations within budget. CI reproduces the published tables and runs live 1,024-row Certus edits without a timing threshold.
