# DOM append performance and list scaling

See the [subsequent batch protocol benchmark](MUTATIONS.md) for completed edits at all five sizes.

Building an adjacent 1,024-row list directly in the Rattle arena took **0.156 ms** at the median, down from **33.061 ms**. The ratio of medians was 212.20× for this specific operation. End-to-end framework mounts showed smaller changes. The same request limit still stopped both Certus builds on larger lists.

[Full results and p95](frameworks/scale-results.md) · [Arena samples](append-results.json) · [Framework samples](frameworks/scale.json) · [Request trace](frameworks/scale-calls.json)

## Application results

The benchmark recorded 945 independent page trials across two Certus builds and Chromium. All three engines completed the following cases. Times are median milliseconds to mount one list. The last column counts paired rounds where the optimized Certus build finished the mount sooner than the baseline.

| Framework | Rows | Certus before | Certus after | Chromium | Faster after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preact | 64 | 4.138 | 4.023 | 2.377 | 10/21 |
| Preact | 128 | 8.097 | 7.488 | 2.867 | 13/21 |
| Vue | 64 | 3.899 | 3.342 | 2.406 | 16/21 |
| Vue | 128 | 6.991 | 5.643 | 2.612 | 15/21 |
| React | 64 | 7.226 | 6.173 | 5.200 | 18/21 |

For 128 rows, the median fell 7.5% in Preact and 19.3% in Vue. For Preact at 64 rows, the optimized build was faster in fewer than half the pairs despite the slightly lower median. Several baseline trials had unusually high latency, including a Vue mount above 400 ms. All samples remain in the report. The machine was available to other processes, and the cause of those stalls is unknown. Treat the tail estimates with caution.

## What stopped larger lists

Chromium completed all five sizes. Both Certus builds completed 105 of 315 trials each, with identical outcomes on every size. All 210 remaining trials per build stopped at the 129th bridge request during the mount. The driver attempted every size even after an earlier failure. The largest completed size in this sample is a lower bound on capacity.

| Framework | 64 | 128 | 256 | 512 | 1,024 |
| --- | --- | --- | --- | --- | --- |
| Preact | Pass | Pass | Budget | Budget | Budget |
| Vue | Pass | Pass | Budget | Budget | Budget |
| React | Pass | Budget | Budget | Budget | Budget |

Preact and Vue each used 66 requests to mount 128 rows. At 256 rows, the trace recorded 128 construction batches and one individual append attempt. React's 128-row run reached 43 construction batches, 44 individual appends, and 42 text assignments before it stopped. These counts include the rejected request. They cannot tell us the total work required for a successful mount.

The fast path reduces the cost of processing an append inside Rattle. The number of cross-process requests is still the limiting factor in these larger workloads. React's separate text assignments and appends are candidates for further batching. Any extension needs to preserve the per-turn resource bounds, handle identity, and rollback behavior.

## How adjacent appends work

Certus stores nodes in preorder. A connected prefix represents the document and the remaining nodes form detached trees. The [editor](../parse/src/dom.rt) can attach a detached root in place when it immediately follows the target's last descendant. It checks this by walking up from the node just before the child. If the walk reaches the target, only the root's parent index needs to change. For a connected target the child must also start exactly at the visible boundary. Only that subtree becomes visible.

A handle lookup first checks whether the original slot still contains that handle. If the check fails, the editor scans the handle table. At this revision, moving existing children, inserting before a sibling, replacing or removing a subtree, and appending across intervening trees used the general reorder path. A [later optimization](REORDER.md) moves consecutive subtrees together. The usual cycle and parent checks apply before the fast path. [Integration tests](../tests/test_dom_edits.py) cover descendant links, intervening nodes, private roots, and rollback. Rattle checks the build and the existing contracts. Equivalence of the two relocation paths has no separate formal proof.

## Measurement boundaries

