# JavaScript Fetch and external scripts

Certus supports classic external scripts and same-origin `fetch()` requests. Scripts can read JSON or text and update the Rattle DOM. Networking requires explicit opt-in. Use only trusted pages and scripts because QuickJS runs without a full OS sandbox.

## Try both workflows

Run `./build.sh --js` from the repository root.

### Offline demo

Run `python3 demo/resources.py`. The [test page](../demo/resources.py) contains `<script src="/assets/app.js">`. When you call `runScripts`, the external script requests JSON from `/api/item` and changes the text from Waiting to Certus 42. The response reports 2 in `resources` and 1 in `writes`. The demo replaces DNS and sockets with test doubles. It exercises the Rattle network policy, HTTP response parsing, gzip decompression, interprocess communication, QuickJS, and DOM editing.

### Live demo

The following command requests the PyPI home page and package JSON. The [demo](../demo/fetch.jsonl) runs a supplied `evaluate` script and leaves PyPI's own scripts disabled. It reads package data, changes a heading, and checks that the change persists across calls.

```sh
./certus session --js --js-network < demo/fetch.jsonl
```

You can also send these three lines to the session. The third response contains the updated heading. The version depends on the current API response.

```jsonl
{"action":"navigate","url":"https://pypi.org/"}
{"action":"evaluate","source":"fetch('/pypi/six/json').then(r => r.json()).then(x => { document.querySelector('h1').textContent = x.info.version; })"}
{"action":"evaluate","source":"document.querySelector('h1').textContent"}
```

For MCP, set `args` in the [configuration](../transport/README.md#mcp) to `["mcp", "--session", "--js", "--js-network"]` and use `certus_session` for the same operations. After installing the demo SDK, run `NODE_PATH="$PWD/.work/node_modules" node demo/javascript.cjs --network`. Stateless `certus_fetch` continues to use static HTML.

## Permissions and loading rules

- **Opt-in.** With `--js` alone, `fetch` is undefined and `runScripts` skips external files. With `--js-network` enabled, page scripts still require an explicit `runScripts` call. HTML supplied through `load` uses `about:blank` and cannot acquire a website's origin by setting a base URL.
- **Origin.** The final navigation URL determines the origin. Relative paths resolve against the first `base[href]` and the document URL. Every hop must match the document's scheme, normalized hostname, and port. Cross-origin requests and downgrades fail before DNS. After each resolution, the [Rattle policy](../policy/README.md) checks all IP addresses and the redirect count.
- **Worker lifetime.** The page reuses the [resource worker](../transport/worker.py) process. Each request resolves addresses, checks policy, and opens a new connection. Resource requests omit cookies, credentials, and custom headers. The worker ignores Set-Cookie. Successful navigation, closing the session, or resetting JavaScript stops the worker.
- **Script loading.** The [loader](../transport/javascript.py) accepts classic scripts with no type, `text/javascript`, or `application/javascript`. External scripts require a 2xx response and an accepted JavaScript MIME type. Regular scripts run in document order. Deferred external scripts run last in order. Async scripts also run serially without parallel downloads. The loader skips modules. An empty `src` or an external script with `integrity` fails the batch. Certus omits CSP, SRI, and parts of the browser's [script loading behavior](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/script).
- **Fetch API.** The [JavaScript interface](network.js) accepts string URLs or immutable `Request` objects, GET, `mode: "same-origin"`, `credentials: "omit"`, and `redirect: "follow"`. Constructing or cloning a request resolves its URL against the current base without issuing a request. Fetch rechecks the same options and origin policy. Responses expose `ok`, `status`, `url`, `redirected`, `bodyUsed`, `text()`, and `json()`. Only the Content-Type media type is readable from headers. As in the [Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch), callers can inspect supported responses such as 404 and consume the body only once. Streaming, cross-origin CORS, POST, and custom request headers are unsupported.
- **Scheduling and errors.** The [event loop](worker.c) drains microtasks, handles one request, then processes microtasks created by the response. Requests finish sequentially while the CLI or MCP call waits. A network failure rejects the promise, which the script can catch. An unhandled rejection, external script load failure, or script exception rolls back the current DOM edits and resets JavaScript. Rollback cannot recall HTTP requests already sent.
- **Snapshots and counts.** Take a new snapshot after successful DOM writes. The response field `resources` counts attempts handled by the parent process during the operation, including denied requests. A redirect chain counts once. Repeated URLs bypass caching.

| Resource | Limit |
| --- | --- |
| Requests | 8 per session operation, shared by external scripts and Fetch |
| Time | 10 seconds per resource including redirects and 20 seconds of total waiting, separate from the JavaScript communication deadline |
| Fetch body | JSON, `+json`, plain text, or HTML. Both encoded and decompressed bodies are limited to 128 KiB. |
| Script source | 256 KiB per file and 256 KiB total for inline and external sources in a batch |
| Transfer | UTF-8-compatible text with identity or gzip encoding. CLI JSON results remain limited to 64 KiB. |

Formal proofs cover Rattle endpoint decisions and action authorization. [Integration tests](../tests/test_resources.py) cover URL resolution, same-origin checks, communication protocols, JavaScript scheduling, and HTTP/TLS. The networking option provides only partial isolation.

## Benchmarks

The [benchmark](../bench/resources.py) loads the page and initializes QuickJS before timing. Each measurement covers the JavaScript call, resource requests, decoding, DOM writes, and commit. It excludes initial navigation, later snapshot checks, and outer CLI or MCP communication. Every run checks the resource count and committed result. The default workload runs offline. Add `--live` to load the PyPI home page and issue three JSON GET requests.

```sh
python3 bench/resources.py
python3 bench/resources.py --live
```

The table compares [one worker per resource](../bench/resource-before.json) with [one worker per page](../bench/resource-results.json) on Linux x86-64 with Python 3.14.10 on December 19, 2026. Each value is the median of 21 offline operations without real DNS, TCP, or TLS latency.

| Operation | Worker per resource | Worker per page |
| --- | ---: | ---: |
| Write to the DOM without networking | 0.11 ms | 0.13 ms |
| Fetch JSON and update the DOM | 96.63 ms | 3.36 ms |
| Load an external script, fetch JSON, and update the DOM | 206.76 ms | 6.49 ms |

The first simulated Fetch with page-level reuse took 79.50 ms including worker startup. The next group of external script operations reused that worker. Three live PyPI HTTPS requests took 164.32, 55.57, and 59.70 ms, with a median of 59.70 ms. The small sample and network variability limit these results to an illustration of the end-to-end workflow.
