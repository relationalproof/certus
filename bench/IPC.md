# Bytecode transport at 16 and 32 workers

**Leave the cache off at these worker counts for the React inbox.** Direct source execution had the highest aggregate throughput in both runs at both widths. If you already use the [experimental batch cache](../transport/BATCH.md#experimental-bytecode-cache) on Linux, sealed memory is worth testing at 16 workers. At 32 workers it beat pipe delivery in only three of twelve rounds.

[Generated tables](frameworks/ipc-results.md) · [Initial samples](frameworks/ipc.json) · [Repeat samples](frameworks/ipc-repeat.json) · [Earlier cache comparison](BATCH-CACHE.md)

| Workers | Run | Source jobs/s | Pipe jobs/s | memfd jobs/s | memfd vs. pipe | memfd vs. source |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 16 | Initial | 99.22 | 79.17 | 89.33 | +12.84% | −9.97% |
| 16 | Repeat | 104.45 | 85.77 | 92.78 | +8.18% | −11.17% |
| 32 | Initial | 72.54 | 64.41 | 62.74 | −2.60% | −13.51% |
| 32 | Repeat | 72.62 | 72.06 | 66.43 | −7.82% | −8.53% |

The [worker-local follow-up](LOCAL-CACHE.md) measures the effect of moving source comparisons and compilation into each Python worker.

## What changed

Each job sends 174,510 bytes of source to the dispatcher across four cache queries. The dispatcher compares the exact source, origin label and frame type. With pipe delivery, the dispatcher sends 701,392 serialized bytes back to the Python worker, which forwards them to QuickJS. With `memfd`, the dispatcher sends one sealed descriptor per object over a private Unix socket. Python forwards the frame type and size. QuickJS validates the descriptor, maps it read-only and releases the mapping after decoding. Each job still creates its own heap.

The [traces](frameworks/ipc_probe.py) show why a faster transfer alone is insufficient.

- For jobs with four hits at 16 workers, median delivery fell from 2.84 to 1.77 ms initially and from 2.98 to 1.69 ms on repeat. The p95 service time across all timed jobs fell from 283 to 224 ms and from 247 to 209 ms. The p99 moved in opposite directions across runs.
- At 32 workers, median delivery also improved, but p95 delivery rose in both runs. The p95 for the entire four-hit cache path rose from 22.47 to 29.31 ms and from 19.99 to 27.88 ms. Decode CPU averaged 1.18–1.24 ms per mapped job across widths, compared with 1.03–1.08 ms through pipes. Scheduling, source transfer and decoding still contribute to the cost. These samples cannot isolate the cause of the throughput loss.
- The cache retained 875,994 payload bytes including keys. The four sealed objects occupied 708,608 bytes after rounding each to the host page size. Including those pages, live memory with `memfd` was about 1–3 MiB below pipe delivery across checkpoints. This difference is small relative to the 312–610 MiB cached process groups.

## Method

The [driver](frameworks/ipc.cjs) ran twice at [revision 3147259](https://github.com/relationalproof/certus/commit/3147259) on logical CPUs 0–15 of a shared Linux host. Each run used six orders of the three modes at both widths, alternating which width ran first. Every batch started cold. The [adapter](frameworks/batch_cache.py) drove the real dispatcher from a lazily numbered template. Each job hydrated the [4,800-ticket React inbox](SPA.md) and performed eleven interactions. The [verifier](frameworks/batch.cjs) checked every snapshot, job marker and budget. All cached batches compiled four entries with no failures, evictions or transport fallbacks.

- **Throughput and latency** use 6,912 jobs across both runs. The throughput clock includes dispatcher startup, worker creation, JSON transfer and shutdown. It excludes outer interpreter startup and verification. Each rate divides total jobs by total elapsed seconds. Service time starts at assignment to a worker and ends when the dispatcher decodes its reply. It excludes queueing and final output flushing. Each p95 and p99 uses nearest ranks over 576 jobs. CPU includes the dispatcher and reaped descendants.
- **Profiles** use 1,536 additional jobs in two batches per cached mode, width and run, reversing the order on the second pass. Only these batches use the [instrumented QuickJS binary](../js/batch.h). Linux monotonic timestamps span all three processes. Transfer intervals include framing, scheduling and blocking. They cannot measure the cost of copying alone. A separate thread CPU clock covers deserialization.
- **Memory** uses one live job per worker in each of twelve separate batches. Linux `smaps_rollup` supplies proportional set size (PSS) for the dispatcher, Python workers and their Rattle and QuickJS children. At this point QuickJS has unmapped each object, so the estimate adds the page-rounded sealed payload once per cache. It excludes kernel metadata, transient compilers and the verifier. Peak usage can be higher.

The host's one-minute load average ranged from 32.24 to 49.25 across timed batches. The individual rates show substantial variability. These measurements cover one offline workload with a single origin and high reuse. They do not establish expected performance on live websites or at other worker counts.

## Trace format

Each profile sample records service time and four ordered frames for the bootstrap, React, React DOM and setup. Each frame stores source bytes, object bytes, event (`hit`, `compile` or `wait`), then the following values in nanoseconds.

| Field | Interval |
| --- | --- |
| Source | Python cache request through receipt of the source by the dispatcher |
| Lookup | Entire dispatcher lookup, including any compile or wait |
| Nested time | Compiler call or wait for the pending result, zero on a hit |
| Reply | End of lookup through receipt of bytes or size by Python |
| Forward | Python receipt through arrival of the full frame at QuickJS |
| Map | Descriptor receipt, checks and mapping |
| Decode wall | Elapsed time around `JS_ReadObject` |
| Decode CPU | QuickJS thread CPU during the same operation |
| Unmap | Release of the mapping |

The [report](frameworks/ipc-report.cjs) subtracts nested time from lookup before showing the components. It excludes decode CPU from the wall total. Script execution takes place outside these intervals.

## Reproduce

Use Linux with Python 3.10 or newer and an available CPU set. Add `--smoke` to the driver for a four-worker protocol check. The full report requires two complete runs.

```sh
./build.sh --js
./bazelw build //js:certus_batch_trace
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/ipc*.test.cjs
taskset -c 0-15 node bench/frameworks/ipc.cjs
cp .work/ipc.json .work/ipc-first.json
taskset -c 0-15 node bench/frameworks/ipc.cjs
node bench/frameworks/ipc-report.cjs .work/ipc-first.json .work/ipc.json
```
