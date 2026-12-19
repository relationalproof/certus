# JavaScript compatibility with Chromium

On December 19, 2026, Certus matched Chromium on **12 of 12** small application scenarios after the DOM and Fetch updates. The first run matched 8. A separate interaction probe matched on **83 of 83** cached HTML documents. The probe uses the same local program on each document. Site scripts stay disabled, so these results cannot predict how many production applications will run.

[Scenario definitions](dynamic.cjs) · [Certus runner](dynamic.py) · [First run](dynamic-results.json) · [Replay](dynamic-replay.json) · [Tests](dynamic.test.cjs)

## Application scenarios

Each scenario starts with fresh server-rendered markup containing a button and a counter. The same trusted functions run in a new Chromium page and a new persistent Certus session. A scenario passes when all observed return values and the number of resource requests agree. A script error or a pending promise fails the scenario. Chromium must first produce the expected values and request count, or the run stops.

| Group | First run | Replay | Newly matched behavior |
| --- | ---: | ---: | --- |
| DOM updates | 2/3 | 3/3 | Add a class through `classList` |
| Event dispatch | 2/3 | 3/3 | Register a capture listener |
| Asynchronous Fetch | 2/3 | 3/3 | Construct a `Request` object and fetch JSON |
| Hydration | 2/3 | 3/3 | Create a replacement element to repair a mismatch |

The [replay](https://github.com/relationalproof/certus/commit/a33b2ad) kept all 12 Chromium reference results and request counts unchanged. All 83 snapshot digests and probe outputs matched the first run. The 17 download failures were carried forward. No sites were fetched again.

The [subtree test](dynamic.test.cjs) also ran 96 seeded moves and replacements in one persistent session and checked each turn against Chromium. It compared element order, identity, parents, connectivity, and text. A second 96-turn test now compares insertion, removal, and text edits across connected and detached parents, including sibling links and empty strings. Both tests are separate from the 12 scenarios. [Transaction tests](../tests/test_dom_edits.py) cover cycles, reattachment, rollback, and stale clicks.

The hydration cases use plain JavaScript. One initializes a counter from a server-supplied attribute and checks the sequence 2, 3, 4 across three calls. Another reuses the same element after fetching new data and tests the listener on a later turn. The separate [framework benchmark](FRAMEWORKS.md) exercises startup, rendering, keyed updates, and hydration in Preact, Vue, and React.

Certus uses the [fixture resource worker](../demo/resources.py) for same-origin JSON. Chromium intercepts requests for the same origin. Both receive the same JSON values. Neither contacts a public site. Request counts exclude the initial HTML. The test measures observable behavior and leaves response timing and network scheduling unscored.

## Interaction on cached pages

The [100-site capture](HOLDOUT.md) supplied 83 HTML responses. The 17 failed downloads remain in the results with their original errors. Every body digest matches the static replay. The benchmark loads each document into Certus without calling `runScripts`. Chromium uses an inert document with external requests blocked.

1. Count the `h1` elements. Attach a delegated custom event listener to the body.
2. On a second turn, dispatch a bubbling event from the first heading or the body if there is no heading. The listener sets the target's title. After a promise resolves, update the target's class and look it up again.
3. Compare the heading count, title, and element identity. The probe also requires zero resource requests.

The first heading was the target on 70 pages. The other 13 used the body, so those cases exercised a listener at the target without needing propagation. The empty NUS document and Booking.com verification prompt remain in the sample. A match on those pages says nothing about access to the underlying content.

## Reproduction

The [first benchmark](https://github.com/relationalproof/certus/commit/0595101) used the Rattle parser and QuickJS worker built with `./build.sh --js`, Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. Both reports include executable digests and per-turn results or errors. The replay also records hashes of the DOM and network scripts and the Python bridge. The worker loads these files at runtime, so its executable digest alone cannot identify their versions. Use the [build instructions](../README.md#quick-start) and [Playwright setup](../README.md#chromium-demo) first.

Run the application scenarios without any capture.

```sh
./build.sh --js
export NODE_PATH="$PWD/.work/node_modules"
node --test bench/dynamic.test.cjs
node bench/dynamic.cjs
```

To include the snapshot probe, use an existing [holdout capture](HOLDOUT.md#reproduce-the-report) and run the following command in the same shell.

```sh
node bench/dynamic.cjs --holdout
```

Each invocation writes `.work/dynamic-results.json`. The optional snapshot probe verifies the local manifest and hashes before use. Compare the digests with the published report before comparing runs. A new live capture can contain different HTML. Only use trusted benchmark code. The [QuickJS worker](../js/README.md#runtime-limits) has resource limits and lacks a full OS sandbox.
