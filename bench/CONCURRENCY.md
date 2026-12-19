# Concurrent browser sessions

**Certus reached its highest measured throughput at 16 concurrent sessions, completing 20.54 React inbox workflows per second.** At 32 sessions, Certus still finished most full batches sooner, but Chromium handled the synchronized interactions faster once the pages were ready.

[Full timing and memory tables](frameworks/concurrency-results.md) · [Raw batches](frameworks/concurrency.json) · [Inbox workload](SPA.md)

## Results

Both engines completed **1,281 of 1,281 sessions** across 21 rounds at each of five concurrency levels. All 30,744 state checks passed. The observed failure rate was 0% for each engine at every level. This sample cannot establish the failure rate for other sites or sustained traffic.

| Concurrent sessions | Certus sessions/s | Chromium sessions/s | Certus p95 (ms) | Chromium p95 (ms) | Certus PSS (MiB) | Chromium PSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 7.03 | 3.63 | 197 | 442 | 12.53 | 190.94 |
| 4 | 16.33 | 7.71 | 351 | 875 | 46.16 | 254.95 |
| 8 | 16.48 | 9.99 | 862 | 1,191 | 90.45 | 336.51 |
| 16 | 20.54 | 12.64 | 1,254 | 2,008 | 178.16 | 501.20 |
| 32 | 17.53 | 13.63 | 3,119 | 4,083 | 352.39 | 834.08 |

The p95 values measure individual sessions from the common batch start through their final check. PSS is the median for the whole batch. At 16 sessions Certus completed 1.63 times as many workflows per second as Chromium and used about 36% of its proportional memory.

**For this workload, try four concurrent sessions for lower latency or 16 for throughput.** Moving from four to eight gave Certus little additional throughput and more than doubled p95 latency. Going from 16 to 32 reduced throughput by about 15% and increased p95 from 1.25 to 3.12 seconds. These are starting points for testing on similar hardware. The shared host's one-minute load average ranged from 59.27 to 106.38, so the measurements include contention from other work.

## Why the result changes at 32 sessions

The time spent waiting for all pages to become ready matters for short sessions. At 32 concurrent sessions, Certus reached the synchronized release sooner in 20 of 21 pairs and finished the entire batch sooner in 16. **After release, Chromium finished sooner in 14 of 21 pairs.**

| 32 concurrent sessions | Certus | Chromium |
| --- | ---: | ---: |
| Median time to verified hydration per session | 556 ms | 1,315 ms |
| Median time for eleven interactions after release | 701 ms | 458 ms |
| p95 time for eleven interactions after release | 2,214 ms | 1,588 ms |
| Completed workflows/s after release | 28.29 | 38.74 |
| Median PSS per open session | 11.01 MiB | 26.07 MiB |

For a pool of already open pages, the post-release figures are more relevant than the cold batch totals. The test includes one workflow per page. It does not isolate the contributions of the driver, operating system scheduler, JavaScript workers, or DOM bridge to the slowdown.

The [sustained load experiment](SUSTAINED.md) follows up with immediate replacement jobs and three Certus worker lifecycles. It reports p99 latency and memory changes, including a longer run with 32 workers.

## What runs together

The [driver](frameworks/concurrency.cjs) launches one batch at a time. Each session hydrates the [React inbox](SPA.md) with 4,800 local tickets and eight visible rows. It searches, filters, changes pages, stars a ticket, tries an empty submission, types and saves a note, returns to the edited page, and tests an empty search and reset. Each session must pass all 12 state and identity checks.

- **Certus** starts an independent [Python adapter](frameworks/worker.py), Rattle page, and standard QuickJS worker per session. The adapter uses the ordinary session and bridge without the CPU probes or the extra imports of the [engine experiment](ENGINES.md).
- **Chromium** launches one fresh headless browser per batch. Each session creates a fresh page in its own offline browser context with service workers blocked. This lets the sessions share the browser process and its fixed costs.

The [coordinator](frameworks/burst.cjs) starts a monotonic clock before launch. It dispatches all sessions without waiting for any one to finish. Each session loads the supplied HTML, completes an initial evaluation, loads the production React bundles, prepares the inbox, hydrates it, and verifies the initial state. Ready sessions wait for the rest of the batch. The driver releases them together once every session is ready or has failed during startup.

After release, each session runs its own eleven interactions in order. Every action includes an independent observation before the next action. A fast page can finish while others are still working. All pages stay open until the final result so the memory sample covers the entire batch.

## Reading the measurements

- **Throughput** divides the number of successful sessions by the sum of batch durations. Each duration runs from a cold launch through the last checked result or failure. The denominator includes time lost to failures. The separate interaction rate starts at the synchronized release and counts completed eleven-action workflows per second.
- **Session latency** runs from the common start through that session's last check, including time spent waiting for the release. Ready time ends at its initial check. Interaction latency runs from release through its last check. The tables pool successful sessions at each width. Nearest-rank p95 uses the twentieth sorted value at width 1 and the 639th at width 32. Sessions in one batch share resources and delays.
- **Memory** sums proportional set size (PSS) from Linux `smaps_rollup` across all descendants of the Node.js driver. Shared pages contribute proportionally. The driver itself is excluded. This is a snapshot after the final check, before teardown. Per-session PSS divides the batch snapshot by its width. It includes a share of fixed browser costs and does not estimate the marginal cost of another page.
- **Failures** include launch and runtime errors, timeouts, limit violations, and incorrect results. A shared launch failure counts once per requested session. A failed page never blocks the other pages at the release point. Batches with a failed session omit the memory sample. An unreadable memory measurement or a cleanup error invalidates the run.

The clock includes driver round trips, scheduling, and validation. Memory collection and shutdown happen outside it. The [single-session experiment](SPA.md) timed phases separately and excluded checks, so its totals have different boundaries. These are finite batches with no replacement arrivals. They measure neither sustained service capacity nor visual rendering speed. The synthetic events and local data exclude native typing, network latency, and remote servers.

## Reproduction

The [measured revision](https://github.com/relationalproof/certus/commit/1d386db) used a shared AMD Ryzen AI Max+ 395 running Linux 7.2.15. Both engines used logical CPUs 0–15, one hardware thread on each of 16 physical cores. Affinity does not reserve those cores. The software was Rattle `3237c149`, QuickJS 2026-06-04, Python 3.14.10, Node.js 26.13.1, React and React DOM 18.3.1, Playwright 1.58.2, and Chromium 145.0.7632.6.

One warm-up round ran each combination once. The following 21 rounds rotated the five batch widths and alternated which engine ran first at each width. The raw file records the one-minute system load before each batch. Run both engines on the same CPUs and compare results within a run.

Follow the [Rattle setup](../README.md#quick-start). On Linux, choose a CPU set available to your process. The full driver opens up to 32 local sessions concurrently.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
bench/frameworks/node_modules/.bin/playwright install chromium
node --test bench/frameworks/burst.test.cjs bench/frameworks/concurrency*.test.cjs
taskset -c 0-15 node bench/frameworks/concurrency.cjs
node bench/frameworks/concurrency-report.cjs .work/concurrency.json > .work/concurrency-results.md
```

Append `--smoke` to the driver command for one warm-up and one recorded round across all widths. This writes `.work/concurrency-smoke.json`. The [report generator](frameworks/concurrency-report.cjs) checks the full schedule, fixture digest, attempt counts, clocks, failure stages, and memory samples. Pass `bench/frameworks/concurrency.json` to reproduce the published tables. Tests exercise the live Certus workers, simulate failures, and reproduce the archive without timing thresholds.
