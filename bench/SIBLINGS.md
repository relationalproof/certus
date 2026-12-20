# Sibling navigation and React placement

**A repeated walk over 1,024 siblings took 0.262 ms of QuickJS CPU, down from 1.528 ms.** Preact used 20.7% less median worker CPU for a move and insertion in one run and 17.6% less in a repeat. React spent most of that update searching its own Fiber tree. The search made zero bridge requests.

[Full results](frameworks/sibling-results.md) · [Walk samples](frameworks/siblings.json) · [Preact rebuild counts](frameworks/sibling-trace.json) · [First index](frameworks/sibling-first-cpu.json) · [Final index](frameworks/sibling-cpu.json) · [Repeat](frameworks/sibling-repeat.json) · [React placement](frameworks/placement.json)

## What changed in Certus

The [execution profile](EXECUTION.md) counted 2,051 reads of `nextSibling` in a Preact update. Each read used to search the parent's child array from the beginning. Walking the entire array this way took quadratic work.

The [DOM bootstrap](../js/dom.js) now keeps a private position on each node. A read applies pending moves to the cached list and checks that the current parent's array still holds that exact node at the saved position. The first and last positions are cheap to check directly. A miss in the interior rebuilds positions in one pass. With the parent and list cached, a valid position gives constant-time access in either direction. Alternating edits and interior misses can still cost a full scan per edit.

The [walk driver](frameworks/siblings.py) parses a list and loads its child array before the first walk. Each timed walk checks every node against an independent snapshot and verifies the end. The last walk follows a move of the last child to the front. The driver requires one request for the move, zero for navigation, and matching Rattle selector order afterward.

| Complete walk at 1,024 rows | Baseline CPU (ms) | Final CPU (ms) | Ratio |
| --- | ---: | ---: | ---: |
| First forward | 2.129 | 0.361 | 5.90× |
| Repeated forward | 1.528 | 0.262 | 5.83× |
| Reverse | 1.459 | 0.281 | 5.18× |
| Forward after move | 1.494 | 0.291 | 5.14× |

Each comparison favored the index in all 21 pairs at this size. The [cache tests](../tests/test_dom_cache.py) also compare both directions with Rattle after 192 seeded edits across two parents. Other cases cover text nodes, frozen wrappers, pending moves, removal, replacement, and rollback.

## Why the first index slowed mounts

