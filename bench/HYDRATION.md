# Reading small subtrees during React hydration

**Median hydration time fell from 5.897 to 4.038 ms** in the offline React inbox on one logical CPU. The new version finished hydration sooner in 35 of 40 pairs. It made 20 synchronous bridge requests during hydration, down from 74. All 54 saved requests came from application code.

[Generated results](frameworks/hydration-results.md) · [Raw traces and pairs](frameworks/hydration.json) · [Previous sibling edit comparison](EDITS.md)

| Measurement | Before | After | Change |
| --- | ---: | ---: | ---: |
| Requests during hydration | 74 | 20 | −73.0% |
| Application requests | 167 | 113 | −32.3% |
| All requests including checks | 284 | 230 | −19.0% |
| Median hydration time | 5.897 ms | 4.038 ms | −31.5% |
| Median hydration CPU | 5.798 ms | 3.920 ms | −32.4% |
| Median full job CPU | 70.662 ms | 70.441 ms | −0.3% |

Python showed the largest reduction in CPU during hydration, with savings in every pair. The median paired saving across all three processes was 2.014 ms during hydration. The change was less clear across the entire job. Total CPU fell in 26 of 40 pairs, with a median paired saving of 1.934 ms. The table compares the two independent medians, which can differ from the median of pairwise changes.

## What changed

The [inbox](SPA.md) renders eight rows from 4,800 tickets. During hydration React walks markup already in the page. Previously that turn asked for 29 tag names and 28 child lists. The first child read on the app root now supplies the complete subtree. React still asks for the root and body tags. A second child read later in the job brings the application total to two `child-tree` requests and two `tag` requests.

[Rattle](../parse/src/dom.rt) returns at most 64 descendants in preorder. Each row contains a stable handle, a parent position, and an ASCII tag name of up to 128 bytes. Text has a zero-length tag. [Python](../transport/javascript.py) checks handles, lengths, and preorder ancestry before [QuickJS](../js/dom.js) updates the page-local cache. Larger trees and unsupported names use the direct-child format in the same reply. This avoids an extra round trip on fallback. The [protocol tests](../tests/test_child_tree.py) and [cache tests](../tests/test_dom_cache.py) exercise the limits, node identity, detached trees, moves, rollback, and stale handles.

## What the benchmark verifies

The [driver](frameworks/hydration.cjs) records two untimed traces per version. The comparison removes exactly 27 adjacent pairs of tag and child-list requests in the original hydration turn and maps the two remaining child reads to the new request name. All other operations, arguments, turn boundaries, write counts, node counts, epochs, and click budgets must match. Across the 29 JavaScript evaluations both versions produced 93 writes and ended at epoch 12 with a budget of 32.

The timed comparison changes only the DOM bootstrap. Both versions use the same Rattle executable, Python adapter, and ordinary QuickJS binary. After one warm-up per version, the driver alternates which version runs first across 40 pairs on logical CPU 14. Each job runs all twelve state checks and both isolation probes in a fresh session.

The [worker](frameworks/hydration_worker.py) measures elapsed time around the `hydrate()` evaluation in Python. It samples CPU clocks for Python, QuickJS, and Rattle. Wall time includes the clock reads, transactions, scheduling waits, and communication with both children. The next state check is outside this interval. The full-job measurement uses Python process CPU and the CPU of its reaped children. Both exclude the Node.js driver. The offline test excludes navigation, network, layout, and paint. Its timings cannot predict concurrent throughput or performance on pages with large subtrees.

## Reproduce

From the repository root on Linux, choose a logical CPU available on your machine.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
mkdir -p .work
git show 70c05da:js/dom.js >.work/profile-grouped.js
taskset -c 14 node bench/frameworks/hydration.cjs .work/profile-grouped.js
node bench/frameworks/hydration.cjs --report .work/hydration.json
```
