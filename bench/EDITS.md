# Batching sibling edits in the React inbox

**Certus sent 80 list edits in seven requests.** Application traffic fell from 240 to 167 synchronous requests per job (30.4%). Including all twelve inbox checks and the two isolation probes, traffic fell from 357 to 284 requests (20.4%). The [previous change](BRIDGE.md) mainly reduced traffic from the checks. Here all 73 saved requests came from the application.

[Per-turn operations and timings](frameworks/edits-results.md) · [Ordered traces and load samples](frameworks/edits.json) · [CPU pairs](frameworks/edits-cpu.json)

## What changed

The [React inbox](SPA.md) renders eight visible rows out of 4,800 tickets. Search, filtering, and pagination remove old rows and append new ones to the same list. In one page change React removed eight rows and appended eight. Previously these crossed the bridge individually. Now the worker sends one `edit-many` request for all sixteen. The page summary still changes separately, so Rattle records seventeen connected writes in that turn.

| List update | Individual child operations | New requests |
| --- | ---: | ---: |
| Search | 6 removes, 6 appends | 1 |
| Filter | 2 removes, 2 appends | 1 |
| Next, previous, and return | 8 removes, 8 appends each | 3 |
| Empty search | 8 removes | 1 |
| Clear search | 8 appends | 1 |

Six requests use the new removal prefix. Clearing the search uses the existing append-only request. The ten earlier append groups for detached construction remain in both versions. Each application still makes 29 tag and 29 child-list requests.

The [worker](../js/dom.js) queues removals only when the cached parent matches. It can queue appends of independent roots when the parent chain is known. Possible cycles and missing links take the synchronous path. Groups contain up to 32 child operations on one parent, with removals first. A host read, a new parent, a full batch, or a removal after an append ends the group. JavaScript can read its updated sibling links before the group reaches the host.

The [Rattle session](../parse/src/session.rt) resolves handles again after every removal and applies the existing [tree checks](../parse/src/dom.rt). It then processes any appends. A failure aborts the transaction. The [native comparison](../tests/test_dom_edit_groups.py) checks attached and detached trees against individual commands. The [cache tests](../tests/test_dom_cache.py) cover ordering, rollback, and stale click rejection without spending budget.

## What the comparison checks

The [driver](frameworks/bridge.cjs) captures two untimed traces per version. It expands grouped edits into individual commands, then checks the sequence and arguments of **every** request, along with each turn's write count, node count, epoch, and budget. All 29 evaluations matched. Each version recorded 93 writes, including the job marker, and ended at epoch 12 with 32 clicks remaining. The [report](frameworks/bridge-report.cjs) repeats the comparison from the published traces.

The timed runs use the ordinary QuickJS worker without trace collection. Both versions use the same updated Rattle executable and Python adapter. Only the DOM bootstrap changes. The offline workload excludes network requests, layout, and paint.

## Performance

The 24 [closed-loop runs](SUSTAINED.md) completed 12,139 timed jobs with 145,668 successful inbox checks. Each run warmed every worker with a verified job. The driver admitted work until both five seconds and 96 admissions had passed. It included the final drain in elapsed time. At each width the two versions ran back to back with each version first twice.

| Workers | Jobs/s before → after | p95 (ms) before → after | p99 (ms) before → after |
| ---: | ---: | ---: | ---: |
| 4 | 60.09 → 64.51 | 85.28 → 81.73 | 97.23 → 93.29 |
| 16 | 132.77 → 113.13 | 173.83 → 257.16 | 215.11 → 348.96 |
| 32 | 99.83 → 122.10 | 527.23 → 436.77 | 776.54 → 531.75 |

At 4 and 32 workers, throughput improved in all four pairs. At 16 workers it fell in three pairs. The second 16-worker pair fell from 142.63 to 77.01 jobs/s. Aggregate rates use total jobs over total timed seconds. Nearest-rank p95 and p99 pool jobs by version and width. The shared host's one-minute load average ranged from 20.87 to 42.60 at the start of the runs. Scheduling and background activity can affect adjacent runs differently.

A separate [CPU experiment](BRIDGE.md#cpu-cost-on-one-logical-processor) pinned both workers and the driver to logical CPU 14. The versions alternated order in 40 sequential pairs after one warm-up pair. Total median Python and child process CPU fell from 50.15 to 46.55 ms. The median paired saving was 2.38 ms. Total CPU fell in 29 pairs and Python CPU fell in 38. These measurements exclude Node.js and time spent waiting for I/O or scheduling.

## Follow-up at 16 workers

The [repeat](https://github.com/relationalproof/certus/commit/d8b13c7) ran eight more adjacent pairs at 16 workers on the same logical CPUs after the other local tests finished. The versions alternated which ran first. The host was busier, with starting load averages of 72.30–107.78. The [follow-up table](frameworks/edits-results.md#follow-up-at-16-workers) keeps these samples separate from the initial run.

| 16 workers | Before | After | Change |
| --- | ---: | ---: | ---: |
| Jobs/s | 38.18 | 36.10 | −5.5% |
| p95 (ms) | 758.48 | 897.03 | +18.3% |
| p99 (ms) | 973.04 | 1,233.87 | +26.8% |

**The slowdown at 16 workers recurred.** Five of the eight pairs had lower throughput and six had higher p99. The Node.js main thread spent 44.35% of elapsed time runnable and waiting for CPU before batching and 45.30% afterward. These run-level scheduler measurements cannot explain the tail of individual jobs. Profiling worker scheduling and the time inside each batched host command at this width would help narrow down the cause.

Across the original runs and the follow-up, 15,336 timed jobs passed 184,032 inbox checks and their isolation probes. The [batch CLI](../transport/BATCH.md) keeps its four-worker default. These results describe an offline workload on a shared host and do not establish a general speedup.

## Reproduction

Follow the [build instructions](../README.md#quick-start) and use a checkout containing the [previous bootstrap](https://github.com/relationalproof/certus/commit/5be8cbf). The [measured revision](https://github.com/relationalproof/certus/commit/6ddb70f) used an AMD Ryzen AI Max+ 395 on Linux 7.2.15, Python 3.14.10, Node.js 26.13.1, and React 18.3.1. Choose CPU IDs available on your system.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
mkdir -p .work
git show 5be8cbf:js/dom.js > .work/edits-original.js
python3 -m unittest discover -s tests -p 'test_dom*.py'
node --test bench/frameworks/bridge*.test.cjs
taskset -c 0-15 node bench/frameworks/bridge.cjs .work/edits-original.js --edits
taskset -c 14 node bench/frameworks/bridge-cpu.cjs .work/edits-original.js --edits
taskset -c 0-15 node bench/frameworks/bridge.cjs .work/edits-original.js --repeat-16
node bench/frameworks/bridge-report.cjs .work/edits.json .work/edits-cpu.json .work/edits-repeat.json > .work/edits-results.md
```

Append `--smoke` to the load command for a short four-worker pair. To regenerate the published tables with the original 24 runs, 40 CPU pairs, and 16 follow-up runs, use `bench/frameworks/edits.json`, `bench/frameworks/edits-cpu.json`, and `bench/frameworks/edits-repeat.json` as inputs in that order.
