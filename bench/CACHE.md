# QuickJS child list updates

Moving 1,023 children to the end of a 1,024-row list took **1.591 ms** at the median, down from **3.194 ms**. All 21 pairs favored the new script. The reduction in a full React update was smaller. A follow-up measured 4.3% less median QuickJS CPU time for React's move and insertion. Elapsed time varied more across pairs.

[Median and p95 tables](frameworks/cache-results.md) · [QuickJS samples](frameworks/cache.json) · [Framework samples](frameworks/cache-scale.json)

## Results at 1,024 rows

All 945 framework trials passed their order and identity checks. The table shows the median time in milliseconds to move the last row to the front and insert a new second row. The last column counts pairs where the updated Certus script finished faster.

| Framework | Before | After | Chromium | Faster after |
| --- | ---: | ---: | ---: | ---: |
| Preact | 19.055 | 20.261 | 7.156 | 7/21 |
| Vue | 12.585 | 12.711 | 5.987 | 10/21 |
| React | 51.689 | 48.777 | 17.326 | 8/21 |

React's median fell 5.6%, but only eight pairs improved. The median of each distribution and the count of paired wins answer different questions. The first run also showed a slower Vue removal in 18 pairs, with a median increase from 7.280 to 8.401 ms. Preact and Vue used individual insertions for this update and did not use grouped appends. The comparisons provide no evidence of a broad framework speedup.

### Follow-up on one CPU

Because the first run gave mixed results, a [second comparison](frameworks/cache-cpu.cjs) repeated all three frameworks at 1,024 rows, without Chromium. It pinned the driver and its children to logical CPU 14. All 126 trials passed. The machine was under heavy load. Pinning limits migration but leaves other processes free to share that CPU.

The [adapter](frameworks/worker.py) sampled the first field of Linux `/proc/<pid>/schedstat` for the single-threaded QuickJS worker around each operation. This measures time scheduled on a CPU, including framework code and DOM work in the worker. Waiting for the CPU or a bridge response contributes to elapsed time. The Node.js timer also includes the adapter's measurement overhead.

| Operation | Clock | Before (ms) | After (ms) | Faster after |
| --- | --- | ---: | ---: | ---: |
| React move and insert | QuickJS CPU | 48.448 | 46.342 | 18/21 |
| React move and insert | Elapsed | 64.583 | 59.779 | 12/21 |
| Vue remove | QuickJS CPU | 6.510 | 6.821 | 8/21 |
| Vue remove | Elapsed | 8.492 | 8.375 | 9/21 |

The React CPU result was more consistent than elapsed time. Its elapsed p95 rose from 87.154 to 89.360 ms in this follow-up. Vue's removal showed a small CPU increase and a slightly lower elapsed median. Its earlier elapsed increase did not repeat. The remaining React CPU time includes rendering and reconciliation. These measurements do not attribute it to specific framework functions.

## What changed

The [native reorder benchmark](REORDER.md) measured the cost of moving sibling subtrees inside Rattle. The QuickJS worker still updated its cached child list once per call to `appendChild`. Moving the first child to the end repeatedly required shifting the rest of the array on every move.

The [worker](../js/dom.js) now tracks a consecutive run within the current append request, up to 32 children. It splices the run once and appends the removed nodes together. A gap, a repeated node, or an append from a different tree ends the run. If the run already occupies the end of the list, the final order is unchanged. The host still receives each handle in order and counts each connected write.

Reading the affected list through `childNodes`, `firstChild`, `lastChild`, or a sibling property applies pending cache edits before answering. This step can run without sending a bridge request. A host read or the end of the evaluation flushes both the local run and the pending appends. A same-parent move preserves the connectivity of the entire subtree, so the worker can retain cached `isConnected` values. Changing parents still invalidates connectivity. The [cache tests](../tests/test_dom_cache.py) check mid-run reads, snapshots, repeated handles, mixed appends, cache misses, and rollback.

## Isolated QuickJS measurements

The [Python driver](frameworks/cache.py) ran five cases for each size on logical CPU 14. Each case started a fresh session with a parsed list, one text child per item, and an initial child snapshot. Setup and verification were outside the timer. Timings include one Python evaluation round trip, including transaction setup and completion.

