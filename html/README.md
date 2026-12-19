# HTML parsing and the DOM arena

The [parser](src/lib.rt) scans a single byte array and emits text, start tags, end tags, self-closing tags, and skipped tokens. It stores text and elements in one vector with stable one-based IDs. Parent links track open elements without recursion. Keep the input buffer to read source spans by offset.

## Local example

Run these commands from the repository root. The default `dump` format prints one node per line.

```sh
./bazelw build //parse:certus_html
page='<main><button>Buy</button><button>Next</button></main>'
printf %s "$page" | bazel-bin/parse/certus_html dump
printf %s "$page" | bazel-bin/parse/certus_html guard 2 2
printf %s "$page" | bazel-bin/parse/certus_html guard 4 2
```

```text
0 E 1 5
1 E 7 13
2 T 14 17
1 E 27 33
4 T 34 38
```

The line number is the one-based node ID. Each row lists the parent ID, kind, start offset, and exclusive end offset. Parent 0 represents the document. Node 2 in this example is the first button.

- `E` marks an element name.
- `T` marks text.
- `B` marks an implied `tbody`. Its span points to the opening angle bracket of the first `tr`. Queries see the name `tbody`.
- `H` marks an implied `head` when metadata precedes the explicit head in an HTML document.
- `D` marks an implied `body`. Body content can close an open head or a head-level `noscript`. If an explicit body tag follows, its source span and attributes attach to the original body ID. In that case the dump uses `E`, and source offsets can differ from tree order.

[The guard command](../parse/src/main.rt) maps parsed nodes to the [action engine](../engine/src/lib.rt). It takes a snapshot, simulates replacing the node named by the second argument (0 skips replacement), and checks the identity of the first argument. The examples return `deny` and `allow`, respectively. This simulation replaces a single slot. It skips JavaScript, visibility checks, subtree updates, and actual clicks.

## Proof scope

Rattle checks the [AnTT specification](specs/Lib.antt), [proofs](proofs/Lib.antt), and [loop invariants](proofs/Invariants.antt). The entire HTML library uses `#![total]` under Rattle's machine model and resource exhaustion exceptions.

| Function | Verified property |
| --- | --- |
| `transition`, `tag_scan`, `tag_end` | Match the recursive specification for the first `>` outside a quoted attribute value, or return the input length. The scanner also proves the final attribute mode. |
| `next` | From a valid cursor, advance strictly without passing the input end. The returned span lies within the consumed bytes and is nonempty for any token that is kept. |
| `append` | Reject missing parents and empty or out-of-bounds spans without changing the vector. Success adds exactly one record and preserves existing nodes. |
| `bind_tag` | Binding a later start tag preserves the node count, parent ordering, and span bounds. |
| `parse` | The node count never exceeds the byte count. Each span is nonempty and in bounds. Parent IDs precede child IDs, ruling out cycles. Every attempted insertion of a parsed node succeeds. |

These structural guarantees leave HTML5 conformance open. The parser preserves raw text and entities, skips comments and declarations, recognizes void elements, and uses simplified text modes for `script`, `style`, `title`, and `textarea`. The [query engine](../query/README.md) parses attributes on demand from the original tags.

