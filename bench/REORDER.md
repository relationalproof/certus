# Moving consecutive subtrees in a batch

For a 1,024-row React list, the median mount time fell **44.7%** and the median move and insertion time fell **23.3%**. Both operations finished faster in all 21 pairs. All 945 framework trials completed and passed the DOM checks.

[Paired results and p95](frameworks/reorder-results.md) · [Native samples](frameworks/reorder-native.json) · [Framework samples](frameworks/reorder-scale.json)

## Results at 1,024 rows

The isolated native move took **147.497 µs** at the median, down from **24,123.586 µs**. This ratio of 163.55× applies only to the repeated sibling moves. The two experiments use different process settings and timers, so subtracting their results would give a misleading estimate of JavaScript time.

The following times are medians in milliseconds for complete React evaluations. Each pair compares the two Certus builds in the same round.

| Operation | Before | After | Chromium | Faster after |
| --- | ---: | ---: | ---: | ---: |
| Mount | 36.755 | 20.334 | 5.427 | 21/21 |
| Move and insert | 48.552 | 37.236 | 5.918 | 21/21 |
| Remove | 5.436 | 5.663 | 1.647 | 9/21 |

React's move and insertion went from 8.20× to 6.29× the Chromium median in this run. Its p95 dropped from 63.292 to 47.575 ms. Both engines had different absolute timings in the [previous experiment](MUTATIONS.md). Use the paired results above to estimate the effect of changing the host.

The [untimed request counts](frameworks/scale-replay-calls.json) matched the earlier replay exactly for all 45 operations. Preact and Vue issued no grouped appends, so they did not exercise either new path. Their results varied. Preact mount and removal medians rose from 21.036 to 22.568 ms and from 11.347 to 13.043 ms. Both were slower in 15 of 21 pairs. Vue mount and removal medians went from 16.790 to 15.680 ms and from 4.671 to 4.656 ms. These measurements alone cannot identify the cause of the variation.

The [subsequent QuickJS benchmark](CACHE.md) keeps the optimized native host fixed and changes how the worker updates its cached child list.

## Why measure these moves?

The [earlier replay](MUTATIONS.md) showed that React used 32 grouped appends when moving and inserting into a list of 1,024 rows. The JavaScript worker already sent up to 32 child handles in one request. The Rattle host still resolved the handles and rebuilt the node and handle tables for each individual sibling move.

The new [host implementation](../parse/src/dom.rt) checks that the requested handles match consecutive sibling subtrees in their existing order. Preorder storage puts each subtree in a contiguous range. Moving a run to the end exchanges that range with the remaining siblings and their descendants. The editor adjusts parent indexes inside those two ranges, then rotates both the node table and the handle table in place.

The same operation can attach consecutive detached roots to a later detached root. Requiring the destination to be a root keeps references from outside the affected ranges unchanged. Only the moved roots get a new parent. The document still cannot see those nodes until a later edit connects them.

The editor checks the entire group before changing the tables. Gaps, repeated handles, and other unsupported arrangements use the original sequential path. The script transaction still covers every edit. Connected writes count once per child, including when the requested run is already at the end. The [differential tests](../tests/test_dom_reorder.py) compare nested moves with individual appends, check which nodes are visible, and verify rollback after a later invalid edit. Rattle checks the build and its existing contracts. Equivalence to sequential edits is tested empirically.

## Method

Both experiments used the same pair of Rattle executables. The [baseline](https://github.com/relationalproof/certus/commit/c133a25) includes the timer and the original per-child loop. The [optimized build](https://github.com/relationalproof/certus/commit/916e1c5) adds both range operations. The [report generator](frameworks/reorder-report.cjs) checks that the binary digests and schedules agree. Each size had one warm-up and 21 measured pairs with alternating build order. The tables retain all measurements and report medians and nearest-rank p95 values. With 21 samples the p95 is the twentieth sorted observation.

### Native sibling moves

The [driver](append.py) pinned both builds to logical CPU 14. Each fresh process parsed a list with one text child per row and one additional row at the end. The [internal timer](../parse/src/main.rt) measured the same append loop as the session, moving the first N − 1 siblings to the end in groups of up to 32. This leaves the old last row first, followed by the additional row, then the other rows in order. The executable checked every element and text handle, parent index, node kind, visible count, and connected write count after timing.

This isolates the repeated sibling moves. It excludes creating the extra row, parsing, process startup, transaction backup, JavaScript execution, and communication. The native samples do not measure initial mounting or arbitrary permutations.

### Framework operations

The [framework driver](frameworks/scale.cjs) used the same [keyed list](frameworks/list.cjs), worker, and production bundles as the earlier replay. It rotated framework and size order each round and ran Chromium after each Certus pair. Each trial started on a fresh offline page. The driver timed separate evaluation round trips for mount, move and insert, and removal. Each evaluation retained the 128-request budget. Startup, bundle loading, setup, and validation were outside the timers.

After each edit the driver checked row order, labels, and the identity of surviving objects. It traversed the 1,025-row intermediate list one element at a time to stay within the selector limit. The comparison covers observable DOM changes through each automation interface. It excludes network activity, layout, and paint waits.

The machine ran Linux 7.2.15 on an AMD Ryzen AI Max+ 395, with logical CPUs 0–31 available to the framework driver. The toolchain used Rattle at `3237c149`, Node.js 26.13.1, Python 3.14.10, Playwright 1.58.2, and Chromium 145.0.7632.6. The local production bundles were Preact 10.26.4, Vue 3.5.13, React 18.3.1, and React DOM 18.3.1.

## Reproduce

Follow the [Rattle setup](../README.md#quick-start) and [framework setup](FRAMEWORKS.md#reproduce-the-comparison). Use a logical CPU available to your process. Run from the repository root with the baseline checkout next to the same Rattle checkout.

```sh
git worktree add --detach ../certus-reorder-base c133a25
(cd ../certus-reorder-base && ./build.sh --js)
./build.sh --js
before=../certus-reorder-base/bazel-bin/parse/certus_html
python3 bench/append.py --operation reorder --before "$before" --cpu 14
node bench/frameworks/scale-calls.cjs --edits > .work/reorder-calls.json
cmp .work/reorder-calls.json bench/frameworks/scale-replay-calls.json
node bench/frameworks/scale.cjs "$before"
node bench/frameworks/reorder-report.cjs .work/reorder.json .work/scale.json > .work/reorder-results.md
./bazelw build //js:certus_profile //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

CI reproduces the published tables from the samples and runs the live correctness tests without a timing threshold.
