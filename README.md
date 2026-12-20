# Certus

**Verifiable Browser Runtime for AI Agents**

[![Status: Research PoC](https://img.shields.io/badge/status-research_PoC-b45309)](#why-snapshots-matter)
[![Behavior tests](https://github.com/relationalproof/certus/actions/workflows/behavior.yml/badge.svg?branch=main)](https://github.com/relationalproof/certus/actions/workflows/behavior.yml)
[![Core: Rattle](https://img.shields.io/badge/core-Rattle-0e7490)](https://github.com/anthropics/rattle)
[![Proofs: AnTT](https://img.shields.io/badge/proofs-AnTT-6d28d9)](#action-engine-proofs)
[![JavaScript: QuickJS](https://img.shields.io/badge/JavaScript-QuickJS-2563eb)](js/README.md)
[![MCP: stdio](https://img.shields.io/badge/MCP-stdio-047857)](transport/README.md#mcp)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-16803c)](LICENSE)

Certus is a research prototype that lets AI agents read pages, find elements, and follow links through a CLI or MCP. It uses Rattle for action authorization and network policy. AnTT proofs check key decisions against their specifications.

## Why snapshots matter

In the [offline demo](demo/javascript.jsonl), an agent sees node 2 pointing to `/v1` in snapshot 2. A script changes the link to `/v2` without changing the node ID. After the page gets a new snapshot, the agent tries `click(epoch=2, id=2)`. Certus returns `stale-snapshot`, sends no request, and preserves the click budget. The agent can query the page again and decide whether to follow the new link.

- **Verifiable decisions.** The [action engine](#action-engine-proofs) checks the snapshot, node identity, and click budget. The [network policy](policy/README.md) checks the destination addresses, scheme, port, and redirect conditions before each connection.
- **One workflow for agents.** Read a Markdown snapshot, find a node ID with a CSS selector, and submit the ID and snapshot number together. The [MCP tools](transport/README.md#mcp) and CLI share these semantics.
- **Low latency for repeated queries.** Keeping the parsed DOM in memory cut median CSS query time from 348 µs to 43 µs in an [offline benchmark with 3,105 nodes](transport/SESSION.md#repeated-operations). The measurement excludes the initial load and network time.

**Proof scope.** The proofs cover decisions for a given state and inputs. They rely on the caller to report DOM changes and do not cover DNS, TLS, QuickJS execution, or the effects of a click. A snapshot number detects stale references. It conveys no permission to perform a business transaction. Capability delegation and revocation are future work.

## Quick start

To run the [behavior tests](CONTRIBUTING.md#behavior-tests) without bootstrapping Rattle, use `python3 tools/test_behavior.py --frameworks`. For a verified build, follow the steps below.

Use Linux x86-64 and Python 3.10 or later. Clone Certus and [Rattle](https://github.com/anthropics/rattle) into the same parent directory. These commands select the Rattle revision used for testing.

```sh
git clone https://github.com/relationalproof/certus.git
git clone https://github.com/anthropics/rattle.git
git -C rattle checkout --detach 3237c1496bb7566637d2bacf51c67d8c984d4e56
cd certus
```

Follow the [Rattle build instructions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source) to bootstrap the toolchain. Allow several hours for the initial bootstrap. Install Bazelisk as `bazel` on your `PATH`. Certus uses `BAZEL` if set, then `../rattle/rattle/build/bazel` if available, then `bazel` on your `PATH`. The first build checks the standard library proofs.

From the Certus directory, build the runtime and try a few queries.

```sh
./build.sh
./certus fetch https://example.com --markdown
./certus fetch https://www.python.org/ --select 'a[href]' --attr href
./certus fetch https://example.com/ --select 'p' --json
```

Run `./certus mcp` to serve `certus_fetch` over stdio. Add `--session` to enable `certus_session`. See the [MCP configuration example](transport/README.md#mcp).

### Independent offline jobs

Run `./certus batch < demo/batch.jsonl` to process local HTML documents with four prewarmed workers. Each input line gets a fresh session. Replies carry the input line number and can arrive out of order. See the [batch protocol and CLI benchmark](transport/BATCH.md) for examples, limits, and optional offline JavaScript.

### Persistent sessions

Run `python3 demo/session.py` to visit the Python website, find the About link, follow it, and check that the previous snapshot has expired. This demo requires network access. Run `python3 bench/session.py` offline to compare a persistent DOM with starting a parser for each operation.

### Optional JavaScript support

The first build with `--js` downloads a pinned QuickJS release and builds the regular and offline batch workers with a C compiler. The demos use local HTML. Two intentional errors exercise stale references and rollback.

```sh
./build.sh --js
./certus session --js < demo/events.jsonl
./certus session --js < demo/javascript.jsonl
./check.sh --js
python3 bench/events.py
```

Use `./certus session --js` or `./certus mcp --session --js` to enable script operations. QuickJS keeps its state on the same page. Use `--js=fresh` to start a new environment for each call. Page scripts run only when you call `runScripts`. In persistent mode, call `tick` to advance virtual time and run due callbacks.

**Use trusted test content only.** The workers run in separate processes with the host user's privileges.

### Optional JavaScript networking

Run `python3 demo/resources.py` for an offline example that loads an external script, requests JSON, and updates the DOM. The next command contacts PyPI and runs only the JavaScript supplied in the [demo](demo/fetch.jsonl). Script networking requires `--js-network` in addition to `--js`.

```sh
./certus session --js --js-network < demo/fetch.jsonl
```

## Components and benchmarks

In the [100-site holdout](bench/HOLDOUT.md), Certus downloaded 83 pages. All 32 ordered CSS queries, link output, and normalized text agreed with Chromium on **75 of 83 downloads (90.4%)**, or **75 of 100 attempts**. Ordered results matched in 1,858 of 1,952 cases where either parser found a match (95.2%). This tests initial HTML with scripts disabled. Two matches contained an empty body or a verification prompt.

After the parser fixes, the [regression replay](bench/HOLDOUT.md#replay-after-parser-fixes) matched all 83 cached pages and all 34 [development pages](bench/COMPATIBILITY.md) on the measured properties. Across the 83 pages the median per-page change in parse time was +3.6% in a paired run.

In the [JavaScript compatibility benchmark](bench/DYNAMIC.md), Certus matched Chromium on **12 of 12** offline application scenarios, up from 8. A separate interaction probe matched on all 83 cached documents with site scripts disabled. These cases cover a small DOM and Fetch subset.

In a separate [frontend framework benchmark](bench/FRAMEWORKS.md), Certus went from 0 to **12 of 12** matches with Chromium. Preact, Vue, and React each rendered a counter, handled a click, updated a keyed list, and hydrated matching HTML while preserving the original button and rows. The tests use pinned production bundles and a small offline application.

In the [offline performance replay](bench/FRAMEWORK-PERFORMANCE.md), median startup to the first JavaScript result took **60.12 ms in Certus and 140.58 ms in Chromium**. Median process-tree PSS after mounting the counter was **11.00 MiB and 167.54 MiB**, respectively. With DOM caching and batched construction, all three frameworks completed the 64-row list test within the 128-request budget. Chromium mounted those lists faster.

The [append benchmark](bench/APPEND.md) measured 1,024 adjacent rows built directly in the Rattle arena at **0.156 ms**, down from 33.061 ms. In that run, the largest completed framework lists were 128 rows for Preact and Vue and 64 for React.

With [batched DOM edits](bench/MUTATIONS.md), Preact, Vue, and React each mounted **1,024 rows**, moved and inserted a row, then removed a row. Certus completed **315 of 315** trials across five sizes within 128 bridge requests per evaluation. Chromium had lower median times for all three operations at 1,024 rows.

The [paired subtree benchmark](bench/REORDER.md) measured the effect of moving consecutive subtrees together in Rattle. At 1,024 rows, median React mount time fell from 36.755 to **20.334 ms**. The median time to move one row and insert another fell from 48.552 to **37.236 ms**. Chromium took 5.427 and 5.918 ms, respectively. Preact and Vue did not use the new paths.

The [QuickJS cache benchmark](bench/CACHE.md) measured 1,023 consecutive DOM moves at **1.591 ms**, down from 3.194 ms. In a separate 1,024-row React test on one CPU, the worker used 4.3% less median CPU time for the move and insertion. End-to-end latency varied across pairs.

In the [execution profile](bench/EXECUTION.md), rotating the same 1,024 React rows in opposite directions took **46.021 ms** of worker CPU for last to first and **10.452 ms** for first to last. React issued 1,023 appends in one direction and one in the other. The report also compares QuickJS and Node.js V8 on four JavaScript loops without DOM calls.

In the [sibling navigation benchmark](bench/SIBLINGS.md), a repeated walk over 1,024 siblings used **0.262 ms** of worker CPU, down from 1.528 ms. Median Preact CPU for a move and insertion fell by 20.7% in one run and 17.6% in a repeat. React took slightly longer in both runs. A separate probe traced 523,776 steps through React's own Fiber tree during that update.

In the [QuickJS and Node V8 experiment](bench/ENGINES.md), QuickJS started faster in all 105 pairs. Node V8 finished five consecutive React rotation cycles at 1,024 rows in **174.573 ms** including startup, compared with 392.190 ms for QuickJS. In a separate run with memory sampling, the Node worker used 5.6 times as much proportional memory after five cycles. V8 is limited to trusted offline benchmarks. Certus uses QuickJS for JavaScript sessions.

The [React inbox benchmark](bench/SPA.md) checked hydration, search, filtering, pagination, local edits, and form handling in **126 offline sessions**. With 4,800 tickets and eight rows per page, the eleven interactions took a median of 33.332 ms on Certus QuickJS, 42.363 ms on the Node V8 prototype, and 53.135 ms on Chromium. These times include automation round trips and exclude startup and hydration.

In the [concurrent session benchmark](bench/CONCURRENCY.md), Certus and Chromium each completed all 1,281 offline sessions. At 16 concurrent sessions, Certus completed **20.54 sessions/s** with 178 MiB of total proportional memory. Chromium completed 12.64 sessions/s with 501 MiB. At 32 sessions Chromium finished the interactions faster once all pages were ready, while Certus finished most full batches sooner.

In the [sustained load experiment](bench/SUSTAINED.md), four prewarmed Python workers with a fresh Rattle session per job completed **25.69 jobs/s** with 326 ms p99 latency. Fresh processes completed 12.62 jobs/s with 587 ms p99 latency. The [batch command](transport/BATCH.md) uses this lifecycle for independent offline jobs. Reusing a session across documents retains cookies and the remaining click budget.

The [pool profile](bench/POOL-PROFILE.md) measured 565 synchronous bridge calls per offline inbox job. At 32 workers those calls occupied **890 ms of the average 1,584 ms** in the slowest 5% of profiled jobs. That interval includes scheduling delays.

With [cached selectors and batched text reads](bench/BRIDGE.md), the same inbox job made **357 bridge requests**, down from 565. Application work saved 28 requests and state checks saved 180. The Python adapter and its children used less CPU in 38 of 40 paired runs on one logical processor.

With [batched sibling edits](bench/EDITS.md), React sent **80 list edits in seven requests**. Application traffic fell from 240 to 167 requests per inbox job. The expanded operation order, write counts, and snapshot epochs matched across all 29 JavaScript evaluations. Throughput rose at 4 and 32 workers but fell at 16 workers in both the initial run and a follow-up.

The [16-worker profile](bench/EDIT-PROFILE.md) measured **2.24 ms per job** for grouped list commands, down from 8.23 ms for individual commands. Scheduler waits grew in separate runs. When the four versions ran together, they finished within two jobs of one another.

With [bounded subtree reads](bench/HYDRATION.md), the inbox needed **20 bridge requests during hydration**, down from 74. Median hydration time fell from 5.897 to 4.038 ms in 40 pairs on one logical CPU. Median CPU time for the full job changed by less than 1%.

In the [QuickJS startup experiment](bench/STARTUP.md), precompiling the DOM bootstrap and two React bundles reduced median full job CPU by **20.8% and 24.4%** in two single-CPU runs. Compiling React DOM accounted for most of the savings. Only the offline benchmark worker embeds these scripts.

In the [100-site script reuse study](bench/SCRIPT-REUSE.md), only four of 200 first-pass script inputs matched bytes from a different origin. On a second visit within a minute, **181 of 184** matched earlier bytes at the same origin. A 12 MiB cache model saved 40.1% of script preparation CPU across both passes. An 8 MiB model cost 6.7% extra in the same visit order.

The [offline batch cache](transport/BATCH.md#experimental-bytecode-cache) shares up to 12 MiB of compiled scripts and their keys between workers in a trusted batch. In [two React inbox runs](bench/BATCH-CACHE.md), throughput rose by **22.1% and 15.8%** with one worker and fell by **10.5% and 14.9%** with 32 workers. The cache is off by default. In a [Linux transport comparison](bench/IPC.md), sealed memory improved on pipe throughput at 16 workers and reduced it at 32. Direct source execution led at both widths.

The [worker-local cache](bench/LOCAL-CACHE.md) reduced median service time after the first job on each worker. With 96 jobs per batch, repeated compilation increased startup costs. At 32 workers, throughput fell **18.5% and 17.2%** compared with direct source execution.

In the [longer batch comparison](bench/CACHE-THROUGHPUT.md), local caching improved aggregate throughput over source by **9.0% at 384 jobs** and **6.9% at 1,536 jobs** with 16 workers. With 32 workers, local caching trailed source at all three tested sizes. Shared memfd led at 1,536 jobs.

The [hybrid cache](bench/HYBRID-CACHE.md) lets workers retain references to shared bytecode. At 32 workers, 132 descriptors pointed to four files, saving about 18 MiB of live memory compared with local caching. Hybrid led in throughput at 16 workers and 384 jobs. Shared memfd led at both worker counts for 1,536 jobs.

In the [100-site cache replay](bench/SITE-CACHE.md), all four modes produced identical results and errors. Of 83 saved pages, 23 completed the offline script and DOM steps, including 11 with no scripts. In a separate script preparation test, shared memfd served **102 of 106** eligible scripts on immediate revisits and **zero** after a full sweep. Direct source execution was faster across both visits in the median paired comparison.

The `./certus` Python entry point calls three Rattle executables built with O3 optimization. The build checks the proofs and compares each executable with its Rattle verdict.

| Component | What it does |
| --- | --- |
| [Persistent sessions](transport/SESSION.md) | Keep the DOM, cookies, and action budget across `navigate → snapshot → query → click`. |
| [QuickJS and the event loop](js/README.md) | Preserve variables, element objects, listeners, promises, and timers on a page. Roll back the DOM and reset JavaScript on script failure. |
| [Fetch and external scripts](js/RESOURCES.md) | Allow opt-in, same-origin GET requests without cookies and use JSON responses to update the DOM. |
| [Page fetching and MCP](transport/README.md) | Share a Python worker for DNS, HTTP, and TLS across both interfaces. |
| [Network policy](policy/README.md) | Check address sets, schemes, ports, and redirects before connecting. |
| [CSS queries and extraction](query/README.md) | Support `query`, `query-all`, `attr`, `text`, and `markdown`. |
| [HTML tokenizer and DOM arena](html/README.md) | Store elements, text spans, and parent links. Pass node IDs to the action engine. See the [real-page benchmarks](html/README.md#real-page-benchmarks). |
| [Action engine](engine/src/lib.rt) | Check snapshot references and action budgets. See the [replay benchmark](#action-benchmarks). |

The standalone parser supports a subset of HTML. Page scripts are disabled by default. The optional QuickJS worker implements a subset of the DOM. Layout and the Chrome DevTools Protocol (CDP) require an external browser.

## Offline tests and replay

```sh
./check.sh
echo '<main><h1>Certus</h1><a href="/docs">Guide</a></main>' | ./certus html markdown main
echo '2 2 snapshot click 1 0 replace 0 click 1 0 click 1 1 click 1 1' | ./certus replay
```

The HTML example prints a heading and a Markdown link. The replay example reports the in-memory duration as `replay_ns` on stderr and writes the following to stdout.

```text
+++-+-
epoch=1 budget=0
```

Each command produces `+` for success or `-` for denial. The fourth command fails because the node was replaced. The sixth fails because the click budget ran out.

Start each replay with the node count (0 to 1,048,576) and initial budget (`u64`). Separate commands with spaces or newlines. Each invocation starts a new session. Slots are zero-indexed.

| Command | Effect |
| --- | --- |
| `snapshot` | Advance the epoch, copy the entire generation table, and invalidate the previous snapshot. |
| `replace I` | Replace the node in slot I and increment only its generation. |
| `click E I` | Check slot I against snapshot E. Charge one click on success. |
| `navigate` | Advance the epoch and deactivate the snapshot. Take another snapshot before clicking. |

Every slot represents an allocated, actionable node. An increment at the `u64` limit fails without changing state. The two generation tables use 16 bytes per slot in total. Replay also stores the input, commands, and decisions.

## Action engine proofs

All eight functions in the [action engine](engine/src/lib.rt) are `total`. Their contracts specify return values and mutable state using the [AnTT specification](engine/specs/Lib.antt). The [composition proofs](engine/proofs/Lib.antt) check the following properties.

| Theorem | Guarantee |
| --- | --- |
| `available` | Immediately after a successful snapshot, a click on a valid slot succeeds if budget remains. |
| `exact_target` | Authorization requires a matching nonzero epoch, a valid slot, and matching generations. It spends exactly one click. |
| `denied`, `exhausted` | Denial preserves the budget. A zero budget prevents authorization. |
| `monotone`, `no_revival` | Once a successful replacement invalidates a reference, no finite sequence of replacement attempts can revive it. |
| `independent`, `renewed` | Replacing another slot leaves the reference intact. A new snapshot invalidates the previous epoch. |
| `after_document_edit` | When the current epoch exceeds the reference epoch, any pair of new node and snapshot tables rejects the old click and preserves the budget. |
| `fresh_handle` | A successful allocation exceeds the supplied handle counter and never exceeds 1,048,576. |
| `reject_cycle` | The parent check rejects every position inside the supplied inclusive subtree range. |

`./check.sh` builds whole-program O3 executables, compares them with the Rattle verdicts, and runs boundary tests and 32 randomized traces of 4,096 steps each. An independent [Python model](tests/model.py) tracks which slots changed after each snapshot and checks every decision and final state. [Mutation tests](tests/mutations.py) remove individual checks or updates in temporary packages. The verifier must reject each broken return contract. Cases include epoch and generation checks, budget consumption, reading the frozen copy, and incrementing generations.

The proofs cover decisions on tables. Callers must report replacements, invalidate snapshots on navigation, and recheck identity at dispatch. Tests cover CLI parsing, dispatch, the navigation flag, browser integration, and click effects. End-to-end correctness remains unproven. A node can keep its identity while its text or handlers change. Epochs are predictable and must never serve as credentials. Rattle is a research preview with a documented [trust model and resource limits](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md). Use Certus for controlled experiments.

## Chromium demo

The [demo](demo/browser.cjs) replaces a Buy button with a Delete button at the same position with the same ID. Playwright compares native node objects and reports replacements to Certus. Each request replays the command prefix. After authorization, the demo synchronously rechecks object identity and dispatches a DOM click. Expect the events Buy, Next, Next. This example monitors two fixed buttons and does not generalize to arbitrary pages.

Tested with Node.js 26, Playwright 1.58.2, and the matching Chromium build.

```sh
npm install --prefix .work --no-save playwright@1.58.2
.work/node_modules/.bin/playwright install chromium
NODE_PATH="$PWD/.work/node_modules" node demo/browser.cjs
```

## Action benchmarks

The [raw results](bench/results.json) compare Rattle `3237c1496` at O3 with Rust 1.100.1 at O3 using fat LTO and x86-64-v3. Runs used logical CPU 14 on an AMD Ryzen AI Max+ 395. Each workload had one warm-up per implementation and 21 timed runs each, alternating order. Values are median nanoseconds per step or cycle, with the interquartile range in parentheses.

| Workload | Rattle | Rust | Difference in median time |
| --- | ---: | ---: | ---: |
| 4,096 slots, mostly valid clicks, per step | 4.40 (3.80–4.95) | 4.15 (3.69–4.59) | +6% |
| 4,096 slots, mixed, per step | 6.36 (5.89–8.40) | 5.58 (4.80–5.85) | +14% |
| 65,536 slots, mixed, per step | 12.16 (10.41–14.59) | 10.75 (9.14–12.19) | +13% |
| 4,096 slots, replace → snapshot → click, per cycle | 304.96 (291.10–320.55) | 454.92 (445.70–472.22) | −33% |

The first three workloads each run one million steps. The first takes one snapshot, then clicks random valid slots. Mixed traces take a snapshot every 2,048 steps. Of the remaining steps, about 30% replace a node, 10% use an old epoch, and 60% use the current epoch. A current epoch can still reference a replaced node. The final workload runs 32,768 three-step cycles and copies 32 KiB per snapshot. Multiply the per-step JSON values by three for the cycle times.

The [benchmark script](bench/run.py) strips Rattle annotations and contracts from the same `.rt` source to generate the Rust baseline. It checks both outputs against the Python model. Timing covers dispatch, table operations, and writes to the decision buffer. It excludes startup, text parsing, initialization, and output. Other host activity added variability to short runs. These in-memory results cannot predict throughput for Obscura, Chromium, or live pages.

```sh
# With rustc on PATH, you can also run python3 bench/run.py directly.
mise x rust@1.100.1 -- python3 bench/run.py --cpu 14 --out .work/results.json
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the CI test environment, local proof checks, and benchmark reporting guidelines.

## License

Certus is licensed under the [Apache License, Version 2.0](LICENSE).