The [first version](https://github.com/relationalproof/certus/commit/5bcf017) rebuilt positions on every miss. Preact mount CPU rose from 26.659 to 44.366 ms at 1,024 rows and regressed in all 21 pairs. A separate [counting run](frameworks/sibling-trace.cjs) recorded 2,049 rebuilds and 525,825 slot assignments. Each rebuild started with a lookup at the end of a list.

The [boundary checks](https://github.com/relationalproof/certus/commit/bb27901) reduced mount rebuilds to zero. The update and removal each needed one rebuild. The following two runs pair that version independently with the [original linear scan](https://github.com/relationalproof/certus/commit/a123366). Compare versions within each run because absolute CPU times varied substantially across runs.

| Preact operation | Baseline → final CPU (ms) | Faster pairs | Repeat baseline → final CPU (ms) | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Mount | 12.427 → 11.419 | 18/21 | 13.312 → 12.035 | 17/21 |
| Move last to first and insert second | 6.137 → 4.867 | 19/21 | 7.653 → 6.303 | 16/21 |
| Remove the moved row | 7.273 → 5.489 | 20/21 | 8.526 → 7.320 | 17/21 |

These are medians. **Tail latency remains uncertain.** Mount CPU p95 rose from 13.178 to 19.699 ms. This prompted the repeat, where it fell from 22.997 to 20.254 ms but update and removal p95 increased. Nearest-rank p95 is the second highest of only 21 observations.

Vue results were mixed. React's median CPU for the move and insertion rose from 24.995 to 25.167 ms and from 26.973 to 27.900 ms. The candidate was slower in 15 and 14 pairs, respectively. These runs leave open a small regression. No framework-specific code runs in the Certus DOM.

## Where React spends the time

The [placement probe](frameworks/placement.cjs) examines the production React DOM 18.3.1 bundle in memory after checking its SHA-256 digest. It instruments the function that searches for a stable host sibling during placement. It leaves the installed package and Certus runtime unchanged.

| React edit at 1,024 rows | Searches | Fiber sibling steps | Control CPU (ms) | Timed CPU (ms) | Search CPU (ms) | Search share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Last to first | 1,023 | 522,753 | 26.355 | 25.429 | 19.597 | 77.1% |
| First to last | 1 | 0 | 4.326 | 4.027 | 0.0007 | <0.1% |
| Move and insert | 1,024 | 523,776 | 25.149 | 25.681 | 19.843 | 76.6% |

On this flat keyed list, each search skips the later siblings that also need placement. With k searches, the count was k(k − 1)/2 at all three sizes. A separate counting session for each case tracked advances along Fiber sibling links and checked bridge traffic inside each search. All nine cases had zero requests inside the search. The whole move and insertion still issued 36 requests at 1,024 rows.

In the timing runs the inner loop had no counter. Each search had two thread CPU clock reads and a cleanup block. The control ran the original bundle in the same profiling worker. Both measured the synchronous update from just before `listBench.insert()` through its return. Search share is the median fraction of synchronous CPU in the instrumented trials. Probe overhead and run-to-run variation limit attribution, especially for a single short search. The share does not predict a speedup.

Optimizing DOM navigation cannot remove React's internal sibling steps. The [engine comparison](ENGINES.md) runs the same React rotations on QuickJS and Node V8 with the same DOM bootstrap and Rattle page host.

## Regression checks

The same runtime passed 205 Python tests and 85 Node.js tests. The proof checks rejected all 22 mutations. Certus matched Chromium on all 12 [framework scenarios](FRAMEWORKS.md), 12 [offline JavaScript scenarios](DYNAMIC.md), and 83 cached documents in the interaction replay. The replay disables site scripts, so these results cover the probe on saved markup. Live site behavior remains unmeasured here.

## Measurement and reproduction

The runs used Linux 7.2.15 on logical CPU 14 of an AMD Ryzen AI Max+ 395, Rattle `3237c149`, QuickJS 2026-06-04, Python 3.14.10, Node.js 26.13.1, Preact 10.26.4, Vue 3.5.13, and React and React DOM 18.3.1. CPU affinity does not reserve the core. The host was shared.

Each timing series discarded one warm-up round and recorded 21 rounds with alternating pair order and fresh sessions. The walk experiment used 105 pairs across five sizes. Two preliminary attempts with a zero clock delta were discarded in full. The driver rejects such runs. Each [framework run](frameworks/cache-cpu.cjs) used 126 trials. The React probe used 378 timed and control trials in addition to the nine counting sessions. The [framework checks](frameworks/scale.cjs) verify order, identity, and length outside the timers.

Walks and placement use the profiling worker's thread CPU clock. Framework comparisons use the standard worker and Linux scheduling statistics around the evaluation, including final flushing. Elapsed time covers the Node.js round trip to the adapter. The [tables](frameworks/sibling-results.md) keep the clocks and experiments separate.

Follow the [build instructions](../README.md#quick-start) on Linux. Run from the repository root with Git history available and replace 14 with an available logical CPU. The temporary worktree runs the first index with the same binaries and dependencies. The CPU driver overwrites `.work/cache-cpu.json` on each run.

```sh
./build.sh --js
./bazelw build //js:certus_profile
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
mkdir -p .work
git show a123366:js/dom.js > .work/sibling-before.js
git show 5bcf017:js/dom.js > .work/sibling-first.js
git worktree add --detach .work/sibling-first-tree 5bcf017
ln -s "$PWD/bazel-bin" .work/sibling-first-tree/bazel-bin
ln -s "$PWD/bench/frameworks/node_modules" .work/sibling-first-tree/bench/frameworks/node_modules
taskset -c 14 node .work/sibling-first-tree/bench/frameworks/cache-cpu.cjs "$PWD/.work/sibling-before.js"
cp .work/sibling-first-tree/.work/cache-cpu.json .work/sibling-first-cpu.json
unlink .work/sibling-first-tree/bench/frameworks/node_modules
unlink .work/sibling-first-tree/bazel-bin
git worktree remove .work/sibling-first-tree
node bench/frameworks/sibling-trace.cjs .work/sibling-first.js > .work/sibling-trace.json
python3 bench/frameworks/siblings.py --before .work/sibling-before.js --cpu 14
taskset -c 14 node bench/frameworks/cache-cpu.cjs .work/sibling-before.js
cp .work/cache-cpu.json .work/sibling-cpu.json
taskset -c 14 node bench/frameworks/placement.cjs
taskset -c 14 node bench/frameworks/cache-cpu.cjs .work/sibling-before.js
cp .work/cache-cpu.json .work/sibling-repeat.json
node bench/frameworks/sibling-report.cjs .work/siblings.json .work/sibling-first-cpu.json .work/sibling-cpu.json .work/sibling-trace.json .work/placement.json .work/sibling-repeat.json > .work/sibling-results.md
./bazelw build //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

The [report generator](frameworks/sibling-report.cjs) checks schedules, paired inputs, runtime hashes, traversal counts, bridge traffic, and timing bounds. Tests regenerate the archived tables and exercise small live workloads without speed thresholds.
