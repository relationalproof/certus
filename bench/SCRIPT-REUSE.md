# How often do real pages reuse JavaScript?

**A cache is most promising for repeat visits to the same origins.** On the first pass over 100 public sites, only four of 200 classic script inputs matched bytes seen on another origin. Compiling those four took 0.811 ms in total, about 0.5% of first-pass compilation CPU. On a second pass within a minute, 181 of 184 inputs matched an earlier body at the same origin.

[Generated tables](script-reuse-results.md) · [Source digests, visit order and CPU samples](script-reuse.json) · [Fixed React workload](STARTUP.md)

The [four-mode replay](SITE-CACHE.md) tests these captures with the actual cache, including the DOM bootstrap and the 1 KiB threshold. The shared cache hit 102 of 106 eligible scripts on immediate revisits and zero after a full sweep.

## What would a cache save?

The table models a least recently used (LRU) cache shared across sessions with separate keys per document origin. Both visits follow the [frozen list](holdout.json) in the same order. Scripts include inline code and same-origin downloads. The uncached baseline is 319.801 ms of compilation CPU across the two passes.

| Entry budget | Return hits | Hits retained from the first pass | Net preparation CPU saved over both passes |
| --- | ---: | ---: | ---: |
| 1 MiB | 1/184 | 0 | −21.424 ms (−6.7%) |
| 8 MiB | 1/184 | 0 | −21.424 ms (−6.7%) |
| 11 MiB | 92/184 | 91 | 52.510 ms (16.4%) |
| 12 MiB | 181/184 | 180 | 128.230 ms (40.1%) |
| 16 MiB | 181/184 | 180 | 128.230 ms (40.1%) |

At 12 MiB the first pass cost an extra 10.833 ms to populate the cache. The return pass saved 139.063 ms. The single hit at 8 MiB came from repetition within the second pass. Entries from the first pass were evicted before reuse.

**Order matters.** At 8 MiB, shuffling the second pass by site gave a median saving of 27.262 ms across both passes, with savings in 95 of 100 permutations. Pairing each visit immediately with its recapture saved 128.230 ms in the model. These are different replays of the same inputs. The observed 11.65 MiB needed to hold all unique entries depends on this sample.

In a separate inline-only replay, 396 of 407 return inputs matched a first-pass body on the same origin. The combined entries took 9.43 MiB. With 10 MiB available, modeled preparation CPU fell by 50.187 ms (31.3%). The two modes overlap, so their savings cannot be added together.

**Decision.** Keep caching off by default. The [batch prototype](BATCH-CACHE.md) tests an opt-in cache on trusted offline jobs and measures job latency, CPU and pool memory. This study measures the cost of preparing script bodies. It excludes script execution and cannot predict full page speedups or reuse across days.

## Collection and coverage

The [collector](script_capture.py) visited the 100 sites twice on December 20, 2026 UTC, with four independent processes. Both sweeps together took about 52 seconds. The second sweep downloaded the documents and eligible resources again. A stored body could never satisfy a download. The collector retained the original site order for replay, independently of response order.

- The first pass obtained 83 documents and the second obtained 81. Of the 81 available twice, 53 had identical HTML. Failures stay in the denominator. The short interval favors unchanged assets.
- In network mode, 49 pages provided nonblank inputs on the first pass and 47 on the second. The first pass included 123 inline and 77 external inputs. The second included 107 inline and 77 external inputs. Of these, 105 inline and 76 external inputs had an exact same-origin match from the first pass.
- Only 19 pages completed script collection in network mode on both visits. Twelve supplied nonblank scripts per pass. On those 19 pages alone, a 16 MiB model gave 53 hits out of 55 return inputs and saved 51.996 ms over both passes. In the full sample, 29 first-pass collections stopped at a cross-origin resource. The [outcome tables](script-reuse-results.md) retain every stop category.
- The collector used the Rattle page, the regular [classic script collector](../transport/javascript.py) and the [resource worker](../transport/worker.py). It respected deferred external order, the 128-call bridge limit, same-origin checks, the eight-resource budget, and the aggregate 256 KiB source cap. Collection errors produce no inputs. A resource or source limit keeps the prefix before the failure. Whitespace-only bodies count toward source bytes and are excluded from reuse statistics.
- The inline-only mode ignores external scripts. Neither mode executes page code. Actual execution could stop earlier, change the DOM, or issue additional requests. Modules, dynamically inserted scripts and the Certus bootstrap are outside this study.

## Measurement and replay

The [QuickJS probe](../js/script_cost.c) compiled all 506 distinct source bodies across both modes and passes. It used a fresh runtime for each compile and each load. The bytecode reader only received bytes generated inside the same process. The probe never evaluated the compiled function. A warm-up preceded ten trials per body, alternating which operation ran first. The [measurement driver](script_cost.py) pinned work to logical CPU 14 on an AMD Ryzen AI Max+ 395. It measured hashing and comparing distinct copies separately. The raw samples contain nanoseconds for compilation, serialization, loading, hashing, and equality checks, in that order. Each model input uses its own median. One load sample measured zero and remains included.

The [simulator](script_reuse.py) uses one byte budget for all origins. A key combines the final document origin and the exact source digest. Each entry costs the original source length, the serialized length, and 64 bytes for the two binary digests. The source is retained to verify equality. Metadata, allocator overhead, synchronization, IPC and eviction time are outside the model. The budgets describe entry bytes, not resident memory.

A lookup pays for hashing. A miss pays for compilation and serialization, even if the resulting object is too large to admit. An input whose source and key alone exceed the budget bypasses the cache. A hit pays for equality checking and loading in place of compilation. A hit promotes the entry. Admission evicts the least recently used entries until the new object fits. First-pass cross-origin duplicates are counted for comparison only and never produce cross-origin cache hits.

## Reproduce

Regenerate the tables offline with Python 3. The published samples contain digests and measurements. HTML, script bodies and resource URLs stay out of the report.

```sh
python3 bench/script_reuse.py bench/script-reuse.json
python3 -m unittest discover -s tests -p 'test_script*.py'
```

For a new sample on Linux, build the optional probe and select an available logical CPU. The live step makes two passes over public sites and writes private inputs under `.work/script-reuse`. The next two commands run offline. Site content, responses and CPU timing can change.

```sh
./build.sh
./bazelw build //js:script_cost
python3 bench/script_capture.py --live
taskset -c 14 python3 bench/script_cost.py
python3 bench/script_reuse.py .work/script-reuse/samples.json
```