Both runs used an AMD Ryzen AI Max+ 395 on Linux x86-64 on December 19, 2026. The baseline [9600510](https://github.com/relationalproof/certus/commit/9600510) includes the new timing command. The optimized [7e07c70](https://github.com/relationalproof/certus/commit/7e07c70) adds the adjacency check and direct handle lookup. The two changes are measured together. The [framework driver](https://github.com/relationalproof/certus/commit/892cd7c) ran both verified executables with the same Python and QuickJS code.

### Direct arena construction

The [paired driver](append.py) pinned both builds to logical CPU 14. Each size had one warm-up pair and 21 measured pairs. The first build in each pair alternated by round. Each invocation started a new process. The [internal timer](../parse/src/main.rt) began after parsing a single `main` element and initializing the handle table. It covered creating a detached `ul`, creating one `li` and one text node per row, resolving handles, attaching the text and row, and finally publishing the list. After timing, each invocation checked the visible count, handles, node kinds, parent indexes, and text.

This workload keeps every append adjacent. It excludes process startup, interprocess communication, framework rendering, and DOM transaction setup. It measures one favorable construction order. The speedup cannot be applied to arbitrary edits or an entire application.

### Framework lists

For each of 64, 128, 256, 512, and 1,024 rows, the [driver](frameworks/scale.cjs) loaded one production framework on a fresh offline page. It used Preact 10.26.4, Vue 3.5.13, and React with React DOM 18.3.1. The [keyed list](frameworks/list.cjs) mounted numbered rows, moved the last row to the front and inserted a new second row, then removed the moved row. Each operation ran in one evaluation. Validation read the labels in groups of 64 and checked surviving object identities in separate untimed evaluations.

One warm-up round preceded 21 measured rounds. Within each round the driver rotated sizes and frameworks, alternated the two Certus builds for each workload, and ran Chromium after each pair. The common Node.js driver measured evaluation round trips. Browser startup, bundle loading, application setup, and validation fall outside the timers. This benchmark starts directly with the list. The [earlier performance benchmark](FRAMEWORK-PERFORMANCE.md) ran a counter and smaller lists on the same page first, so use the paired results here to compare builds.

The 128-request limit applies to each evaluation. In these two builds a construction batch could contain up to eight steps. A failed mount resets QuickJS and stops updates for that page. Every larger size gets its own independent attempt. Failed operations receive no duration. Other runtime errors or incorrect observations stop the benchmark. A separate [untimed trace](frameworks/scale-calls.cjs) counts requests, including the first rejected request.

## Reproduce

Use the original worker and bridge for both builds. The newer batch protocol requires a newer host. Run `git worktree add --detach ../certus-append-original 45c9333`, then `cd ../certus-append-original`. Follow the [Rattle setup](../README.md#quick-start) and [framework setup](FRAMEWORKS.md#reproduce-the-comparison) first. Use a separate checkout for the baseline alongside the same Rattle checkout. Run from the root of the optimized checkout. Choose a logical CPU available to the current process.

```sh
git worktree add --detach ../certus-append-base 9600510
(cd ../certus-append-base && ./build.sh --js)
./build.sh --js
before=../certus-append-base/bazel-bin/parse/certus_html
python3 bench/append.py --before "$before" --cpu 14
node bench/frameworks/scale.cjs "$before" --smoke
node bench/frameworks/scale.cjs "$before"
node bench/frameworks/scale-calls.cjs > .work/scale-calls.json
node bench/frameworks/scale-report.cjs .work/append.json .work/scale.json .work/scale-calls.json > .work/scale-results.md
./bazelw build //js:certus_startup //js:certus_batch_trace
node --test bench/frameworks/*.test.cjs
```

The smoke run writes `.work/scale-smoke.json`. The report generator checks binary digests against the paired arena run, validates the trial schedule and failure records, and computes medians and nearest-rank p95 values. CI checks the archived data and runs smaller live regressions without a timing threshold.
