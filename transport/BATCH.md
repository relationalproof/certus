# Independent offline jobs

Use `./certus batch` for a stream of local HTML documents. Each line is a complete job. Steps run in order on one document. The next job receives a fresh Rattle session and, if needed, a new QuickJS heap. Use a [persistent session](SESSION.md) when a later action depends on a previous reply.

## Try it

From the repository root, build Certus and run the [two-job example](../demo/batch.jsonl).

```sh
./build.sh
./certus batch < demo/batch.jsonl
```

The default is four workers. Set `--workers` to an integer from 1 through 32. Use one worker when you need replies in input order. With multiple workers, match each reply to the **one-based input line number** in `line`. Read stdout while writing long streams to avoid filling both pipes.

By default, each UTF-8 JSON line has exactly two fields. The [experimental bytecode cache](#experimental-bytecode-cache) also accepts an optional origin.

| Field | Value |
| --- | --- |
| `html` | A string loaded at `about:blank`. |
| `steps` | An array of 1 to 64 [session commands](SESSION.md). |

The default commands are `snapshot` and `query`. Take a snapshot before querying. A successful reply contains one result per step in order. For example, the second job in the demo returns the following line.

```json
{"line":2,"results":[{"epoch":2,"budget":0,"nodes":2,"url":"about:blank","markdown":"Two new tickets\n","truncated":false}]}
```

## Optional JavaScript

Use only trusted local content. The processes run with the host user's privileges. Build with `./build.sh --js` and run `./certus batch --js` to allow `evaluate`, `runScripts`, and `tick`. This example edits a paragraph and reads a new snapshot.

```sh
./certus batch --js <<'EOF'
{"html":"<p>Draft</p>","steps":[{"action":"evaluate","source":"document.querySelector('p').textContent = 'Saved'"},{"action":"snapshot"}]}
EOF
```

Scripts in the document run only on `runScripts`. The worker skips external scripts. Each job has a zero click budget. The command rejects `click`, `navigate`, and additional `load` steps. It has no `--js-network` option. The JavaScript [resource limits](../js/README.md) still apply. A pending promise has the same meaning as in a session.

## Experimental bytecode cache

Use `./certus batch --js --bytecode-cache` for trusted offline jobs that repeatedly load the same large scripts. The [batch benchmark](../bench/BATCH-CACHE.md) measures the trade-off at several worker counts. The cache is off by default and requires a current `./build.sh --js` build.

```sh
./certus batch --js --bytecode-cache --workers 2 <<'EOF_JOBS'
{"origin":"https://demo.example","html":"<p>One</p>","steps":[{"action":"evaluate","source":"document.querySelector('p').textContent"}]}
{"origin":"https://demo.example","html":"<p>Two</p>","steps":[{"action":"evaluate","source":"document.querySelector('p').textContent"}]}
EOF_JOBS
```

The two replies contain `One` and `Two`. The jobs can share the compiled DOM bootstrap. Each expression in this example is below the 1 KiB admission threshold and runs from source. Each job still owns a fresh document, heap, variables, timers, and budget.

- Only this mode accepts an optional `origin` field. A job without it bypasses the cache. Use lowercase `http://` or `https://`, an ASCII DNS-style hostname, and an optional port from 1 to 65535. Omit paths, credentials, query strings and fragments. Hostname case and explicit default ports normalize to the same key.
- The label partitions the cache. It does not change the document URL, make network requests, or authenticate the caller. Keep mutually untrusted jobs in separate processes. Never use this prototype for untrusted content.
- Each cache stores source, origin, frame type and compiler output. The payload limit excludes Python object overhead, temporary pipe buffers, descriptor overhead, page rounding, active compilers and page heaps. The least recently used entries leave first.
- Offline bootstrap, inline script and evaluation frames from 1 KiB through 256 KiB qualify. Keys compare the exact source bytes as well as the origin and frame type. The original source budget still applies to hits. On a shared cache miss, one compiler prepares the script while other workers requesting the same key wait. If compilation or serialization fails, the worker tries the original source through the normal evaluation path.
- Only the private [batch executable](../js/batch.h) consumes the output of its own compiler build. The CLI accepts source only. No bytecode persists on disk. Keep the build fixed until the batch exits. A later script error discards the job's page and heap. Successful compilations can remain available to subsequent jobs.

### Choosing a cache mode

| Option | Cache ownership | How QuickJS gets the compiled script |
| --- | --- | --- |
| Omit the flag | No cache | QuickJS evaluates source. |
| `--bytecode-cache` or `--bytecode-cache pipe` | One shared 12 MiB cache | The dispatcher sends bytes through the Python worker. |
| `--bytecode-cache memfd` | One shared 12 MiB cache | The dispatcher sends a sealed descriptor to QuickJS. |
| `--bytecode-cache local` | One 1 MiB cache per Python worker | The Python worker sends a sealed descriptor to QuickJS. |
| `--bytecode-cache hybrid` | One shared 12 MiB cache plus 1 MiB per Python worker | Each worker retains the dispatcher's sealed descriptors and forwards them to QuickJS. |

Try `./certus batch --js --bytecode-cache local --workers 16` with the same input format. Each worker compares source locally and compiles its own copy on the first miss. A hit skips the round trip to the dispatcher. Jobs can land on different workers. At 32 workers, the combined payload limit reaches 32 MiB. A failed job retires the worker and its local cache. A replacement starts empty. Successful jobs share only compiled scripts and keys. Every job still starts with a fresh page and JavaScript heap.

Use `./certus batch --js --bytecode-cache hybrid --workers 16` to share compilation and perform repeat lookups locally. On a local miss, the worker asks the dispatcher for the exact script and keeps a reference to the returned file. Local hits skip the dispatcher. The file stays alive until all references close. Each cache counts the full key and object size against its own limit even when the underlying pages are shared. A worker can keep using an object after the dispatcher evicts it. Another worker that lacks that object may then trigger a new compilation.

All three descriptor modes require Linux with Python support for `os.memfd_create`. Each cache owner seals one anonymous in-memory file per compiled object. The [receiver](../js/batch_fd.h) checks the seals and size, maps the object read-only and releases the mapping before execution. If creating, writing or sealing an object fails with an OS error, the cache keeps that object as bytes. Invalid descriptors or failed transfers fail the job and retire its worker and socket. The dispatcher never retries the job.

The [transport benchmark](../bench/IPC.md) compares both shared modes with direct source execution. The [local cache benchmark](../bench/LOCAL-CACHE.md) separates the first request on each worker from subsequent requests. The [sustained throughput study](../bench/CACHE-THROUGHPUT.md) compares batches of 96, 384 and 1,536 jobs. The [hybrid comparison](../bench/HYBRID-CACHE.md) adds worker-held references to shared objects and checks how many files stay in memory.

For short batches spanning many origins, start with caching disabled. In the [100-site replay](../bench/SITE-CACHE.md), immediate revisits benefited from cached scripts, but the first visit cost more than the second saved.

## Limits and failures

- Each input line can use up to 1 MiB including the newline. The dispatcher adds a newline to an unterminated last line. An oversized line is drained before the next job.
- The compact JSON results array can use up to 1 MiB with non-ASCII characters escaped. Individual commands retain their own limits.
- A job error produces a line with `line` and `error`. Partial results are discarded. The dispatcher continues processing other jobs and exits with status 1 if any job failed. Invalid command-line arguments exit with status 2.
- The [dispatcher](batch.py) keeps at most one active job per [worker](batch_worker.py). It starts Python processes ahead of work. Each worker starts a session before reading a job and closes it before replying. A failed worker is retired. Its job is never retried. Input lines rejected by the dispatcher never reach a worker.

These boundaries are intended for local workflows. They do not establish a sandbox or authenticate different users.

## Whole-command benchmark

The [CLI benchmark](../bench/frameworks/batch.cjs) sent 96 jobs through a new `certus batch --js` command in each run. Each job delivered the React bundles, hydrated the [4,800-ticket inbox](../bench/SPA.md), performed eleven interactions, and checked its own job marker. All 864 jobs passed their 10,368 application checks. The three rounds rotated worker counts. Each row divides 288 jobs by total elapsed seconds across the three invocations.

| Workers | Round 1 (s) | Round 2 (s) | Round 3 (s) | Jobs/s |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 2.712 | 2.684 | 3.333 | 32.99 |
| 16 | 2.302 | 2.221 | 3.042 | 38.07 |
| 32 | 2.803 | 2.660 | 4.073 | 30.20 |

Sixteen workers completed the batch fastest in all three rounds. The four-worker default favors lower concurrency based on the [separate latency profile](../bench/POOL-PROFILE.md). This benchmark records only whole-command duration. It includes process startup, transfer of 14,530,071 input bytes, output collection, and teardown. Payload generation and verification happen outside the timer. The earlier profile used per-step driver round trips and warmed every worker before timing. Its rates are not directly comparable.

The [raw results](../bench/frameworks/batch.json) record [revision 4dc8576](https://github.com/relationalproof/certus/commit/4dc8576), software versions, and file digests. The shared host's one-minute load average ranged from 97.95 to 101.50 before the runs. Choose an available CPU set when reproducing these measurements.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
python3 -m unittest discover -s tests -p test_batch.py
node --test bench/frameworks/batch.test.cjs
taskset -c 0-15 node bench/frameworks/batch.cjs
```

The benchmark writes `.work/batch.json` after all checks pass.
