# Fetching web pages

Run `./build.sh` from the repository root. The CLI, MCP server, and HTTP/TLS worker use only the Python standard library for their Python dependencies. The examples below send GET requests to the specified websites.

```sh
./certus fetch https://example.com/ --markdown
./certus fetch https://www.python.org/ --select 'a[href]' --attr href
./certus fetch http://www.python.org/ --select 'h1' --json
```

The default output is plain text. Use `--select` with a [supported CSS selector](../query/README.md#supported-selectors). Text and Markdown combine all matching subtrees in document order and include nested content only once. No matches produce empty content.

| CLI option | MCP format | Result |
| --- | --- | --- |
| `--text` | `text` | Plain text |
| `--markdown` | `markdown` | Simplified Markdown with relative links preserved |
| `--html` | `html` | Full decompressed HTML with the UTF-8 BOM removed. Incompatible with selectors. |
| `--ids` | `ids` | Matching element IDs for this parse only. Requires a selector. |
| `--attr href` | `attribute` | Values in document order for elements with the specified attribute. Requires a selector and attribute name. Each value ends with an added newline and may contain embedded newlines. |

Use `--json` to get `url` (the final URL), `redirects`, `status`, `format`, and `content`. URLs are limited to 8,192 characters, selectors to 1,024, and attribute names to 256.

## MCP

Start the single-threaded stdio server with `./certus mcp`. For clients that use `mcpServers`, replace the command below with the absolute path to the `certus` executable in the repository root. The server requires no listening port.

```json
{
  "mcpServers": {
    "certus": {
      "command": "/absolute/path/to/certus/certus",
      "args": ["mcp"]
    }
  }
}
```

The [server](mcp.py) exposes the stateless `certus_fetch` tool by default. Set `args` to `["mcp", "--session"]` to add [`certus_session`](SESSION.md) and retain the DOM and HTTPS cookies across calls. The following example shows the `tools/call` parameters for `certus_fetch`.

```json
{
  "name": "certus_fetch",
  "arguments": {
    "url": "https://www.python.org/",
    "selector": "a[href]",
    "format": "attribute",
    "attribute": "href",
    "maxChars": 5000
  }
}
```

Pass only `url` to fetch the full page as text. The default `maxChars` is 32,000 and the allowed range is 1 to 100,000. Responses include a text block and `structuredContent` with the CLI JSON fields plus `truncated`. Policy denials, fetch failures, and extraction errors set `isError`. Treat page content as untrusted data. It may contain instructions intended to influence an agent.

The server processes [stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) requests sequentially, with a 64 KiB limit per JSON-RPC line. [Initialization](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) negotiates version 2025-11-25, 2025-06-18, or 2025-03-26. The server supports `ping` and [tool discovery and invocation](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). The optional [Node.js demo](../demo/mcp.cjs) uses the official SDK to test the handshake, tool discovery, fetching, and rejection of loopback addresses.

```sh
npm install --prefix .work --no-save @modelcontextprotocol/sdk@1.32.2
NODE_PATH="$PWD/.work/node_modules" node demo/mcp.cjs
```

## From URL to output

1. The [shared client](client.py) validates arguments and starts a separate [worker](worker.py) for the GET request and its redirects. The worker accepts absolute HTTP URLs on port 80 and HTTPS URLs on port 443. It rejects embedded credentials and ignores proxy settings and external browser state. Stateless `fetch` neither saves nor sends cookies.
2. Before each connection, the worker accepts up to 64 unique addresses from the system resolver. Literal IP addresses skip DNS. The [Rattle network policy](../policy/README.md) checks the entire set and redirect state. Any disallowed address or policy process error fails the request.
3. The worker connects only to approved numeric IPs, trying IPv4 first. It uses the original hostname for that hop's HTTP Host header and TLS certificate verification. For 301, 302, 303, 307, and 308 responses, it resolves a single Location header and repeats the checks. It rejects loops, a sixth redirect, and HTTPS downgrades.
4. The worker accepts only 2xx HTML or XHTML responses with UTF-8, US-ASCII, or unspecified encoding. Content must decode as UTF-8. Identity and gzip are supported, with a 4 MiB limit both before and after decompression. The Rattle parser generates every format except full HTML. Fetching skips JavaScript and page resources.
5. Fetching has a 20-second deadline including DNS and redirects. Extraction gets another 10 seconds. Child processes have a 512 MiB address space limit. Temporary output must stay below 8 MiB.

**Runtime limits.** The proofs cover policy decisions on supplied inputs. DNS, TLS, actual routing, and interprocess communication remain outside their scope. Workers retain the host account's privileges. Process separation and resource limits provide incomplete isolation. Use this prototype in controlled environments.

## Benchmarks

The [raw samples](../bench/network-results.json) record elapsed times, UTF-8 output sizes, and redirect counts on Linux x86-64 with Python 3.14.10 on December 19, 2026.

| Workload | Samples | Median | Markdown bytes |
| --- | ---: | ---: | ---: |
| Policy check, one IPv4 and IPv6 pair | 51 | 1.50 ms | — |
| https://example.com/ | 3 | 320.97 ms | 157 |
| https://www.python.org/ | 3 | 289.25 ms | 10,974 |
| https://rust-lang.org/ | 3 | 273.78 ms | 4,875 |

Policy timing includes Rattle process startup and interprocess communication. Each live sample starts `./certus fetch URL --markdown --json` and includes DNS, TLS, download, policy checks, parsing, output, and reading results in the benchmark harness. None of the nine requests redirected. Network and site conditions affect these small samples. For parser comparisons, see the [HTML benchmarks](../html/README.md#real-page-benchmarks).

Run the [benchmark](../bench/network.py) from the repository root. By default it measures only the local policy and writes `.work/network-results.json`. Add `--live` to request each of the three websites three times.

```sh
python3 bench/network.py
python3 bench/network.py --live --out .work/live.json
```
