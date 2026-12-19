# JavaScript compatibility with Chromium

On December 19, 2026, Certus matched Chromium on **8 of 12** small application scenarios. A separate interaction probe matched on **83 of 83** cached HTML documents. The probe uses the same local program on each document. Site scripts stay disabled, so these results cannot predict how many production applications will run.

[Scenario definitions](dynamic.cjs) · [Certus runner](dynamic.py) · [Recorded results](dynamic-results.json) · [Tests](dynamic.test.cjs)

## Application scenarios

Each scenario starts with fresh server-rendered markup containing a button and a counter. The same trusted functions run in a new Chromium page and a new persistent Certus session. A scenario passes when all observed return values and the number of resource requests agree. A script error or a pending promise fails the scenario. Chromium must first produce the expected values and request count, or the run stops.

| Group | Matches | Matched behavior | First unsupported operation |
| --- | ---: | --- | --- |
| DOM updates | 2/3 | Text and class changes, subtree replacement | Add a class through `classList` |
| Event dispatch | 2/3 | Bubbling with a one-time listener, canceling a custom event | Register a capture listener |
| Asynchronous Fetch | 2/3 | Read JSON after a microtask, resolve two requests with `Promise.all` | Construct a `Request` object |
| Hydration | 2/3 | Attach a counter to existing nodes, retain a listener after a data refresh | Create a replacement element to repair a mismatch |

The hydration cases use plain JavaScript. One initializes a counter from a server-supplied attribute and checks the sequence 2, 3, 4 across three calls. Another reuses the same element after fetching new data and tests the listener on a later turn. These checks leave framework bootstrapping, module loading, reconciliation, and rendering untested.

Certus uses the [fixture resource worker](../demo/resources.py) for same-origin JSON. Chromium intercepts requests for the same origin. Both receive the same JSON values. Neither contacts a public site. Request counts exclude the initial HTML. The test measures observable behavior and leaves response timing and network scheduling unscored.

## Interaction on cached pages

The [100-site capture](HOLDOUT.md) supplied 83 HTML responses. The 17 failed downloads remain in the results with their original errors. Every body digest matches the static replay. The benchmark loads each document into Certus without calling `runScripts`. Chromium uses an inert document with external requests blocked.

1. Count the `h1` elements. Attach a delegated custom event listener to the body.
2. On a second turn, dispatch a bubbling event from the first heading or the body if there is no heading. The listener sets the target's title. After a promise resolves, update the target's class and look it up again.
3. Compare the heading count, title, and element identity. The probe also requires zero resource requests.

The first heading was the target on 70 pages. The other 13 used the body, so those cases exercised a listener at the target without needing propagation. The empty NUS document and Booking.com verification prompt remain in the sample. A match on those pages says nothing about access to the underlying content.

## Reproduction

The [recorded benchmark](https://github.com/relationalproof/certus/commit/0595101) used the Rattle parser and QuickJS worker built with `./build.sh --js`, Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. The results include both executable digests, per-turn values, and error messages. Use the [build instructions](../README.md#quick-start) and [Playwright setup](../README.md#chromium-demo) first.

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