Three loops ran inside QuickJS without changing the host tree. They model the cost of individual parts of cache maintenance.

- The per-child loop located each item in an array, removed it with `splice`, and pushed it to the end.
- The map loop rewrote the parent link and allocated a new connectivity map per child.
- The grouped loop moved up to 32 consecutive items per splice. It knew the run lengths in advance.

At 1,024 rows, the median per-child loop took 1.486 ms, the map loop took 0.178 ms, and the grouped loop took 0.164 ms. Each measurement includes its own fixed overhead. These loops cannot be added together to estimate the cost of a complete operation.

The two live cases called `appendChild` on the first N − 1 children, leaving the original last child first. They used the same Rattle host and QuickJS binary with either the old or new DOM script. Each sample had to report N − 1 connected writes. The driver then checked order and identity against the original references using both the cached child list and a fresh host query.

For 1,024 rows, the live median fell from **3.194 to 1.591 ms** and p95 fell from 5.003 to 2.632 ms. The new worker was faster in every pair at 512 and 1,024 rows. At 128 rows the median improved but p95 rose from 0.503 to 1.006 ms.

## Framework comparison

The [scale driver](frameworks/scale.cjs) loaded the [same production bundles and keyed list](frameworks/list.cjs) on a fresh offline page for each trial. It measured separate round trips for mounting the list, moving the last item to the front and inserting a new second item, then removing the moved item. Each evaluation kept the 128-request limit. The driver verified order, labels, and surviving object identity outside the timer. As in the [earlier replay](MUTATIONS.md), it walked the 1,025-row intermediate list one element at a time. Timings exclude startup, bundle loading, setup, validation, live network activity, and paint waits.

Within each comparison the two Certus versions differed only in the DOM script supplied to the worker. The untimed [bridge counts](frameworks/scale-replay-calls.json) matched the previous run across all 45 operations. The framework comparison includes rendering and reconciliation, which the isolated loops and live DOM moves omit.

## Sampling and environment

All three experiments ran one warm-up round and 21 measured rounds per size. Each pair alternated which script ran first. The Python driver rotated the three isolated loops before each pair. The framework driver rotated list sizes and frameworks, then ran Chromium after the Certus pair. The report includes every measured trial. The nearest-rank p95 is the twentieth sorted observation.

The [baseline script](https://github.com/relationalproof/certus/blob/b75fe43/js/dom.js) and [updated script](https://github.com/relationalproof/certus/blob/c2b5145/js/dom.js) ran on Linux 7.2.15 with an AMD Ryzen AI Max+ 395. The framework driver had access to logical CPUs 0–31. The toolchain used Rattle at `3237c149`, Node.js 26.13.1, Python 3.14.10, Playwright 1.58.2, Chromium 145.0.7632.6, Preact 10.26.4, Vue 3.5.13, React 18.3.1, and React DOM 18.3.1.

## Reproduce

Follow the [Rattle setup](../README.md#quick-start) and [framework setup](FRAMEWORKS.md#reproduce-the-comparison). Choose an available logical CPU for the Python driver and the pinned follow-up. The follow-up needs Linux task scheduling statistics. Run from the repository root.

```sh
./build.sh --js
mkdir -p .work
git show b75fe43:js/dom.js > .work/dom-before.js
python3 bench/frameworks/cache.py --before .work/dom-before.js --cpu 14
node bench/frameworks/scale-calls.cjs --edits > .work/cache-calls.json
cmp .work/cache-calls.json bench/frameworks/scale-replay-calls.json
node bench/frameworks/scale.cjs --dom .work/dom-before.js
taskset -c 14 node bench/frameworks/cache-cpu.cjs .work/dom-before.js
node bench/frameworks/cache-report.cjs .work/cache.json .work/cache-scale.json .work/cache-cpu.json > .work/cache-results.md
./bazelw build //js:certus_profile //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

The [report generator](frameworks/cache-report.cjs) checks matching DOM script digests, the paired schedule, and successful timings for every operation. CI regenerates the tables and runs correctness checks without timing thresholds.
