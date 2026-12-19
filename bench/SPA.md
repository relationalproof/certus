# React inbox benchmark

**QuickJS had the lowest median time for the complete inbox workflow at both dataset sizes.** With 4,800 tickets it finished first in 20 of 21 rounds. Chromium was faster on several later interactions, including returning to the edited page and clearing the search.

[Detailed results](frameworks/spa-results.md) · [Raw sessions](frameworks/spa.json) · [Measured revision](https://github.com/relationalproof/certus/commit/96d5c12)

The [concurrency experiment](CONCURRENCY.md) runs the larger inbox in batches of 1, 4, 8, 16, and 32 independent sessions. Its clock includes validation and the wait for all pages to become ready.

## Results

The table shows median elapsed milliseconds, except for the final memory snapshots in MiB. Each run starts a fresh process tree and hydrates the same server-rendered inbox. Each page displays up to eight rows.

| Tickets | Metric | Certus QuickJS | Certus Node V8 | Chromium |
| ---: | --- | ---: | ---: | ---: |
| 240 | Start through hydration | 136.328 | 164.406 | 263.618 |
| 240 | Eleven interactions | 20.342 | 33.608 | 43.923 |
| 240 | Full session | 156.443 | 196.323 | 308.166 |
| 240 | Final process tree PSS | 19.635 | 49.455 | 187.146 |
| 4,800 | Start through hydration | 138.985 | 172.562 | 274.791 |
| 4,800 | Eleven interactions | 33.332 | 42.363 | 53.135 |
| 4,800 | Full session | 174.209 | 221.506 | 329.318 |
| 4,800 | Final process tree PSS | 20.671 | 54.785 | 193.783 |

At 4,800 tickets, QuickJS completed the first search in 3.537 ms, Node V8 in 9.838 ms, and Chromium in 9.786 ms. On the return to the edited page, Chromium took 2.174 ms, Node V8 took 3.256 ms, and QuickJS took 3.831 ms. The fixed action order means later steps may benefit from earlier work.

The [rotation experiment](ENGINES.md) found that Node V8 recovered its higher startup cost during repeated moves of 1,024 mounted rows. Here the application searches a larger in-memory collection but renders only eight tickets per page. It performs no comparable large reorder. The results support keeping QuickJS as the default for short, paginated sessions. The [Node V8 worker](frameworks/v8-worker.cjs) remains a trusted offline experiment.

## What the application does

The [fixture](frameworks/spa.cjs) uses React and React DOM 18.3.1. The driver renders the component to HTML on the server side before timing. Clients use the production UMD bundles and construct their ticket collections locally. Each session runs the following sequence.

1. Hydrate the existing controls and rows. Search for `INvoice` and filter to open tickets.
2. Go to page two and star ticket 52. The separate Certus traces recorded one connected write for the star.
3. Submit an empty note and check the validation message. Enter a note with surrounding spaces and a Unicode check mark. Submit it and check the trimmed text, confirmation, and cleared input.
4. Go back one page and return. The star and saved note must still be present.
5. Search for a missing term, check the empty list, then clear the search. The open-ticket filter must persist.

All **126 measured sessions passed 1,512 state checks**. Each observation compares the visible ticket labels and order, count, page, filter, input values, and status with independently specified expectations. The driver also checks original controls and the identity of every row visible in adjacent states, including the initial server-rendered rows. It rejects uncanceled form submissions and React hydration recovery. The [tests](frameworks/spa.test.cjs) include a replacement row with identical text to verify that the identity check detects it.

### Compatibility fix

On [the previous revision](https://github.com/relationalproof/certus/commit/bb07035), both empty inputs returned `undefined` after hydration. Chromium returned empty strings. The [input fix](https://github.com/relationalproof/certus/commit/cdab026) initializes a text input's live value from decoded markup and keeps script edits in the page heap. The original attribute remains unchanged. The [regression tests](../tests/test_input_value.py) cover empty and populated inputs, script edits, retired nodes, and rollback. The shared accessor does not distinguish control types in property-existence tests. See the [DOM limits](../js/README.md#dom-api-and-consistency).

## What the clocks include

The [driver](frameworks/spa-bench.cjs) uses the same monotonic Node.js clock for all three implementations. Cold startup includes launching the Python adapter, Rattle page and JS worker or launching Chromium and creating a page, loading the supplied HTML, and receiving the first result. Preparation includes building the ticket data and saving references to the original elements. The hydration phase measures the synchronous React attachment separately.

Subsequent evaluations include the driver round trip, event dispatch, and synchronous rendering. The application wraps its updates in `ReactDOM.flushSync`. Controls use scripted clicks and synthetic input and submit events. Each field is filled in one action. The validation message comes from application code. The benchmark excludes native keyboard input, native form submission, network access, and server response time. It has no paint or layout completion barrier. Chromium and Certus perform different amounts of browser work. The measurements describe these offline automation paths.

Each session total sums its timed phases before computing the median and nearest-rank p95. A second evaluation of `1` gives a reference for transport overhead. Totals exclude this no-op, state checks, memory sampling, and shutdown. Checks between actions can affect caches and compilation. The final proportional set size (PSS) sums Linux `smaps_rollup` values for the engine's whole process tree, including the Certus Python adapter and Rattle page. It excludes the shared driver and gives a single snapshot after the last check.

Separate untimed runs checked both Certus workers and both sizes. They produced the same bridge counts. Hydration took 75 requests and zero connected writes. Each page change took 28 requests and 17 writes. The larger collection increased JavaScript work without increasing bridge traffic. The 128-request limit remained in effect.

## Reproduction

The run used a shared AMD Ryzen AI Max+ 395 on Linux 7.2.15 with logical CPU 14, Rattle `3237c149`, QuickJS 2026-06-04, Python 3.14.10, Node.js 26.13.1 with V8 14.6.202.34-node.40, Playwright 1.58.2, and Chromium 145.0.7632.6. Host load was high. Timing dispersion was substantial, especially during startup. The [tables](frameworks/spa-results.md) include p95 and counts of the lowest value in each round.

One round was discarded for warm-up. Across 21 recorded rounds, each engine occupied each position seven times per size, and the dataset order alternated. Follow the [Rattle setup](../README.md#quick-start) and the [Node worker requirements](ENGINES.md#reproduction). Select a logical CPU available to your process.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
bench/frameworks/node_modules/.bin/playwright install chromium
node --test bench/frameworks/spa*.test.cjs
taskset -c 14 node bench/frameworks/spa-bench.cjs
node bench/frameworks/spa-report.cjs .work/spa.json > .work/spa-results.md
```

Append `--smoke` to the driver command for one warm-up and one recorded round in `.work/spa-smoke.json`. The [report generator](frameworks/spa-report.cjs) requires full schedules, matching fixture and observation digests, valid timings, memory samples, and consistent bridge counts. The archived tables can be regenerated from `bench/frameworks/spa.json`.
