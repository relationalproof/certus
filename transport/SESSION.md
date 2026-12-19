# Persistent sessions

A session keeps one HTML page, a DOM, the latest snapshot, a click budget, and in-memory HTTPS cookies. Closing the connection clears the state. Use a session to read a page, run multiple queries, and follow a link.

The default operations are described below. [QuickJS mode](../js/README.md) adds `load`, `evaluate`, `runScripts`, and `tick` with `--js`. JavaScript state persists on the same page. Once the persistent worker starts, `click` dispatches events. Take a new snapshot after a successful edit. Use `--js=fresh` to create a new environment per call. Fresh mode omits `tick`.

Add `--js-network` to enable [same-origin Fetch and external scripts](../js/RESOURCES.md) after navigation. Script resource requests cannot read or write session cookies.

## Run the demo

From the repository root, run the [demo](../demo/session.py) to start the CLI, visit the Python home page, and follow the About link. The selector may need updating if the site changes.

```sh
./build.sh
python3 demo/session.py
```

For an interactive session, run `./certus session --budget 2`. Send one JSON object per line to the same process on stdin. Each line produces one result on stdout. These three lines find the About link.

```jsonl
{"action":"navigate","url":"https://www.python.org/"}
{"action":"snapshot"}
{"action":"query","selector":"a[href=\"/about/\"]"}
```

One run returned the following result for the query.

```json
{"epoch":2,"budget":2,"nodes":1989,"ids":[281,1606],"total":2,"truncated":false}
```

Use `epoch` and `ids[0]` from your own query for the click. Actual IDs vary by page. The example uses the values above, then takes a new snapshot after navigation.

```jsonl
{"action":"click","epoch":2,"id":281}
{"action":"snapshot"}
```

## Operations

| Action | Result and state changes |
| --- | --- |
| `navigate(url)` | Fetch static HTML under the [network policy](../policy/README.md). After building the tree, replace the page, advance the epoch, and deactivate the old snapshot. Return the final URL, HTTP status, redirect count, and node count. |
| `snapshot` | Freeze the node generation table, advance the epoch, and return up to 32,000 characters of simplified Markdown for the page. |
| `query(selector)` | Search the current snapshot with a [supported CSS selector](../query/README.md#supported-selectors). Return the total and the first 100 IDs in document order. Repeat queries without spending clicks. |
| `click(epoch, id)` | Check the snapshot and node, then authorize a static `a[href]` once. Resolve the first `base[href]` and any relative URL. Issue another GET under the network policy. Links from HTTPS pages cannot downgrade to HTTP. |

- **Budget.** The response field `budget` counts remaining clicks and starts at 32 by default. Navigation, queries, and snapshots are free. Stale snapshots, nonlinks, and invalid IDs fail before authorization. Once authorized, a click costs one unit even if the URL is invalid, policy denies the request, or the network fails. The error includes the remaining budget. Only clicks count toward this limit.
- **State.** An ordinary fetch failure preserves the previous page, snapshot, and cookies. After navigation or a new snapshot, the same ID may refer to another element. Never reuse references across sessions. CLI errors return `{"error":"..."}`. MCP tool failures set `isError`.
- **Limits.** For `snapshot` and `query`, `truncated` indicates omitted content. Input lines are limited to 64 KiB, selectors to 1,024 characters, and pages to 1,048,576 nodes. Each DOM command gets 10 seconds. Restart the session after a timeout, crash, or loss of synchronization.
- **Default clicks.** A click follows a link without JavaScript, event dispatch, form submission, tabs, or browsing history. Even a fragment-only change refetches the document without scrolling.

## MCP

Change `args` in the [configuration example](README.md#mcp) to `["mcp", "--session"]` to add `certus_session` alongside `certus_fetch`. Each stdio connection owns one session. Keep users on separate connections. The stateless `certus_fetch` tool has no access to the session's cookies or DOM.

For `tools/call`, pass the CLI input object in `arguments` and read the result from `structuredContent`.

```json
{
  "name": "certus_session",
  "arguments": {"action": "navigate", "url": "https://www.python.org/"}
}
```

After installing the [demo SDK](README.md#mcp), run `NODE_PATH="$PWD/.work/node_modules" node demo/mcp.cjs --session` to check the full workflow and stale reference rejection.

## Processes and trust boundaries

The [Python session](session.py) sends commands to a persistent [Rattle parser process](../parse/src/session.rt), which holds the HTML, DOM, and action state. Each network navigation starts a separate [worker](worker.py) and exchanges data through pipes and Linux memory-backed files. Every connection checks all resolved addresses. TCP and TLS connections close between navigations.

Python's [CookieJar](https://docs.python.org/3/library/http.cookiejar.html) handles cookie paths and expiration. Certus accepts only host-only HTTPS cookies. It skips cookies with Domain or Port attributes and cookies from literal IPv6 addresses. A request sends cookies only when the previous page or hop and the destination both use HTTPS and share the exact hostname. The first request to a different host omits cookies. Storage holds up to 64 cookies, and the Cookie request header is limited to 8 KiB. Session responses omit cookie values. The prototype implements only part of browser SameSite and partitioned storage behavior.

The [action engine](../engine/src/lib.rt) verifies transitions for snapshots, references, and budgets. The [network policy](../policy/README.md) verifies decisions for supplied endpoints. Interprocess protocols, URL resolution, cookies, and network I/O rely on the implementation and tests. Static links may reach external services. Treat page data as untrusted and use a controlled environment because processes share host privileges.

## Repeated operations

Run `python3 bench/session.py` to repeat the [offline benchmark](../bench/session.py). Results go to `.work/session-results.json` by default. The table shows medians from the [raw samples](../bench/session-results.json) collected on December 19, 2026, on Linux x86-64 with Python 3.14.10.

| Nodes | Operation | New parser per call | Persistent DOM | Speedup |
| ---: | --- | ---: | ---: | ---: |
| 81 | CSS query | 173.69 µs | 18.39 µs | 9.45× |
| 801 | CSS query | 151.05 µs | 20.50 µs | 7.37× |
| 3,105 | CSS query | 347.81 µs | 43.24 µs | 8.04× |
| 81 | Markdown snapshot | 200.50 µs | 24.09 µs | 8.32× |
| 801 | Markdown snapshot | 230.36 µs | 56.22 µs | 4.10× |
| 3,105 | Markdown snapshot | 487.65 µs | 206.23 µs | 2.36× |

Each of three fixed, generated pages has 16 elements matching `main a[href]`. After warm-up, the benchmark alternates the two implementations for 101 measurements and checks ID lists and full Markdown on each run.

The baseline starts the Rattle executable from Python, sends the whole page, rebuilds the DOM, and runs `query-all` or `markdown`. Persistent measurements start after page load and include the Python session call, pipe communication, decoding, and snapshot operations. Both exclude outer CLI or MCP JSON transport, networking, and initial page retrieval. The numbers apply only to subsequent operations on the same page.
