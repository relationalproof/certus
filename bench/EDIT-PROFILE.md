# Profiling sibling edits at 16 workers

**Keep the 32-operation limit for now.** In the [previous comparison](EDITS.md#follow-up-at-16-workers), throughput fell at 16 workers despite lower CPU use on a single processor. In this run the seven grouped list commands took less CPU and less elapsed time than the 80 individual commands. The largest delays occurred elsewhere in the job, alongside high scheduler waits. The measurements leave the cause of the throughput loss open.

[Generated tables](frameworks/edit-profile-results.md) · [Separate windows](frameworks/edit-profile.json) · [Shared windows](frameworks/edit-mixed.json)

## How sensitive is the result to when each version runs?

The [driver](frameworks/edit-profile.cjs) ran 5,027 verified jobs across 40 windows on logical CPUs 0–15. Each job hydrated the [offline React inbox](SPA.md) with 4,800 tickets, performed eleven interactions, and passed twelve state checks and both isolation checks. The table uses only the ordinary QuickJS worker without timing probes.

| Cap | List commands per job | Separate windows, 16 lanes (jobs/s) | Shared windows, 4 lanes each (jobs) | Shared p99 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Single | 80 | 39.03 | 70 | 1,564 |
| 4 | 20 | 40.51 | 71 | 1,254 |
| 8 | 11 | 45.03 | 72 | 1,514 |
| 32 | 7 | 37.29 | 71 | 1,677 |

In separate windows the default cap lost 4.5% throughput against single edits, with lower throughput in three of four rounds. Even the same single-edit version varied from 90.82 to 17.86 jobs/s. The starting one-minute load average ranged from 45.25 to 113.66. Cap 8 led on aggregate but trailed single edits in the first round. No group contained more than 16 operations.

In the second experiment the four versions shared the same 16-worker pool. Each version occupied each lane once across four rounds. The default cap beat single edits once, tied twice, and lost once. All four totals were within two jobs of one another. These counts measure progress under contention. Each version ran on just four lanes, so these windows cannot predict throughput with all 16 lanes using one version. With only 70–72 observations per version, shared-window p99 is the maximum observed latency.

## Where did the time go?

In separately profiled windows, mean job time rose from 329.11 to 401.97 ms with the default cap. Within those jobs the mean total round trip for list edits **fell from 8.23 to 2.24 ms** and the Rattle CPU used for those edits fell from 0.46 to 0.17 ms. QuickJS runnable wait rose from 136.39 to 177.70 ms and Python runnable wait rose from 121.68 to 152.52 ms.

The slowest 5% of default-cap jobs averaged 1,679.53 ms. List edits accounted for 15.76 ms, including 0.26 ms of Rattle CPU. QuickJS and Python each spent more than 800 ms waiting to run. Those waits can overlap across processes and with bridge time. In shared windows the mean job time moved in the other direction, from 744.05 to 702.71 ms.

These results narrow the search. Time spent processing larger list commands cannot directly account for the observed delay. Scheduling pressure is a plausible contributor. A change in when processes wake each other could still matter. To test that explanation, repeat the separate windows on reserved cores and compare wake-up delays at the same offered load.

## Measurement boundaries

- The [original bootstrap](https://github.com/relationalproof/certus/commit/5be8cbf) sends individual list edits. The other three versions differ only in the queue limit. An untimed trace verifies the expanded commands, arguments, writes, epoch, node count and budget for all 29 turns. The target parent comes from the original trace. Detached construction is excluded from the list histogram.
- Each lane warmed up once per window. Admission continued for at least three seconds and 64 jobs across the pool, followed by a drain. Each cap occupied each position once per mode in the separate windows. Control and profile order alternated by round.
- The [probe](frameworks/edit_profile.py) records command count, total elapsed nanoseconds, total Rattle process CPU nanoseconds, and maximum elapsed nanoseconds per job and size. Two of 4,430 separate-window size records had zero measured CPU. Both remain in the results. The residual includes pipe I/O, Python framing, clock reads, and scheduling. These probes cost more per job when there are more commands.
- The [pool profile](POOL-PROFILE.md) defines the other clocks. Driver time includes the Node.js client and the outer pipes. Transfer covers the QuickJS bridge outside Python request handling. Page time includes all nested Rattle command round trips. The [report](frameworks/edit-profile-report.cjs) validates schedules, completion, profile counts, edit histograms, and interval bounds. Latency percentiles pool successful jobs by version and mode.

## Reproduce

Use Linux with the [benchmark revision](https://github.com/relationalproof/certus/commit/5835f6a) for both measurements. The first recording used its parent before the shared-window option was added. Run the report from a checkout that includes the report script. Adjust CPU affinity for your machine.

```sh
./build.sh --js
./bazelw build //js:certus_profile
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
mkdir -p .work
git show 5be8cbf:js/dom.js >.work/profile-single.js
git show 70c05da:js/dom.js >.work/profile-grouped.js
taskset -c 0-15 node bench/frameworks/edit-profile.cjs .work/profile-single.js .work/profile-grouped.js
taskset -c 0-15 node bench/frameworks/edit-profile.cjs .work/profile-single.js .work/profile-grouped.js --mixed
node bench/frameworks/edit-profile-report.cjs .work/edit-profile.json .work/edit-mixed.json
```
