# Frontend framework compatibility

On December 19, 2026, Certus matched Chromium on **12 of 12** offline scenarios, up from **0 of 12**. Each framework runs the same counter and keyed list using its unmodified production distribution. A match means the observed text, row order, and node identity checks passed. This benchmark measures behavior only. See the [separate performance measurements](FRAMEWORK-PERFORMANCE.md) for startup, memory, click latency, and list scaling.

| Framework | Initial render | Click update | Keyed list edits | Hydration and click | First run → replay |
| --- | --- | --- | --- | --- | --- |
| Preact 10.26.4 | Pass | Pass | Pass | Pass | 0/4 → 4/4 |
| Vue 3.5.13 | Pass | Pass | Pass | Pass | 0/4 → 4/4 |
| React and React DOM 18.3.1 | Pass | Pass | Pass | Pass | 0/4 → 4/4 |

[Application](frameworks/app.cjs) · [Chromium runner](frameworks/run.cjs) · [Certus runner](frameworks/run.py) · [First run](frameworks/baseline.json) · [Replay](frameworks/replay.json) · [Regression tests](frameworks/app.test.cjs)

## What each scenario checks

Each case uses a fresh Chromium page and a fresh persistent Certus session. Script networking is disabled. The runner loads local bundles and executes the same application and observation steps in both engines. Chromium has to produce the expected observations before Certus can score a match. An exception, pending Certus promise, missing observation, or differing value fails the case.

1. **Initial render** mounts into an empty container and checks the button text `Count 0` and rows A, B.
2. **Click update** clicks the button and checks `Count 1`, the same button, and both original rows.
3. **Keyed list edits** changes A, B to B, C, A and then C, A. It checks order after each change and retains references to the original button and rows A and B to detect replacement while they remain present.
4. **Hydration and click** starts from matching, hand-written HTML. The test saves the button and row objects before hydration, checks that the framework reuses them, then clicks the button and checks the update and identities again.

The React application uses `flushSync` around actions. The runner lets Chromium process a zero-delay timer and advances the Certus virtual clock by zero after library loads and actions. Results cover these checkpoints. They leave asynchronous scheduling under load, framework-generated server markup, mismatch recovery, module loading, layout, and production site scripts untested.

## What changed

The [first run](https://github.com/relationalproof/certus/commit/e1559b8) exposed missing node creation and traversal in Preact. Vue stopped at an undefined `SVGElement` and React stopped at an undefined `self`. These were the first visible failures. Fixing them exposed additional calls during mounting and updates.

- The [tree editor](https://github.com/relationalproof/certus/commit/cac615f) can insert before a sibling, detach a child, and reuse the same subtree later.
- [Text nodes and traversal](https://github.com/relationalproof/certus/commit/3f6ddce) expose stable node objects, child order, and sibling links. Frameworks can store their own metadata on those objects.
- [HTML namespaces, globals, and handlers](https://github.com/relationalproof/certus/commit/7e60721) enabled all four Preact and React cases and Vue hydration. The remaining three Vue cases passed after [attribute removal and data attribute writes](https://github.com/relationalproof/certus/commit/e18813e).

Both reports record SHA-256 digests. The tests check the same application, runners, production bundles, and reference observations across runs. The [DOM API guide](../js/README.md#dom-api-and-consistency) describes the supported subset. The [plain JavaScript benchmark](DYNAMIC.md) separately covers events, Fetch, and a local probe on cached HTML.

## Reproduce the comparison

Use the [Rattle build setup](../README.md#quick-start) and Node.js with npm. The reports used Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. Setup downloads dependencies and Chromium. The comparison itself runs offline.

```sh
./build.sh --js
npm ci --prefix bench/frameworks --ignore-scripts --no-audit --no-fund
bench/frameworks/node_modules/.bin/playwright install chromium
node --test bench/frameworks/app.test.cjs
node bench/frameworks/run.cjs
```

The final command writes `.work/framework-results.json` and prints each result. A Certus mismatch is recorded in the report. The [CI job](../.github/workflows/behavior.yml) runs the tests against the recorded Chromium observations using temporary Rust and QuickJS binaries. Only the full comparison launches Chromium.
