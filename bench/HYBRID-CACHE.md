# Hybrid bytecode caching for offline batches

[Detailed tables](frameworks/hybrid-cache-results.md) · [Raw measurements](frameworks/hybrid-cache.json) · [CLI options](../transport/BATCH.md#choosing-a-cache-mode)

**Keep caching off by default.** Hybrid caching led at 16 workers and 384 jobs. Direct source execution led in both 96-job configurations. Shared memfd had the highest throughput in both 1,536-job configurations.

![Whole-batch throughput across four cache modes at 16 and 32 workers](frameworks/hybrid-cache.svg)

| Workers | Jobs/batch | Hybrid jobs/s | Hybrid vs. source | Hybrid vs. shared | Hybrid vs. local |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 96 | 66.41 | −11.48% | −0.96% | −6.25% |
| 16 | 384 | 110.93 | +22.24% | +12.58% | +4.02% |
| 16 | 1,536 | 133.81 | +1.91% | −3.26% | +4.22% |
| 32 | 96 | 48.80 | −23.86% | +7.94% | +4.90% |
| 32 | 384 | 84.36 | +2.34% | −1.57% | −10.31% |
| 32 | 1,536 | 107.73 | −0.29% | −13.60% | −6.31% |

- **Throughput and latency.** At 16 workers and 384 jobs, hybrid beat source in three of four rounds. The p95 fell from 315 to 246 ms, p99 fell from 490 to 415 ms, and mean CPU per job fell from 73 to 62 ms. At 32 workers and 1,536 jobs, hybrid finished behind local in all four rounds. Shared memfd had the lowest p95 at that size, 537 ms compared with 666 ms for hybrid.
- **Reuse.** The 24 timed hybrid batches served 62,208 hits inside workers. The dispatcher handled the remaining 2,304 queries with 96 compiles, 1,949 hits and 259 waits. Eliminating most dispatcher queries did not guarantee higher throughput.
- **Memory.** At 32 workers, the 132 hybrid descriptors referred to four distinct files. Their page-rounded size was 0.68 MiB, compared with 21.63 MiB for 128 local files. Including process memory, hybrid used an estimated 461.54 MiB compared with 461.52 MiB for shared memfd and 479.26 MiB for local caching. The single checkpoints give no evidence of a meaningful memory difference between hybrid and shared memfd.

The [100-site replay](SITE-CACHE.md) tests multiple origins and eviction. On immediate revisits, hybrid served 99 script hits locally and three more through the dispatcher. Shared memfd alone served all 102.

## How reuse works

Run `./certus batch --js --bytecode-cache hybrid --workers 16` with trusted offline jobs that include an origin label. Jobs without a label bypass caching. The [dispatcher](../transport/batch.py) owns a 12 MiB cache. Each Python worker owns a separate 1 MiB cache. Both compare the normalized origin, script frame type and exact source bytes.

1. On a worker miss, the [worker](../transport/batch_worker.py) asks the dispatcher for that script. On a shared miss, a single compiler prepares the object while concurrent requests for the same key wait.
2. The dispatcher seals the compiled object in memory. The [worker cache](../transport/bytecode.py) verifies the descriptor, seals and size before retaining a reference. The file remains available as long as a cache or an outstanding transfer holds it.
3. On a worker hit, no source comparison or transfer to the dispatcher is needed. The Python worker forwards a descriptor to the job's own QuickJS process over a separate socket. The [receiver](../js/batch_fd.h) validates it again and releases the read-only mapping after decoding. Every job gets a fresh page and JavaScript heap.

The two caches evict independently. A worker can reuse an object after the dispatcher evicts it, and a worker that evicts its own reference can fetch it again from the dispatcher. If both miss, another compilation is necessary. A failed job retires its worker and drops its local references. If sealing fails, the shared cache can return bytes through the pipe. The worker can cache those bytes locally.

## Expected work per batch

The [React inbox](SPA.md) repeatedly uses the same four scripts at one origin. Their keys and compiled code occupy 875,994 bytes, so all four fit in either cache. The figures below assume every worker receives at least one job and no entries are evicted.

| Mode | Compiles at 16 / 32 workers | Dispatcher queries for 1,536 jobs | Distinct sealed files at 16 / 32 workers |
| --- | ---: | ---: | ---: |
| Shared memfd | 4 / 4 | 6,144 | 4 / 4 |
| Local | 64 / 128 | 0 | 64 / 128 |
| Hybrid | 4 / 4 | 64 / 128 | 4 / 4 |

The dispatcher still sends the JSON input to each worker. All cached modes still pay for QuickJS startup, mapping, deserialization and script execution. Under hybrid caching, each worker keeps its own source keys, descriptors and Python objects. The payload limits count each object's full length in every cache that references it.

## Method

The [driver](frameworks/hybrid-cache.cjs) used [revision dd98d77](https://github.com/relationalproof/certus/commit/dd98d77) on logical CPUs 0–15 of a shared Linux host. It repeated the [sustained throughput experiment](CACHE-THROUGHPUT.md) with hybrid caching as a fourth mode. Each size and worker count used four rounds. Each mode occupied every position and immediately followed each other mode once. Each run started with empty caches.

- **Throughput** divides total completed jobs by total dispatcher time. The clock includes input generation, worker startup, output flushing and shutdown. It excludes launching the outer interpreter and verifying responses. The [benchmark worker](frameworks/cache_worker.py) returns local and hybrid counters once during shutdown. The source and shared controls have no worker counter message.
- **Service time** runs from assignment through decoding the worker's reply. The report pools individual durations, uses nearest ranks for p95 and p99, and separately shows the median first request on each worker. CPU includes the dispatcher and reaped descendants.
- **Warm throughput** starts at the later of the 96th completion or the last worker's first completion. It ends one worker count short of the final completion to exclude the drain. The report divides total completions in these intervals by their combined duration. There is no warm window for a 96-job batch.
- **Live memory** comes from eight additional batches, each holding one completed job per worker with its page and heap alive. The [adapter](frameworks/batch_cache.py) sums Linux proportional set size (PSS) across the dispatcher, Python workers, Rattle and QuickJS. It identifies retained files by device and inode in `/proc` and verifies that every hybrid worker holds exactly the dispatcher's set. Because the mappings have already been released, it adds each file's page-rounded size once. The estimate excludes kernel metadata, transient compilers and the external verifier. Peak usage can be higher.

The run completed 64,512 timed jobs and 192 memory jobs. The measurement process received termination signals after 16, 23, 35 and 71 completed batches. Each restart kept the verified batches and restarted the next batch cold. Partial samples were excluded. The cause of the interruptions is unknown. The starting one-minute host load ranged from 42.38 to 114.43. Compare the individual round rates alongside the pooled results. Small differences can reflect host variability.

The [verifier](frameworks/batch.cjs) checks hydration, eleven interactions, the job marker, pending promises and the zero click budget. The [report](frameworks/hybrid-cache-report.cjs) validates the timing windows, two levels of cache activity, descriptor counts and memory accounting. Every trial includes its UTC start time and host load. This offline workload has high reuse and one origin. Results may change with a larger script set, multiple origins or a different host.

## Reproduce

Use Linux with Python support for `os.memfd_create`, access to the worker processes in `/proc` and an available CPU set. Add `--smoke` for a two-worker protocol check. Add `--resume` to continue a checkpointed run with the same revision, binaries, dependencies and CPU affinity.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
node --test bench/frameworks/hybrid-cache*.test.cjs
taskset -c 0-15 node bench/frameworks/hybrid-cache.cjs
node bench/frameworks/hybrid-cache-report.cjs .work/hybrid-cache.json
node bench/frameworks/hybrid-cache-chart.cjs .work/hybrid-cache.json > .work/hybrid-cache.svg
```
