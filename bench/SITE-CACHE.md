# Do real sites benefit from the offline bytecode cache?

[Results by mode and script size](site-cache-results.md) · [Measurements](site-cache.json) · [Frozen site list](holdout.json) · [Batch options](../transport/BATCH.md#choosing-a-cache-mode)

**Keep direct source execution as the default.** In this single-worker replay, the best opportunity for reuse came from revisiting each site immediately. Shared memfd served 102 of 106 eligible scripts from cache and reduced the median time for the second set of visits from 382 to 276 ms. Filling the cache on the first visits took enough extra time to reduce throughput across both visits by 16.5%.

Shared memfd is the most promising option to test further for repeated work. Hybrid recovered just three more script hits than local caching on immediate revisits. It provided no extra hits over shared memfd. Keep local and hybrid experimental for workloads such as the [repeated React application](HYBRID-CACHE.md). This study provides no reason to enable a cache for a small batch spanning many origins.

## What worked on the 100 sites?

The [HTML holdout](HOLDOUT.md) yielded 83 downloads and 17 fetch failures. For each download, Certus loaded the saved document at `about:blank`, ran classic inline scripts, took a snapshot, and queried links with `a`. Each job started with a fresh page and QuickJS heap. External code, modules, network requests, and timer advances were disabled.

| Outcome per visit | Saved HTML | Public batch CLI |
| --- | ---: | ---: |
| Completed with scripts | 12 | 11 |
| Completed without scripts | 11 | 10 |
| Failed during the job | 60 | 52 |
| Exceeded the input limit | — | 10 |
| Original download failed | 17 | 17 |

Of the 60 job failures, 30 reported a TypeError, 18 a ReferenceError, 10 reached the DOM call limit, and two reported other exceptions. The 12 successful jobs with scripts ran 39 script elements. Only one reported a DOM write. Completion does not establish that a site rendered correctly. The earlier [Chromium comparison](HOLDOUT.md#replay-after-parser-fixes) measured initial HTML with scripts disabled.

**All four modes agreed on every measured result and error.** The [timed adapter](site_worker.py) accepted a site ID and verified the local HTML against its recorded SHA-256 digest. This let all 83 documents reach the ordinary batch executor, including ten that were too large for a public JSON line. The adapter compared digests of complete result arrays or error messages. A failed job retired the worker and discarded its local cache. The shared cache survived.

A separate [CLI check](site_cli.py) sent all 83 documents twice through each mode with one worker. It compared every accepted reply to the timed control and checked the ten expected size rejections per visit. Of the 73 admitted documents, 21 completed. The check covered 664 lines outside the timers. The public 1 MiB limit is unchanged.

## Where did reuse help?

The [two script captures](SCRIPT-REUSE.md) came from separate visits to the same list. Only 35 and 33 HTML digests matched the original holdout, respectively. We kept these workloads separate from the HTML execution test.

- **Mixed scripts** included 200 and 184 nonblank inline and same-origin external scripts from 49 and 47 documents. Only 12 documents per visit provided nonblank scripts with no collection error. The other jobs used the available prefix. Of the 184 second-visit inputs, 78 were below the 1 KiB cache threshold.
- **Mixed, paired** interleaved the same two captures by site, preserving sites seen only once. Every other workload finished the first sweep before starting the second.
- **Inline scripts** included 437 and 407 nonblank inputs from 63 and 61 documents. These overlap the mixed inputs. The benchmarks cannot be added together.

The [preparation worker](../js/batch.h) ran the normal DOM bootstrap on a minimal document. It compiled each captured script or decoded the locally compiled object, then freed the function without executing it. All 506 distinct source bodies passed digest and size checks. One object in each script workload per visit exceeded the 1 MiB object limit. Certus retried that script from source. The timings include process startup, file reads, verification, the bootstrap, private IPC, and the final snapshot and query. They exclude downloads and page script execution.

| Second visit | Eligible scripts | Shared hits | Local hits | Hybrid hits | Shared evictions over both visits |
| --- | ---: | ---: | ---: | ---: | ---: |
| HTML execution | 53 | 53 | 0 | 53 | 0 |
| Mixed scripts | 106 | 0 | 0 | 0 | 186 |
| Mixed, paired | 106 | 102 | 99 | 102 | 41 |
| Inline scripts | 133 | 5 | 5 | 5 | 213 |

HTML failures often stopped execution early. The shared cache retained the smaller set of scripts that reached a lookup. Local caching produced no hits on this workload, even though it finished faster than source in three of four rounds. The median paired difference of +1.7% is weak evidence given the timing variation.

The [earlier model](SCRIPT-REUSE.md) projected 181 hits among 184 return inputs at 12 MiB. It included small scripts and excluded the DOM bootstrap. In this replay, each origin's bootstrap used 27,955 source bytes and 87,474 compiled bytes plus the key. Storing 49 copies consumed about 5.4 MiB before eviction. A full sweep displaced the entries needed next.

A [size-only simulation](site_report.py) reproduced the observed hits, misses, failed admissions, and evictions for both the 1 MiB local and 12 MiB shared caches on the three preparation workloads. Raising the shared budget to 16 MiB or excluding the bootstrap from the budget projected 102 mixed-script hits on a return sweep. These projections say nothing about the time or memory cost of a different implementation.

## Measurement and reproduction

On December 20, 2026 UTC, an AMD Ryzen AI Max+ 395 ran four rounds on logical CPUs 0–3. Each mode occupied every position once and followed each other mode once within rounds. The 64 cold-start trials covered 7,712 jobs. One sequential worker lane kept visit order fixed. The shared and local caches started empty for each trial. Source, shared memfd, local, and hybrid used the same inputs. Cache labels used the recorded final host for HTML and a DNS-shaped encoding of the recorded origin digest for scripts. Labels partitioned entries without navigating the page.

Whole-trial wall time includes worker creation, restarts, and shutdown. CPU time includes reaped descendants. Visit columns sum request times within each visit, including restarts triggered by earlier errors. Throughput changes use paired rounds, so they can differ from ratios of median rates. Source HTML trials ranged from 7.11 to 10.79 seconds on a shared host. Small differences and single-lane rankings may change under load or at higher concurrency.

Rebuild the tables and run the public checks offline. The JSON contains timings, counters, fingerprints, and deduplicated response digests. It omits bodies and error text.

```sh
python3 bench/site_report.py | diff -u bench/site-cache-results.md -
python3 -m unittest discover -s tests -p 'test_site*.py'
```

The full run requires the original private files under `.work/holdout` and `.work/script-reuse/sources`. A new live capture can change both the documents and scripts. The [driver](site_cache.py) requires Linux, Bubblewrap, user namespaces, and the system Python at `/usr/bin/python3`. It isolates network access, clears the environment, and mounts selected files read-only. The public CLI alone provides no sandbox. Use a disposable environment for third-party code.

```sh
./build.sh --js
./bazelw build //js:prepare/certus_batch
taskset -c 0-3 python3 bench/site_cache.py
taskset -c 0-3 python3 bench/site_cli.py > .work/site-cli.json
python3 bench/site_report.py --pack > .work/site-packed.json
```

The driver resumes completed trials in `.work/site-cache.json` after checking fingerprints. Move that file aside to start a fresh run. The packer checks the trial order, reply equality, CLI counts, frame totals, and modeled cache counters before publishing measurements.
