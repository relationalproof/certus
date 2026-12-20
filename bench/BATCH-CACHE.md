# Shared bytecode in offline batches

**The cache improved single-worker throughput in all eight pairs. At 32 workers it reduced throughput in seven of eight.** Leave it off by default. For trusted jobs that repeatedly load the same scripts, try [the opt-in flag](../transport/BATCH.md#experimental-bytecode-cache) at one or four workers and check both throughput and tail latency on your own workload.

[Generated tables](frameworks/batch-cache-results.md) · [Initial samples](frameworks/batch-cache.json) · [Repeat samples](frameworks/batch-cache-repeat.json)

The [follow-up IPC benchmark](IPC.md) compares this pipe transport with sealed memory and direct source execution at 16 and 32 workers.

## Results

Each cell shows source evaluation → cached evaluation. The two runs completed **6,144 timed jobs** and 73,728 inbox state checks. The separate memory runs held another 212 jobs open for measurement.

| Run | Workers | Jobs/s | Change | p95 (ms) | p99 (ms) | Live PSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | 1 | 15.33 → 18.73 | +22.1% | 78.90 → 68.63 | 98.00 → 87.42 | 35.26 → 36.06 |
| Initial | 4 | 57.57 → 67.02 | +16.4% | 100.83 → 109.72 | 155.70 → 172.39 | 91.09 → 91.58 |
| Initial | 16 | 108.32 → 98.94 | −8.7% | 206.58 → 210.26 | 327.00 → 311.30 | 314.08 → 311.21 |
| Initial | 32 | 77.64 → 69.51 | −10.5% | 523.18 → 522.68 | 752.62 → 672.31 | 608.98 → 606.76 |
| Repeat | 1 | 13.12 → 15.19 | +15.8% | 98.48 → 83.93 | 131.06 → 137.15 | 35.00 → 35.87 |
| Repeat | 4 | 39.48 → 39.72 | +0.6% | 179.07 → 174.48 | 277.47 → 214.46 | 91.02 → 91.48 |
| Repeat | 16 | 43.31 → 45.23 | +4.4% | 651.69 → 585.29 | 1,289.17 → 1,579.21 | 313.97 → 311.21 |
| Repeat | 32 | 40.13 → 34.15 | −14.9% | 1,215.38 → 1,232.19 | 1,800.64 → 1,675.18 | 609.02 → 607.07 |

At one worker, mean CPU per job fell by 17.9% and 14.2%. At four workers, CPU fell in both runs, but p99 rose in the first run. At 16 workers the throughput change reversed direction between runs. At 32 workers mean CPU rose by 1.9% and 5.4%, while p99 fell in both runs. The shared host varied substantially between adjacent batches.

The 32 timed cached batches made 12,288 lookups. There were 11,963 immediate hits, 197 waits for another thread to finish compiling, and 128 compilations. Each batch stored just 875,994 bytes of keys and serialized code. No entries were evicted. These results exercise concurrent reuse of a small working set. They give little information about workloads that frequently exceed 12 MiB.

The dispatcher used more CPU per job with caching at every width. On each hit, the Python worker sends the source to the dispatcher, receives the compiled object, and forwards it to QuickJS. At 32 workers, the dispatcher's PSS also grew by about 9 MiB in both runs, while the child processes used less memory at the checkpoint. The measurements cannot separate the effects of data copying, pipe waits, concurrent misses, and host scheduling. A useful follow-up would time each of those intervals before changing the transport.

## What the prototype caches

The [batch option](../transport/BATCH.md#experimental-bytecode-cache) is off by default. With `--js --bytecode-cache`, jobs can supply an HTTP or HTTPS origin label. The label partitions reuse within a trusted batch. Every document still loads at `about:blank`. Jobs without an origin bypass the cache. Sessions, MCP requests and network scripts use the existing source worker.

The [dispatcher](../transport/batch.py) keeps one [12 MiB LRU](../transport/bytecode.py) across all its workers. It compares normalized origin, frame type and exact source bytes. It skips scripts shorter than 1 KiB and checks the ordinary source budget before any bytecode substitution. The capacity counts the bytes of those three key components plus serialized code. It excludes process heaps, Python container overhead and in-flight requests.

On a miss, the dispatcher starts the [private compiler](../js/batch.h) in a fresh process. Concurrent requests for the same key wait for that result. Other keys can compile independently. Only the dispatcher's compiler can populate the cache. The worker loads its output in the job's own QuickJS context. A failed compilation falls back to evaluating source. A failed job retires its worker and discards its document and heap. The batch owns the compiled entries until eviction or exit.

The fixed [React inbox](SPA.md) has four eligible inputs per document — the DOM bootstrap, React, React DOM and the setup script. One batch uses one origin and never fills the cache. The [100-site simulation](SCRIPT-REUSE.md) covers a different distribution of reuse, including evictions and misses. The [startup experiment](STARTUP.md) embeds objects at build time. This prototype pays for on-demand compilation and transfers compiled objects between processes.

## Measurement boundaries

- The [driver](frameworks/batch-cache.cjs) used logical CPUs 0–15. Each run contains four rounds at 1, 4, 16 and 32 workers with both modes at each width. Each width takes each position once. The modes run back to back, with each mode first twice per width. All batches start cold with 96 jobs and no warm-up. Each job loads 4,800 tickets and checks hydration, eleven interactions, the job marker, and zero click budget. The driver rejects failed or missing jobs.
- The [adapter](frameworks/batch_cache.py) calls the same dispatcher as the CLI. It generates numbered JSON lines lazily from a template. Throughput divides total completed jobs by total dispatcher time, including worker startup, input generation, JSON transport, output flushing and shutdown. The timer excludes the outer Python interpreter startup and downstream result verification. Node.js supplies the template and checks every response.
- Service time spans dispatch to one Python worker through receipt and decoding of its reply. It excludes queueing before assignment and final output flushing. The [report](frameworks/batch-cache-report.cjs) pools 384 observations per mode and width in each run and uses nearest ranks for p95 and p99. The p99 estimate depends on just a few jobs. Mean CPU includes the dispatcher and reaped descendants, including compiler processes.
- Each memory observation uses a separate batch with one job per worker. All workers hold their live Rattle and QuickJS processes after completing the last step. The adapter sums proportional set size (PSS) from Linux `smaps_rollup` across the dispatcher, Python workers, Rattle pages, and QuickJS workers. This checkpoint excludes transient compiler processes, the Node.js verifier and peak memory during job execution.
- Both runs used the same hardware, code, dependencies and CPU affinity on a shared host. Their load averages and round-level rates appear in the generated tables. Neither run measures live navigation or the speed of third-party site code.

## Reproduce

Use Linux and a CPU range available on the host. Run the two measurements sequentially. Add `--smoke` to the driver for a four-worker protocol check.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
taskset -c 0-15 node bench/frameworks/batch-cache.cjs
cp .work/batch-cache.json .work/batch-cache-first.json
taskset -c 0-15 node bench/frameworks/batch-cache.cjs
node bench/frameworks/batch-cache-report.cjs .work/batch-cache-first.json .work/batch-cache.json
node --test bench/frameworks/batch-cache*.test.cjs
```
