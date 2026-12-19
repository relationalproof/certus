# Real-site compatibility with Chromium

For the first evaluation on previously unseen sites, see the [100-site holdout](HOLDOUT.md). The pages below guided parser development.

Certus fetched **34 of 36** public pages on December 19, 2026. On the latest replay, all **1,088 ordered queries** agreed with Chromium. Element names and parents, ordered link output, and normalized text matched on **34 of 34** pages. Parsing time fell on every page, with a **17.1% median reduction** relative to the previous parser.

This benchmark asks what an agent can extract from the initial HTML. Chromium parsed the exact bytes fetched by Certus in an offline, inert document. Neither implementation executed page JavaScript or loaded subresources. A match can still yield an empty application shell. For example, both parsers found zero links on the crates.io snapshot. The results say nothing about layout, hydration, login flows, or click behavior.

[Site list](sites.json) · [Initial measurements](compatibility-results.json) · [Capture](capture.py) · [Comparator](compatibility.cjs) · [Report generator](compatibility_report.py)

## Optimized parser

[Latest measurements](compatibility-optimized.json) · [Previous measurements](compatibility-replay.json) · [Paired benchmark instructions](#compare-two-parser-binaries)

The [optimized parser](https://github.com/relationalproof/certus/commit/ed70ad2) used the same 34 cached inputs as the [previous parser](https://github.com/relationalproof/certus/commit/258c29b). The input hashes, Chromium version, and all Chromium selector counts matched. Taiwan's HTTP 403 and Spain's transport failure remain in the download denominator. The replay made no new requests.

| Check | Previous | Optimized |
| --- | ---: | ---: |
| Match count | 1,083/1,088 | 1,088/1,088 |
| First result | 1,082/1,088 | 1,088/1,088 |
| Ordered results | 1,072/1,088 | 1,088/1,088 |
| Ordered results excluding 278 shared empty cases | 794/810 | 810/810 |
| Element tree | 31/34 | 34/34 |
| Ordered href output | 33/34 | 34/34 |
| Normalized text | 34/34 | 34/34 |
| All ordered queries, href output, and text | 32/34 | 34/34 |

Three changes resolved the remaining differences.

- **SQLite** now has 198 elements and 84 links. Certus reconstructs an unclosed anchor across list items and assigns each copy its own node ID.
- **The Guardian** now has 4,970 elements in the same positions as Chromium. An image inside a head-level `noscript` starts the body early. A later body tag supplies attributes to that node.
- **The UN** now matches all 1,234 elements and their parents. Closing a form removes it from the open stack while leaving its descendants open.

These exact snapshots guided development. This is a regression benchmark on a fixed sample. Agreement on the [measured properties](#what-counts-as-a-match) gives no estimate of compatibility on unseen sites. The [parser](../html/README.md) handles only a subset of HTML error recovery. The [Chromium tests](compatibility.test.cjs) include small offline examples of each fix.

### Performance on the same inputs

The scanner checks eight bytes at a time for possible tag boundaries and groups raw-text and void element names by length. The comparison includes the tree fixes above. Both Rattle binaries ran on logical CPU 14 for 12 alternating rounds. The baseline binary's SHA-256 matches the previous report. Each percentage is the median of 34 per-page changes.

| Operation | Previous median | Optimized median | Median per-page change | Pages with lower time |
| --- | ---: | ---: | ---: | ---: |
| Parse | 85.59 µs | 68.90 µs | −17.1% | 34/34 |
| Query | 20.22 µs | 19.70 µs | −3.6% | 25/34 |
| Markdown | 270.65 µs | 256.72 µs | −5.6% | 29/34 |

The largest increases in query and Markdown time were 9.9% and 4.8%, both on Python's homepage. Host load can affect the results. Compare timings within one paired run. The [raw data](compatibility-optimized.json) includes every batch and the per-page medians.

## First parser update

[Replay data](compatibility-replay.json) · [Baseline data](compatibility-results.json) · [Paired benchmark instructions](#compare-two-parser-binaries)

The [updated parser](https://github.com/relationalproof/certus/commit/ff005e6) ran on the original 34 cached inputs. All input hashes and Chromium selector counts matched the initial run. No new requests were made. The two failed downloads remain outside the compatibility scores.

| Metric | Initial | Updated |
| --- | ---: | ---: |
| Match count | 1,063/1,088 | 1,083/1,088 |
| First result | 1,077/1,088 | 1,082/1,088 |
| Ordered results | 1,041/1,088 | 1,072/1,088 |
| Ordered results excluding 278 shared empty cases | 763/810 (94.2%) | 794/810 (98.0%) |
| All 32 ordered queries on a page | 29/34 | 32/34 |
| Element tree | 26/34 | 31/34 |
| Ordered href output | 32/34 | 33/34 |
| Normalized text | 27/34 | 34/34 |
| All ordered queries, href output, and text | 24/34 (70.6%) | 32/34 (94.1%) |

No previously passing query, tree, link, or text check regressed. The improvements came from decoding all 2,125 semicolon-terminated HTML5 names, handling numeric references without a trailing semicolon, distinguishing quoted and unquoted attribute values, and closing elements in context. CERN now yields all 823 elements and 119 links. The tokenizer implements a subset of the [HTML parsing rules](https://html.spec.whatwg.org/multipage/parsing.html#tokenization).

Three pages still differed at this stage.

- **SQLite** had 80 links in Certus and 84 in Chromium. Chromium reconstructs formatting elements after an unclosed anchor. This shifted later element positions and affected ten ordered queries.
- **The Guardian** had an image inside a head-level `noscript` element. Chromium inserts the body earlier. Six ordered queries differed, although href output and normalized text agreed.
- **The UN** had one remaining parent mismatch. A closing form tag left different containers open in the two parsers. All 32 queries, href output, and normalized text agreed.

### Paired timings

| Operation | Baseline median | Current median | Median per-page change |
| --- | ---: | ---: | ---: |
| Parse | 119.10 µs | 136.92 µs | +16.3% |
| Query | 26.00 µs | 30.61 µs | +3.1% |
| Markdown | 356.10 µs | 371.37 µs | +5.0% |

Both Rattle binaries ran on logical CPU 14 with the same input bytes. The baseline binary's SHA-256 matches the original report. Host load varied between runs. The original standalone baseline measured 66.32 µs for parsing, while the same binary measured 119.10 µs in the paired run. Use the paired measurements to assess the change. Each percentage summarizes per-page ratios, so it can differ from the change in the two column medians.

<details>
<summary>Updated results by page</summary>

| Page | Fetch (ms) | Parse (µs) | Ordered queries | Tree | Hrefs | Text |
| --- | ---: | ---: | ---: | --- | --- | --- |
| [python](https://www.python.org/) | 167.4 | 97.6 | 32/32 | Yes | Yes | Yes |
| [rust](https://rust-lang.org/) | 184.5 | 26.8 | 32/32 | Yes | Yes | Yes |
| [go](https://go.dev/) | 286.2 | 77.8 | 32/32 | Yes | Yes | Yes |
| [node](https://nodejs.org/en) | 212.3 | 319.3 | 32/32 | Yes | Yes | Yes |
| [sqlite](https://sqlite.org/) | 383.6 | 20.0 | 22/32 | No | No | Yes |
| [postgresql](https://www.postgresql.org/) | 1327.6 | 41.1 | 32/32 | Yes | Yes | Yes |
| [rust-book](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html) | 215.7 | 71.6 | 32/32 | Yes | Yes | Yes |
| [mdn](https://developer.mozilla.org/en-US/docs/Web/API/Document/querySelector) | 299.6 | 207.2 | 32/32 | Yes | Yes | Yes |
| [python-docs](https://docs.python.org/3/library/html.parser.html) | 171.0 | 129.0 | 32/32 | Yes | Yes | Yes |
| [react](https://react.dev/learn) | 348.9 | 299.6 | 32/32 | Yes | Yes | Yes |
| [kubernetes](https://kubernetes.io/docs/concepts/overview/) | 392.5 | 922.6 | 32/32 | Yes | Yes | Yes |
| [w3c](https://www.w3.org/TR/WCAG22/) | 408.4 | 769.1 | 32/32 | Yes | Yes | Yes |
| [hacker-news](https://news.ycombinator.com/) | 307.6 | 74.6 | 32/32 | Yes | Yes | Yes |
| [bbc](https://www.bbc.com/news) | 313.7 | 334.5 | 32/32 | Yes | Yes | Yes |
| [guardian](https://www.theguardian.com/international) | 303.9 | 1154.4 | 26/32 | No | Yes | Yes |
| [npr](https://www.npr.org/) | 455.1 | 1389.8 | 32/32 | Yes | Yes | Yes |
| [arxiv](https://arxiv.org/) | 198.8 | 57.1 | 32/32 | Yes | Yes | Yes |
| [wordpress](https://wordpress.org/news/) | 646.8 | 144.8 | 32/32 | Yes | Yes | Yes |
| [nasa](https://www.nasa.gov/) | 398.7 | 446.6 | 32/32 | Yes | Yes | Yes |
| [govuk](https://www.gov.uk/) | 1281.2 | 107.9 | 32/32 | Yes | Yes | Yes |
| [usa](https://www.usa.gov/) | 476.7 | 66.4 | 32/32 | Yes | Yes | Yes |
| [europa](https://european-union.europa.eu/index_en) | 952.5 | 108.8 | 32/32 | Yes | Yes | Yes |
| [un](https://www.un.org/en/) | 389.0 | 196.1 | 32/32 | No | Yes | Yes |
| [cern](https://home.cern/) | 1614.6 | 236.8 | 32/32 | Yes | Yes | Yes |
| [taiwan](https://www.gov.tw/) | Failed | — | — | — | — | — |
| [japan](https://www.digital.go.jp/) | 366.4 | 124.2 | 32/32 | Yes | Yes | Yes |
| [france](https://www.service-public.fr/) | 2606.5 | 98.8 | 32/32 | Yes | Yes | Yes |
| [germany](https://www.bundesregierung.de/breg-de) | 1205.4 | 368.0 | 32/32 | Yes | Yes | Yes |
| [spain](https://www.lamoncloa.gob.es/) | Failed | — | — | — | — | — |
| [brazil](https://www.gov.br/pt-br) | 1375.8 | 173.6 | 32/32 | Yes | Yes | Yes |
| [github](https://github.com/) | 353.7 | 484.7 | 32/32 | Yes | Yes | Yes |
| [pypi](https://pypi.org/) | 95.7 | 41.1 | 32/32 | Yes | Yes | Yes |
| [npm](https://www.npmjs.com/) | 373.1 | 28.7 | 32/32 | Yes | Yes | Yes |
| [crates](https://crates.io/) | 312.9 | 5.8 | 32/32 | Yes | Yes | Yes |
| [mozilla](https://www.mozilla.org/en-US/) | 466.4 | 169.6 | 32/32 | Yes | Yes | Yes |
| [vercel](https://vercel.com/) | 295.9 | 450.9 | 32/32 | Yes | Yes | Yes |

</details>

## Initial benchmark

The sections below preserve the original measurements and diagnostic observations before the parser changes. To generate the latest tables, run `python3 bench/compatibility_report.py bench/compatibility-optimized.json`.

The sample includes six pages each from software projects, documentation, publishers, public institutions, international government sites, and products. It is a fixed convenience sample. The 34 successful responses contained 8,807,076 bytes. Taiwan's portal returned HTTP 403. The request to Spain's portal failed with a general transport error. Those two attempts count toward fetch success only.

| Check | Agreement or success |
| --- | ---: |
| Download | 34/36 (94.4%) |
| Match count | 1,063/1,088 (97.7%) |
| First result | 1,077/1,088 (99.0%) |
| Ordered results | 1,041/1,088 (95.7%) |
| Ordered results, excluding shared empty sets | 763/810 (94.2%) |
| All selectors on a page | 29/34 (85.3%) |
| Element tree | 26/34 (76.5%) |
| Ordered href output | 32/34 (94.1%) |
| Normalized text | 27/34 (79.4%) |
| All selectors, href output, and text | 24/34 (70.6%) |

### What counts as a match

- **Selectors.** The [32 selectors](compatibility.cjs) cover tags, attributes, classes, IDs, descendants, and direct children. For each page and selector, Certus runs `query` and `query-all` independently. Chromium uses `querySelectorAll` and the first item in that list. The reference contains 1,088 cases. Both engines returned empty lists in 278 cases. The nonempty metric keeps every case where either engine found anything.
- **Identity.** The two parsers can split text nodes differently. The comparator maps each element to its one-based position in document order and its lowercased tag name. One extra element can shift later positions even when the visible text agrees. Equal positions and tags alone cannot distinguish two same-tag elements that exchanged content.
- **Tree.** Every lowercased element name and parent position must agree. The tree check ignores attributes and text. A parent mismatch can leave every tested selector unchanged.
- **Links.** The number of `a[href]` elements and the entire newline-delimited `matches-attr` output must equal Chromium's ordered `getAttribute('href')` values with one newline appended per value. Relative URLs stay relative. This directly checks the CLI format, which cannot distinguish every possible placement of embedded newlines. On 33 pages with links in either parser, 31 matched.
- **Text.** The reference walks Chromium's DOM, skipping `head`, `script`, `style`, `template`, `iframe`, hidden elements, and subtrees with `aria-hidden="true"`. It includes image alt text and separators for the [extractor's block and table rules](../parse/src/extract.rt). Both outputs collapse whitespace and trim the ends. This measures static extraction without CSS visibility or layout.
- **Combined result.** A page passes when all ordered selector results, the href output, and normalized text agree. Tree equality is reported separately. A failed comparison stays in the report. A tool crash, changed input hash, or invalid node ID stops the benchmark.

### Initial differences

| Observation | Impact |
| --- | --- |
| Named character references | The first text differences on Python, Rust, PostgreSQL, NPR, WordPress, and the UN involved unresolved references such as `&trade;`, `&mdash;`, or `&middot;`. A diagnostic pass decoding remaining named references in Certus output resolved five pages. NPR still differed. |
| Malformed SVG attribute on CERN | A stray quote caused Certus to treat the rest of the page as text. Certus found 373 elements and 62 links. Chromium found 823 elements and 119 links. Removing the extra quote in a local copy restored text agreement. |
| Omitted end tags on SQLite | The first tree difference was the parent of a list item. The page also contained unclosed anchors. Chromium produced 84 links and Certus produced 80. |
| Document structure | On React, Kubernetes, and PostgreSQL, parent relationships differed while all 32 ordered queries agreed. The Guardian, UN, and Vercel had 6, 14, and 1 differing ordered queries, respectively. |

The diagnostic edits above did not affect the scores or timings. These findings guided the [first parser update](#first-parser-update).

### Initial timings

| Operation | Median | p95 |
| --- | ---: | ---: |
| Download (ms) | 369.73 | 1,614.60 |
| Parse (µs) | 66.32 | 558.60 |
| Query (µs) | 14.15 | 156.46 |
| Markdown (µs) | 194.67 | 1,966.29 |

Each successful page contributes one observation to each row. Download time measures one [Certus client](../transport/client.py) call per URL, including worker startup, DNS, policy checks, TLS, redirects, transfer, decompression, and interprocess communication. There were no application-level retries. Network conditions and page sizes vary by site.

The offline benchmark runs the Rattle O3 parser after closing Chromium. Each mode gets a warm-up probe, then nine timed batches with execution order rotated. The probe selects a batch size targeting about 10 ms. The per-page observation is the median batch time divided by its iteration count. The table reports the median and nearest-rank p95 across pages. The p95 describes variation across the sample. Each site has only one download measurement.

- `bench` measures parsing, tree construction, and deallocation in memory.
- `bench-query` collects all `a[href]` matches on a prebuilt tree.
- `bench-markdown` generates full-page Markdown on a prebuilt tree. Only the plain-text output is checked against the reference.

The parser timers exclude process startup and input and output transfers. Chromium serves as the correctness reference only. The measurements used an AMD Ryzen AI Max+ 395, logical CPU 14 for offline work, Linux x86-64, Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. The [raw report](compatibility-results.json) records the Rattle revision, parser digest, input hashes, batch sizes, and durations. Other workloads shared the host. An earlier run on the same bytes had a median parse time of 85.58 µs and identical compatibility results.

### Initial results by page

| Page | Fetch (ms) | Parse (µs) | Ordered queries | Tree | Hrefs | Text |
| --- | ---: | ---: | ---: | --- | --- | --- |
| [python](https://www.python.org/) | 167.4 | 47.1 | 32/32 | Yes | Yes | No |
| [rust](https://rust-lang.org/) | 184.5 | 13.4 | 32/32 | Yes | Yes | No |
| [go](https://go.dev/) | 286.2 | 42.2 | 32/32 | Yes | Yes | Yes |
| [node](https://nodejs.org/en) | 212.3 | 168.5 | 32/32 | Yes | Yes | Yes |
| [sqlite](https://sqlite.org/) | 383.6 | 9.4 | 22/32 | No | No | Yes |
| [postgresql](https://www.postgresql.org/) | 1327.6 | 19.6 | 32/32 | No | Yes | No |
| [rust-book](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html) | 215.7 | 34.1 | 32/32 | Yes | Yes | Yes |
| [mdn](https://developer.mozilla.org/en-US/docs/Web/API/Document/querySelector) | 299.6 | 108.7 | 32/32 | Yes | Yes | Yes |
| [python-docs](https://docs.python.org/3/library/html.parser.html) | 171.0 | 60.3 | 32/32 | Yes | Yes | Yes |
| [react](https://react.dev/learn) | 348.9 | 163.6 | 32/32 | No | Yes | Yes |
| [kubernetes](https://kubernetes.io/docs/concepts/overview/) | 392.5 | 392.7 | 32/32 | No | Yes | Yes |
| [w3c](https://www.w3.org/TR/WCAG22/) | 408.4 | 412.1 | 32/32 | Yes | Yes | Yes |
| [hacker-news](https://news.ycombinator.com/) | 307.6 | 42.1 | 32/32 | Yes | Yes | Yes |
| [bbc](https://www.bbc.com/news) | 313.7 | 158.8 | 32/32 | Yes | Yes | Yes |
| [guardian](https://www.theguardian.com/international) | 303.9 | 558.6 | 26/32 | No | Yes | Yes |
| [npr](https://www.npr.org/) | 455.1 | 697.8 | 32/32 | Yes | Yes | No |
| [arxiv](https://arxiv.org/) | 198.8 | 28.4 | 32/32 | Yes | Yes | Yes |
| [wordpress](https://wordpress.org/news/) | 646.8 | 72.4 | 32/32 | Yes | Yes | No |
| [nasa](https://www.nasa.gov/) | 398.7 | 200.1 | 32/32 | Yes | Yes | Yes |
| [govuk](https://www.gov.uk/) | 1281.2 | 49.1 | 32/32 | Yes | Yes | Yes |
| [usa](https://www.usa.gov/) | 476.7 | 30.6 | 32/32 | Yes | Yes | Yes |
| [europa](https://european-union.europa.eu/index_en) | 952.5 | 55.0 | 32/32 | Yes | Yes | Yes |
| [un](https://www.un.org/en/) | 389.0 | 92.9 | 18/32 | No | Yes | No |
| [cern](https://home.cern/) | 1614.6 | 117.2 | 16/32 | No | No | No |
| [taiwan](https://www.gov.tw/) | Failed | — | — | — | — | — |
| [japan](https://www.digital.go.jp/) | 366.4 | 58.9 | 32/32 | Yes | Yes | Yes |
| [france](https://www.service-public.fr/) | 2606.5 | 46.1 | 32/32 | Yes | Yes | Yes |
| [germany](https://www.bundesregierung.de/breg-de) | 1205.4 | 172.8 | 32/32 | Yes | Yes | Yes |
| [spain](https://www.lamoncloa.gob.es/) | Failed | — | — | — | — | — |
| [brazil](https://www.gov.br/pt-br) | 1375.8 | 82.5 | 32/32 | Yes | Yes | Yes |
| [github](https://github.com/) | 353.7 | 244.4 | 32/32 | Yes | Yes | Yes |
| [pypi](https://pypi.org/) | 95.7 | 19.8 | 32/32 | Yes | Yes | Yes |
| [npm](https://www.npmjs.com/) | 373.1 | 13.7 | 32/32 | Yes | Yes | Yes |
| [crates](https://crates.io/) | 312.9 | 3.4 | 32/32 | Yes | Yes | Yes |
| [mozilla](https://www.mozilla.org/en-US/) | 466.4 | 78.5 | 32/32 | Yes | Yes | Yes |
| [vercel](https://vercel.com/) | 295.9 | 212.3 | 31/32 | No | Yes | Yes |

## Reproduce the benchmark

To inspect the recorded results, run this command from the repository root. It needs only Python.

```sh
python3 bench/compatibility_report.py bench/compatibility-optimized.json
```

To collect a new sample, follow the [Rattle setup](../README.md#quick-start) and install [Playwright and Chromium](../README.md#chromium-demo). The test below checks inert documents, including malformed HTML, and intentionally perturbs the reference to verify that the comparator detects mismatches.

```sh
./build.sh
export NODE_PATH="$PWD/.work/node_modules"
node --test bench/compatibility.test.cjs
python3 bench/capture.py --live
node bench/compatibility.cjs
python3 bench/compatibility_report.py
```

Only the capture step contacts the listed sites. It makes one stateless fetch per URL, follows allowed redirects, and replaces the local manifest in `.work/compatibility/`. Page bodies remain local. Reuse the last two commands to compare the same inputs offline. To match the recorded CPU affinity, use `taskset -c 14 node bench/compatibility.cjs` if CPU 14 is available.

The offline comparator verifies each body against its manifest and writes `.work/compatibility-results.json`. In each page's `comparison` object, the count arrays follow the top-level selector list. The mismatch and shared-empty arrays contain zero-based selector indices. Compare SHA-256 digests across captures before attributing changes to a parser revision. Public pages change over time.

### Compare two parser binaries

To measure a change on the same host, save the baseline executable outside Bazel's output tree before rebuilding. Keep the captured pages and manifest in place. The following command assumes the older binary is at `.work/certus-baseline` and the current build is in `bazel-bin`.

```sh
export NODE_PATH="$PWD/.work/node_modules"
node bench/compatibility.cjs --baseline .work/certus-baseline
python3 bench/compatibility_report.py
```

This mode compares the current build with Chromium and measures both binaries after Chromium exits. It warms up both implementations, uses identical iteration counts per page and operation, and runs 12 rounds. It alternates the binary order every round and rotates the three operations. The report records both binary digests and both sets of raw batch timings. The median per-page change is the median of the current-to-baseline time ratios minus one. It can differ from the ratio of the two overall medians.