The parser handles a subset of [formatting element reconstruction](https://html.spec.whatwg.org/multipage/parsing.html#reconstruct-the-active-formatting-elements). If `</li>` pops an unclosed anchor, text between items or at the start of the next item can reopen it. A new anchor after leading text can split the old link across the item boundary. A nested link at the start of a `div` or heading can also split its enclosing anchor across up to two consecutive block starts. Each copy has its own node ID and can be edited independently. Copies share the original tag span, so offsets can repeat. Nested formatting and general reparenting remain unsupported.

Repeated `html` starts preserve the root. A bare `<html>` can acquire attributes from a later start tag. The parser does not merge two nonempty attribute lists. A bare `</br>` produces a line break. Block starts can close paragraphs, and an unmatched bare `</p>` creates an empty paragraph. The tree builder closes prior list items, anchors, and table cells when another peer opens within scope. It can insert `tbody`, close a previous row, skip template contents, keep trailing metadata in `head`, and handle content after `</body>` or `</html>`. It lacks general HTML5 element inference, complete error recovery, namespaces, character encoding conversion, and separate template document fragments. A quote opens an attribute value only after `=` and optional whitespace. A trailing slash in an unquoted value stays part of that value. Other `/>` endings are treated as self-closing. Repeated unmatched end tags can force quadratic ancestor traversal. The CLI reads the entire input without memory or time quotas.

[Tests](../tests/test_html.py) cover 8,192 nested levels, 32 documents generated from independent trees, 64 mixed arbitrary-byte inputs, malformed markup, and action references. Six HTML [mutation tests](../tests/mutations.py) break parent, span, quote transition, quote closure, tag boundary, and cursor progress rules.

## Real-page benchmarks

For wider coverage, see the [36-site comparison with Chromium](../bench/COMPATIBILITY.md). It records download failures, selector agreement, link and text extraction, and offline timings. The five-page study below focuses on parser implementations.

The [measurements and input hashes](../bench/html-results.json) cover five public pages totaling 160,198 bytes. Times are median microseconds per page over 15 rounds. The last two columns compare elements by preorder index, ASCII-lowercased tag name, and parent element index. They exclude text and attributes.

| Page | Certus Rattle | Rust, same algorithm | html5ever + RcDom | Elements, Certus / RcDom | Same element tree |
| --- | ---: | ---: | ---: | ---: | --- |
| [Example](https://example.com/) | 0.483 | 0.343 | 3.581 | 10 / 10 | Yes |
| [Rust home](https://rust-lang.org/) | 13.606 | 10.771 | 195.718 | 242 / 242 | Yes |
| [Python home](https://www.python.org/) | 60.119 | 39.819 | 682.620 | 837 / 837 | Yes |
| [Rust Book](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html) | 37.386 | 29.882 | 563.947 | 481 / 481 | Yes |
| [Hacker News](https://news.ycombinator.com/) | 54.345 | 40.337 | 745.910 | 785 / 785 | Yes |

- Rattle and the [Rust version generated from the same source](../bench/parser/build.rs) agreed on every node's kind, span, and parent across all five pages. Rattle took about 25% to 51% longer per page.
- Input hashes matched the [previous run](../bench/html-initial.json). Certus now excludes 15 elements in five Rust Book templates from the main tree. On Hacker News it inserts four `tbody` elements and places a script after `</body>` back under `body`. All five element trees matched RcDom.
- [html5ever 0.27.0 with RcDom 0.3.0](../bench/parser/src/main.rs) ran with scripting disabled. It also processes attributes, decodes characters, and applies HTML5 tree construction rules. The timings reflect different amounts of work and cannot establish language speed or overall browser performance.

The benchmark used logical CPU 14 on a Ryzen AI Max+ 395, Rattle O3, and Rust 1.100.1 in release mode with fat LTO and x86-64-v3. Preliminary runs determined batch sizes. Each implementation warmed up once before tree construction timing, and execution order rotated each round. Timings include in-memory parsing, tree construction, and deallocation. They exclude downloads, startup, stdin, result traversal, and output. The host also ran other workloads.

### Queries and extraction

The next table reports separate 15-round medians for finding all `a[href]` matches and extracting full-page Markdown from a prebuilt DOM. Query time includes parsing selectors and attributes, collecting results, and freeing them. Markdown time includes allocating and freeing the output buffer. Both measurements exclude stdout, tree construction, networking, and page JavaScript.

| Page | Links | Query (µs) | Markdown (µs) | Markdown bytes |
| --- | ---: | ---: | ---: | ---: |
| Example | 0 | 0.061 | 0.501 | 157 |
| Rust home | 35 | 3.166 | 47.235 | 4,875 |
| Python home | 216 | 15.241 | 160.113 | 10,913 |
| Rust Book | 29 | 6.477 | 138.580 | 26,809 |
| Hacker News | 198 | 19.798 | 242.195 | 8,221 |

### Reproduce the benchmark

```sh
# With Cargo and rustc on PATH, you can also run python3 bench/html.py directly.
mise x rust@1.100.1 -- python3 bench/html.py
```

The [script](../bench/html.py) writes `.work/html-results.json` by default. The repository excludes the cached pages in `.work/pages/`. The first run downloads missing samples. Add `--offline` to reuse cached files and `--cpu 14` to match the original CPU affinity if available. Compare SHA-256 hashes before comparing results because public pages can change.
