# Fewer synchronous DOM reads

**A complete offline inbox job went from 565 bridge requests to 357, a 36.8% reduction.** The application itself saved 28 requests. The test driver saved another 180 while checking the same page states. In a separate single-CPU experiment, the Python adapter and its children used less total CPU time in 38 of 40 pairs.

[Operation counts, individual pairs, and latency tables](frameworks/bridge-results.md) · [Load samples](frameworks/bridge.json) · [CPU samples](frameworks/bridge-cpu.json)

## Which requests disappeared?

The [original profile](POOL-PROFILE.md) found long waits in synchronous requests at high concurrency. The [new trace](frameworks/bridge_worker.py) splits those requests by operation and by the code making them.

| Phase | Before | After | Change |
| --- | ---: | ---: | ---: |
| Setup, hydration, and interactions | 268 | 240 | −10.4% |
| Twelve inbox inspections | 292 | 112 | −61.6% |
| Job isolation probes | 5 | 5 | 0% |
| **Total** | **565** | **357** | **−36.8%** |

The baseline made 215 selector lookups and 146 text reads. The new version made 98 ordinary lookups, 11 combined lookups with optional text, and 44 individual text reads. All other request counts stayed the same. A workload that seldom inspects the page may save fewer requests.

The [DOM bootstrap](../js/dom.js) caches short selector results, including misses, and short text values. A single [Rattle query](../parse/src/dom.rt) can return the text of 2–16 matching elements along with their handles. The host checks the work and payload bounds before returning the optional group. Large matches keep their handles and use ordinary text reads. A group containing the eight visible ticket rows can therefore supply all eight labels in one round trip.

Each query returns a fresh array of wrappers. Structural changes invalidate both caches, attributes invalidate selector results, and text writes clear cached text including ancestors. Known text-only changes preserve selector matches. The [cache rules and limits](../js/README.md) apply to each document. The public snapshot requirement, click budget, and limit of 128 bridge requests per evaluation are unchanged. Cache hits do not consume requests. The [integration tests](../tests/test_dom_cache.py) cover stale clicks, pending edits, retired handles, failed transactions, and reloads.

## Throughput and latency

All 2,728 timed jobs passed their 32,736 application checks and their isolation probes. Each cell gives **before → after**. The rates divide total jobs by total measured seconds over four runs. The latency columns pool the job durations at each width and use nearest rank.

| Workers | Jobs/s | p95 (ms) | p99 (ms) | Pairs with higher throughput and lower p99 |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 22.26 → 21.66 | 316 → 323 | 423 → 421 | 3 of 4 |
| 16 | 18.66 → 22.97 | 1,785 → 1,099 | 2,245 → 1,275 | 3 of 4 |
| 32 | 12.93 → 15.66 | 4,762 → 2,983 | 6,305 → 3,414 | 2 of 4 |

At 16 workers the pooled throughput increased 23.1% and p99 fell 43.2%. At four workers the pooled rate fell 2.7% despite three faster pairs. The second pair at that width went from 25.18 to 17.30 jobs/s. At 32 workers the two runs that used the new version first both had slower results for that version. The [adjacent pairs](frameworks/bridge-results.md#adjacent-pairs) show how strongly individual runs varied.

The shared host's one-minute load average ranged from 114.13 to 139.94 before the runs. The 32-worker baseline alone ranged from 8.25 to 21.45 jobs/s. Each individual run had as few as 96 jobs, putting its p99 near the maximum. These runs show the range of observed performance. They cannot establish a repeatable tail latency improvement or an optimal worker count. The [batch CLI](../transport/BATCH.md) still defaults to four workers.

## CPU cost on one logical processor

The [CPU experiment](frameworks/bridge-cpu.cjs) pinned two prewarmed workers and the driver to logical CPU 14. One job ran at a time. The baseline and new bootstrap alternated which ran first in 40 pairs after a warm-up pair. Total median CPU fell from 75.46 to 69.41 ms. The median within-pair saving was 5.16 ms. Python alone used less CPU in all 40 pairs, with a median paired saving of 4.22 ms.

The [adapter](frameworks/bridge_cpu.py) measured Python process CPU from open through replenishment. It also read Linux child usage before and after each job. This delta covers the full lifetimes of the Rattle and QuickJS processes reaped at completion. The new Rattle process counts toward the next job. The measurements exclude Node.js and time waiting for scheduling or I/O. Compute total CPU per job before taking medians. Differences of medians need not equal median paired differences.

## Reproduction

Follow the [build instructions](../README.md#quick-start). The [load driver](https://github.com/relationalproof/certus/commit/14ee960) and [CPU driver revision](https://github.com/relationalproof/certus/commit/59a1fb0) used the same Rattle and QuickJS binaries, Python bridge, React bundles, and [4,800-ticket inbox](SPA.md). Only the DOM bootstrap changed between versions. Both use the new host, which still serves the original lookup operation. This comparison measures the combined effect of caching and batched reads. It does not measure the two changes independently.

The [load driver](frameworks/bridge.cjs) verifies two untimed operation traces for each bootstrap, then runs the regular QuickJS worker without tracing. It alternates order within each width and rotates widths over four rounds. Every lane checks one warm-up job before timing. The driver keeps each lane busy until at least five seconds and 96 total admissions, then drains all active jobs. Timing includes verification, adapter calls, and session replacement. The driver fails the experiment on any failed job. See the [pool methodology](SUSTAINED.md) for the job lifecycle.

Use a full checkout containing the [baseline](https://github.com/relationalproof/certus/commit/3221165) and choose an available CPU set. The host used an AMD Ryzen AI Max+ 395, Linux 7.2.15, Python 3.14.10, and Node.js 26.13.1.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
mkdir -p .work
git show 3221165:js/dom.js > .work/bridge-original.js
node --test bench/frameworks/bridge*.test.cjs
taskset -c 0-15 node bench/frameworks/bridge.cjs .work/bridge-original.js
taskset -c 14 node bench/frameworks/bridge-cpu.cjs .work/bridge-original.js
node bench/frameworks/bridge-report.cjs .work/bridge.json .work/bridge-cpu.json > .work/bridge-results.md
```

Append `--smoke` to the load command to check one short pair at four workers. To regenerate the published tables, pass `bench/frameworks/bridge.json` and `bench/frameworks/bridge-cpu.json` to the report generator.
