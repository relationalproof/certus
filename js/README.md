# QuickJS and the Rattle DOM

Each page has its own QuickJS environment. Variables, closures, listeners, promises, and timers can persist across operations. Rattle manages the DOM, snapshots, and click authorization. Use trusted HTML and scripts in a controlled environment. The QuickJS process has resource limits but lacks a full operating system sandbox.

Script networking is disabled by default. To request JSON or load same-origin external scripts, see [network permissions, Fetch, and benchmarks](RESOURCES.md).

## Run the demos

Run these commands from the repository root. You need Linux x86-64, a C compiler, and the Rattle toolchain. The [Bazel configuration](../MODULE.bazel) pins the upstream [QuickJS 2026-06-04](https://bellard.org/quickjs/) archive and its SHA-256 digest. The first JavaScript build downloads the source. The default `./build.sh` builds only the three Rattle tools.

```sh
./build.sh --js
./certus session --js < demo/events.jsonl
./certus session --js < demo/javascript.jsonl
./check.sh --js
python3 bench/events.py
```

The [event demo](../demo/events.jsonl) registers a button listener. The first click spends one unit of budget, updates the text, and schedules a 25 ms timer. Advancing 24 ms returns `timers: 0`. Advancing one more millisecond runs the timer and then its promise callback. The snapshot shows `done 1`. The final click intentionally reuses a stale reference and returns `stale-snapshot`. The IDs in the demo assume a new session. Use the epoch and ID returned by your own query.

The [nine-step offline demo](../demo/javascript.jsonl) illustrates how edits affect snapshots.

1. Load HTML containing an inline script and take a snapshot. The link reads `[Version 1](/v1)`. A query returns epoch 2 and ID 2.
2. Call `runScripts` to commit the text and href together. The epoch advances to 3. The next snapshot shows `[Version 2](/v2)`.
3. The link still has ID 2. Clicking with epoch 2 returns `stale-snapshot` without sending a request or spending a click.
4. The next script changes the text to `cancelled` and throws. The final snapshot still shows Version 2.

## CLI and MCP

Run `./certus session --js` and enter one JSON object per line. Each line produces one response. The [standard session operations](../transport/SESSION.md) remain available.

```jsonl
{"action":"load","html":"<main><p id='count'>41</p></main>"}
{"action":"evaluate","source":"const p = document.getElementById('count'); p.textContent = Number(p.textContent) + 1; p.textContent"}
{"action":"snapshot"}
```

The `evaluate` response has the string `"42"` in `value` and 1 in `writes`. The new Markdown snapshot also shows 42.

| Action | Behavior |
| --- | --- |
| `load(html)` | Load the supplied HTML at `about:blank` without reading local paths or automatically running scripts. |
| `evaluate(source)` | Execute code in the current page. Return the resolved value of a fulfilled promise. A pending promise returns `value: null` and `promisePending: true`. |
| `runScripts` | Collect classic scripts, run them in sequence in the page environment, and commit the batch together. Skip scripts with `src` by default. Add `--js-network` to load same-origin scripts. Skip modules and non-JavaScript types. |
| `tick(ms)` | Advance virtual time by an integer from 0 to 86,400,000 milliseconds. Run due callbacks and return the count in `timers`. Available only in persistent mode. |

### State and event order

- **Lifetime.** Both `--js` and `--js=page` use persistent mode. The first JavaScript operation starts the worker. Successful navigation, including reloading the same URL, stops the old process. A failed fetch preserves the previous environment. With `--js=fresh`, each call gets a clean environment and only committed DOM edits persist.
- **Page scripts.** Call `runScripts` explicitly to execute inline scripts. Repeated calls can register duplicate listeners or fail on duplicate global `let` or `const` declarations.
- **Microtasks.** The worker drains promises and `queueMicrotask` jobs after each script, event dispatch, and due timer callback. Keep a pending promise in a variable or closure to use it across operations. Read the variable with `evaluate` after `tick`.
- **Timers.** The manual clock starts at 0. Only `tick` advances it. It drives `setTimeout`, `setInterval`, `clearTimeout`, and `clearInterval`. Timers due at the same time run in registration order. `performance.now()` reads virtual time and `Date.now()` reads system time. There is no background scheduler.
- **Events.** Elements, `document`, and `window` support `addEventListener`, `removeEventListener`, `dispatchEvent`, `Event`, `CustomEvent`, bubbling, `once`, cancellation, and stopping propagation. Listeners must be functions. Capture listeners run from the window toward the target even for nonbubbling events. The target runs capture listeners first. Removal matches the callback and capture flag. Calling an element's `.click()` in a script dispatches a synthetic event without navigating or spending the session's click budget.
- **Session clicks.** Once a persistent worker is running, CLI and MCP clicks can target buttons and other elements. Rattle checks the snapshot and budget before dispatch. The result has `navigated: false` if a listener calls `preventDefault()`, the operation writes to the DOM, or the target lacks an href. Unmodified, uncanceled links still go through network policy. Listener failures after authorization consume the click.
- **Failure recovery.** Exceptions, unhandled promise rejections, resource limit violations, and worker failures cause Rattle to roll back DOM edits for the operation. QuickJS cannot restore its previous heap. Certus discards all page variables, listeners, and timers and reports `JS context reset`. The next script starts fresh. A click denied before authorization leaves JavaScript state intact.

This example preserves a pending promise across calls.

```jsonl
{"action":"load","html":"<p>Ready</p>"}
{"action":"evaluate","source":"const answer = new Promise(r => setTimeout(() => r(42), 10)); answer"}
{"action":"tick","ms":10}
{"action":"evaluate","source":"answer"}
```

Set `args` in the [MCP configuration](../transport/README.md#mcp) to `["mcp", "--session", "--js"]`. Pass the same JSON to `certus_session`. The stateless `certus_fetch` tool keeps its default behavior. After installing the demo SDK, run `NODE_PATH="$PWD/.work/node_modules" node demo/javascript.cjs` to repeat the offline demo with the official client.

## DOM API and consistency

- The [JavaScript API](dom.js) provides `document.querySelector`, `querySelectorAll`, and `getElementById`. The first two use the [supported CSS subset](../query/README.md#supported-selectors). `querySelectorAll` returns an array. `getElementById` accepts ASCII letters, digits, underscores, and hyphens.
- `document.createElement(name)` creates a detached HTML element. Names use up to 128 ASCII letters, digits, and hyphens and start with a letter. `createElementNS` accepts the HTML namespace only. Detached nodes keep their own attributes, text, and listeners. They stay outside document queries, snapshots, and click targets. Only connected edits count toward `writes` and advance the public epoch.
- `document.createTextNode(value)` creates a detached text node, including for an empty string. Read or write its `data`, `nodeValue`, or `textContent`. Text uses escaped storage and never becomes markup.
- Use `parentNode`, `parentElement`, `firstChild`, `lastChild`, `previousSibling`, `nextSibling`, `contains`, and `isConnected` to inspect nodes. Elements also expose `firstElementChild` and `nextElementSibling`. These two properties read one element at a time from the host and skip text nodes. `childNodes` returns a snapshot array of up to 1,024 direct children. Each node object can hold script-defined properties. Its handle stays private.
- `parent.appendChild(child)` moves a node to the end. `parent.insertBefore(child, reference)` accepts a direct child as the reference or `null` for append. `parent.removeChild(child)` detaches a direct child. `target.replaceWith(child)` accepts one node and preserves the displaced subtree for reuse. String arguments, multiple replacements, and inserting children into `script`, `style`, or `base` are unsupported.
- `self` and `window` refer to the page global. Nodes expose `ownerDocument`, `nodeName`, and `nodeType`. HTML elements expose `localName`, `tagName`, and `namespaceURI`. The worker exposes `SVGElement` for type checks but does not implement SVG. The `style` object is empty and read-only. `document.activeElement` returns the body when present. Focus changes and iframe browsing contexts are unsupported.
- Text inputs expose a live `value` initialized from the decoded markup or an empty string. Assignments strip line breaks, stay in the page heap, and leave the attribute and snapshot unchanged. Dispatch `input` explicitly to notify listeners. The shared `HTMLElement` prototype exposes the accessor, so `"value" in element` cannot identify form controls. Specialized input types, native form validation, and form submission are outside this subset.
- Event targets support function-valued `onclick`, `oninput`, and `onchange` properties. Assigning `null` clears the property handler. See the [framework benchmark](../bench/FRAMEWORKS.md) for examples of delegated and direct click handling.
- Each element has a live `classList` with indexed access, iteration, `add`, `remove`, `replace`, `toggle`, and `contains`. Class writes use the same transaction as other attribute edits.
- Elements expose `textContent`, `id`, `className`, `getAttribute`, `hasAttribute`, `setAttribute`, and `removeAttribute`. Writable attributes are `id`, `class`, `title`, `data-*`, and `href` on anchors. Removing an attribute clears every duplicate. Removing a missing attribute leaves the snapshot valid. Removing existing attributes from `base`, `script`, and `style` is unsupported. Writing an element's text replaces the subtree with plain text. Accessing descendants discarded by a `textContent` assignment fails the entire batch. Scripts cannot navigate directly or access cookies.
- The [Rattle editor](../parse/src/dom.rt) tracks surviving elements and text by stable internal IDs within a page. Replacing a subtree may shift later elements, but existing script references to those elements remain valid. Attribute edits append a rewritten start tag to the source buffer. Original bytes and edits share a 6 MiB limit. Detached trees stay in the arena. The node count and one-based script handles each have a limit of 1,048,576. Extensive editing may require a reload.
- The [session](../parse/src/session.rt) backs up the bytes, node table, and internal IDs before the first write. Read-only scripts preserve the snapshot. A successful batch with writes advances the epoch once. CLI and MCP callers need a new snapshot, while surviving JavaScript element objects keep their identity. Exceptions, limit violations, and early QuickJS exits restore the original DOM. Failure of the Rattle process itself ends the session.
- The [AnTT theorem](../engine/proofs/Lib.antt) `after_document_edit` assumes the current epoch exceeds the requested epoch. Under that condition, `dispatch` rejects the request without spending budget for any node table, snapshot table, slot, and budget. [Integration tests](../tests/test_javascript.py) cover commit, rollback, DOM editing, the interprocess protocol, and QuickJS. The handle and cycle proofs cover allocation and an inclusive range check. The editor computes subtree bounds and rebuilds parent links. [Tree edit tests](../tests/test_dom_edits.py) exercise these steps. End-to-end correctness remains unproven.

## DOM caching and construction batches

The QuickJS worker keeps page-local caches for tag names, attributes, child lists, parents, and connectivity. A node can cache missing attributes and short values up to 1,024 UTF-16 code units. The worker stops adding attribute entries once the node's property map reaches 16 entries. Writes invalidate the affected attribute. Returning a copy of each child list keeps caller edits to the array private.

The first uncached child-list read can fetch a complete subtree with up to 64 descendants, including text nodes. The `child-tree` reply carries stable handles, parent positions, and ASCII element names up to 128 bytes. The worker uses the existing node wrappers and caches empty lists for leaves. If the subtree or any name exceeds those bounds, the same request returns only the direct children. The 1,024-child limit still applies. The [snapshot tests](../tests/test_child_tree.py) check both formats, moved handles, and malformed replies.

Document queries cache up to 32 selectors, including misses. Each cached selector has at most 256 UTF-16 code units and 32 matches. Results store stable handles. Each `querySelectorAll` call returns a separate array. Attribute changes clear selector entries. Structural edits clear both the selector and text caches, including when a move has only been queued. A write known to affect only text can keep the selector entries because the supported selectors depend on elements and attributes.

The worker caches up to 64 `textContent` values of at most 1,024 UTF-16 code units. Text edits clear the entire text cache so ancestor reads stay current. For a new `querySelectorAll` lookup with 2–16 matches, Rattle can return short text values in the same reply as the handles. The group must fit within 128 descendant visits and 4,096 bytes of source text, with at most 1,024 decoded UTF-8 bytes per value. If any limit is exceeded, the host returns the handles alone. A group that previously supplied text can refresh it after an edit. All text comes from the same native reader used for individual requests.

Moves update known parent and child links. When a node changes parents, the worker invalidates connectivity for the entire cache. Moving a child within the same parent keeps its subtree connected or detached as before. Replacement clears the relationship caches. Overwriting element content can retire descendant handles. The worker discards affected cached links and clears the broader caches when the old subtree is unknown or includes elements. A failed turn discards the entire JavaScript heap. Navigation also starts a new heap.

A `build` request holds up to eight records. A record can create one element or text node, attach a new child, or group up to four elements with short text children. The worker groups adjacent element and text creations when the text fits in 512 UTF-16 code units. The first nonempty text assignment to an empty, unparented new element can also use this path. Each pair can include an attachment to an outer parent. Text above 4,096 code units uses an individual request. The bridge expands the records in allocation order into at most 64 creations and 128 total steps with a 128 KiB payload limit. A queued node keeps its JavaScript identity when Rattle assigns its persistent handle.

For nodes with persistent handles, the worker can group up to 32 consecutive appends to the same parent in an `append-many` request. It queues moves of direct children to the end of their parent. It can also queue an append of a parentless node when the destination has a complete cached path to another root within 32 nodes. Missing links, deeper paths, and possible cycles require an immediate host check. Rattle checks whether the requested handles form a consecutive run of direct children or detached roots preceding a detached root destination. If so, it moves the subtrees together and adjusts their parent indexes. Other groups use individual appends and resolve the handles again after each move. See the [paired subtree benchmark](../bench/REORDER.md).

An `edit-many` request groups one or more removals followed by zero or more appends to the same parent, with at most 32 child operations in total. Only known direct children with persistent handles qualify for queued removal. QuickJS updates the cached links immediately. A new removal after an append, a different parent, or a full group ends the batch. Rattle resolves the handles after each removal, validates the direct parent, then applies any appends. Connected edits still count individually. Failure at any point aborts the turn. The [protocol tests](../tests/test_dom_edit_groups.py) compare the resulting tree and write counts with sequential edits.

When consecutive children move to the end of the same parent, QuickJS also updates the cached child list in groups of up to 32. A read of that list, including through sibling properties, applies the pending moves before returning. A local read can do this without ending the host batch. The [QuickJS cache benchmark](../bench/CACHE.md) measures these updates separately from framework rendering.

`nextSibling` and `previousSibling` check the node's saved position against the current child list by object identity. If the position is stale or missing, the worker checks both ends first. An interior miss rebuilds positions for that list in one pass. With the parent and list cached, a valid position gives O(1) lookup. A rebuild costs O(n) and can recur after edits. The [sibling benchmark](../bench/SIBLINGS.md) covers repeated walks, moves, and framework rendering.

A host read or an edit outside the batch flushes pending construction and sibling edits first. The [worker](worker.c) also flushes before reporting a pending promise or returning a serialized result. This covers writes made by result getters. The [bridge](../transport/javascript.py) validates each step and sends one length-delimited frame to the [Rattle session](../parse/src/session.rt). Each new child can be attached once per construction frame. The normal tree checks, connected write count, and transaction rollback still apply.

The [cache tests](../tests/test_dom_cache.py) and [protocol tests](../tests/test_dom_batch.py) cover identity, stale handles, rollback, payload boundaries, and request limits. See the [list benchmark](../bench/MUTATIONS.md) for measured changes in bridge traffic and latency.

## Runtime limits

The [QuickJS worker](worker.c) links only the engine. It omits quickjs-libc, module loading, file access, and native socket APIs. It uses a [restricted message interface](../transport/javascript.py) for DOM access. The parent process forwards optional network operations to a separate worker. Layout, forms, and a complete DOM are outside the prototype's scope. See the [event and lifecycle tests](../tests/test_events.py). Run only trusted scripts in a controlled environment.

| Resource | Limit |
| --- | --- |
| QuickJS memory and stack | 16 MiB of memory and a 512 KiB stack |
| Execution | CPU interrupt checks at about 250 ms per turn and a 2-second worker communication deadline. The soft CPU limit adjusts for cumulative process time. Rattle commands have independent timeouts. |
| Event work | 1,024 microtasks per turn, 128 timer callbacks per tick, and 256 concurrent timers |
| Script batch | 256 KiB of source and 128 bridge requests, including inline script collection. Each `build`, `append-many`, `edit-many`, `child-tree`, or `lookup-text` batch counts as one request. Local cache hits require no request. |
| Selector | 1,024 matching elements per call |
| Communication | 64 KiB per CLI or MCP line, 1 MiB per worker message, and 64 KiB each for a single write value and JSON result |

## Compatibility with Chromium

The [JavaScript benchmark](../bench/DYNAMIC.md) checks DOM edits, event dispatch, asynchronous requests, and hydration on server-rendered markup. It also runs a local interaction probe on cached HTML with site scripts disabled.

## Persistent and fresh workers

Run `python3 bench/events.py`. The [benchmark](../bench/events.py) compares `--js=fresh` and `--js` in the same build using identical HTML and JavaScript on Linux x86-64 with Python 3.14.10 and QuickJS 2026-06-04. After one warm-up per mode, it alternates order over 101 runs and checks each output, write count, worker lifetime, and final snapshot.

The table shows microseconds for the 3,107-node page in the [December 19, 2026 samples](../bench/event-results.json). Timing starts at the Python operation and includes interprocess communication and DOM commit. Fresh mode creates and stops a worker on each call. Persistent mode reuses the warm-up worker. Both exclude networking, initial HTML loading, and outer CLI or MCP transport.

| Workload | Fresh median | Persistent median | Persistent p95 | Median speedup |
| --- | ---: | ---: | ---: | ---: |
| Compute 6 × 7 | 2,393 | 106 | 187 | 22.63× |
| Query 16 links in JavaScript | 2,545 | 279 | 432 | 9.13× |
| Add with a promise | 2,445 | 146 | 279 | 16.72× |
| Read, update, and reread text in JavaScript | 2,682 | 458 | 678 | 5.85× |

## Historical measurements

Before the event loop, each script copied the DOM and started a new process. Today's fresh mode includes the event API. Use the table above for comparisons within the same build.

The [earlier benchmark](../bench/javascript.py) generated two local pages with 16 links each. After warm-up, it measured each operation 101 times and checked every result. Timing started at the Python session call and included Rattle communication, QuickJS startup and shutdown, DOM calls, and commit. It excluded page loading, subsequent snapshots, networking, and outer CLI or MCP transport. Even constant arithmetic included DOM backup and environment initialization.

The [raw measurements](../bench/javascript-results.json) below are converted to milliseconds. The benchmark ran on Linux x86-64 with Python 3.14.10 on December 19, 2026.

| Workload | 83 nodes, median | 3,107 nodes, median | 3,107 nodes, p95 |
| --- | ---: | ---: | ---: |
| Query link IDs directly | 0.013 | 0.030 | 0.042 |
| Compute 6 × 7 in QuickJS | 0.791 | 0.740 | 0.831 |
| Count links in QuickJS | 0.860 | 0.832 | 0.931 |
| Read, update, and reread text in QuickJS | 0.903 | 0.941 | 1.066 |

In the [initial run](../bench/javascript-before.json), the median text edit on 3,107 nodes took 5.94 ms. Moving resource limits into C process initialization and waiting for exit with Linux pidfd reduced it to 0.94 ms. Both runs started a process for each script call. Use native queries for simple extraction and group related JavaScript steps into one call.
