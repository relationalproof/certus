# First evaluation on 100 new sites

On December 19, 2026, Certus downloaded **83 of 100** pages from sites selected before the run. On **75 of 83 downloads (90.4%)**, all 32 ordered CSS queries, ordered link output, and normalized text agreed with Chromium. That gives **75 of 100 attempts** with both a successful download and combined agreement.

[First-run data](holdout-results.json) · [Regression replay](#replay-after-parser-fixes) · [Frozen protocol and URLs](https://github.com/relationalproof/certus/commit/510cbd4) · [Replay code](https://github.com/relationalproof/certus/commit/90e4c03) · [Reproduction instructions](#reproduce-the-report)

This measures the initial HTML with scripts disabled. **Agreement can include an empty page or a verification prompt.** Both parsers extracted zero text and zero links from the 212-byte NUS response. Booking.com returned a JavaScript verification prompt with no links. Both count as combined matches. We did not check whether users could complete tasks on these sites.

## Results

The 83 downloads contained 36,448,212 bytes with 83 distinct SHA-256 digests. Of 2,656 selector cases, 704 returned no matches in either parser. The remaining 1,952 give a more informative measure of ordered selector agreement.

| Check | Agreement or success |
| --- | ---: |
| Download | 83/100 (83.0%) |
| Match count | 2,639/2,656 (99.4%) |
| First result | 2,607/2,656 (98.2%) |
| Ordered results | 2,562/2,656 (96.5%) |
| Ordered results, excluding shared empty sets | 1,858/1,952 (95.2%) |
| All selectors on a page | 76/83 (91.6%) |
| Element tree | 75/83 (90.4%) |
| Ordered href output | 82/83 (98.8%) |
| Normalized text | 81/83 (97.6%) |
| All selectors, href output, and text | 75/83 (90.4%) |
| Download and combined agreement | 75/100 (75.0%) |

The tree and combined scores cover different pages. NUS passed the combined check with a different parent for its body. The pandas tree matched, but text differed. **74 of 83** downloads passed both checks.

### Results by group

The denominator for the tree check is successful downloads in each group. With only ten attempts per group, a single failure moves the per-attempt score by ten percentage points.

| Group | Downloaded | Combined per download | Combined per attempt | Element tree |
| --- | ---: | ---: | ---: | ---: |
| projects | 9/10 | 9/9 (100.0%) | 9/10 (90.0%) | 9/9 (100.0%) |
| documentation | 10/10 | 9/10 (90.0%) | 9/10 (90.0%) | 10/10 (100.0%) |
| publishers | 8/10 | 6/8 (75.0%) | 6/10 (60.0%) | 6/8 (75.0%) |
| universities | 8/10 | 7/8 (87.5%) | 7/10 (70.0%) | 6/8 (75.0%) |
| culture | 7/10 | 7/7 (100.0%) | 7/10 (70.0%) | 7/7 (100.0%) |
| public | 8/10 | 7/8 (87.5%) | 7/10 (70.0%) | 7/8 (87.5%) |
| science | 6/10 | 6/6 (100.0%) | 6/10 (60.0%) | 6/6 (100.0%) |
| software | 10/10 | 10/10 (100.0%) | 10/10 (100.0%) | 10/10 (100.0%) |
| retail-travel | 8/10 | 6/8 (75.0%) | 6/10 (60.0%) | 6/8 (75.0%) |
| international | 9/10 | 8/9 (88.9%) | 8/10 (80.0%) | 8/9 (88.9%) |

### Download failures

All 17 failures were HTTP responses. The run made no second attempts.

| HTTP status | Sites |
| --- | --- |
| 401 | Reuters |
| 403 | Blender, The Economist, Oxford, Melbourne, Smithsonian, MoMA, New Zealand, Sweden, NOAA, USGS, Science, PLOS, eBay, Etsy, El País |
| 429 | The Metropolitan Museum of Art |

### Where the parsers differed

The observations below come from inspecting the frozen inputs and the first differing outputs after scoring. One structural difference can shift many later element positions. Berkeley and Airbnb together accounted for **44 of 94** ordered query mismatches. Their link output and normalized text both matched.

| Site | Ordered query mismatches | Observation |
| --- | ---: | --- |
| Berkeley | 24 | Certus created a second `html` element after conditional comments. Chromium kept one. |
| AP News | 21 | Certus placed a `div` under the head where Chromium had already opened the body. Normalized text also differed. |
| Airbnb | 20 | Two consecutive `html` start tags produced an extra root descendant in Certus. |
| Swiss government | 12 | Chromium created two line breaks from consecutive `</br>` tags. Certus skipped them. |
| Central News Agency | 11 | Nested anchors inside a news card led to different parents and 410 hrefs in Certus versus 412 in Chromium. |
| Patagonia | 5 | The first difference was an inline SVG under the head. Chromium inserted the body before it. |
| The Verge | 1 | A `meta` tag preceded the explicit head. Chromium inserted the head earlier. |
| NUS | 0 | Without an explicit head end tag, Certus placed the body under the head. |
| pandas | 0 | Chromium decoded the semicolonless `&copy` reference. Certus preserved it as text. |

### Timing

| Operation | Median | p95 |
| --- | ---: | ---: |
| Download (ms) | 502.46 | 2,020.42 |
| Parse (µs) | 176.23 | 1,499.31 |
| Query (µs) | 42.79 | 367.00 |
| Markdown (µs) | 636.11 | 4,376.64 |

Download timing measures one live fetch per successful URL, including redirects. Offline timing uses the Rattle O3 executable on logical CPU 14 of an AMD Ryzen AI Max+ 395. The query workload selects `a[href]`. Query and Markdown reuse a parsed tree. These times exclude Chromium and process startup. Page sizes and host load vary, so use paired measurements on identical bytes for future speed comparisons.

The run used [Rattle 3237c14](https://github.com/anthropics/rattle/commit/3237c1496bb7566637d2bacf51c67d8c984d4e56), Node.js 26.13.1, Playwright 1.58.2, and Chromium 145.0.7632.6. The [JSON report](holdout-results.json) contains per-page measurements, all raw batch times, mismatch indices, and tool versions. The test used the same parser binary and selector list as the [development replay](COMPATIBILITY.md#optimized-parser).

## Replay after parser fixes

The [updated parser](https://github.com/relationalproof/certus/commit/0e008b1) matched Chromium on all 83 cached pages. **The original holdout score remains 75/83.** We used the observed differences to develop the fixes, so this replay measures regression coverage. Neither the replay nor the fixes recovered the 17 failed downloads.

| Check | First evaluation | Replay |
| --- | ---: | ---: |
| Ordered results | 2,562/2,656 | 2,656/2,656 |
| Ordered results excluding shared empty sets | 1,858/1,952 | 1,952/1,952 |
| All selectors on a page | 76/83 | 83/83 |
| Element tree | 75/83 | 83/83 |
| Ordered href output | 82/83 | 83/83 |
| Normalized text | 81/83 | 83/83 |
| Combined agreement | 75/83 | 83/83 |
| Download and combined agreement | 75/100 | 83/100 |

The parser now handles repeated document starts, missing head boundaries, bare `</br>` tags, and some nested anchors inside blocks. It distinguishes text and attribute rules for 106 legacy character references. The [HTML guide](../html/README.md) describes the remaining limits. The separate [development replay](compatibility-post-holdout.json) retained all 1,088 ordered results and matched all 34 element trees, link outputs, and normalized texts.

The [raw holdout replay](holdout-replay.json) includes 12 paired batches per operation on logical CPU 14. The baseline digest equals the first evaluation's parser digest. The input digests, Chromium version, and Chromium selector counts were unchanged across each sample. The query selects `a[href]` on a prebuilt tree. Host load varied. Read the small timing differences as observations from this run.

| Operation | Baseline median | Updated median | Median per-page change |
| --- | ---: | ---: | ---: |
| Parse | 222.57 µs | 232.87 µs | +3.6% |
| Query | 43.89 µs | 43.51 µs | −3.5% |
| Markdown | 651.88 µs | 685.60 µs | +0.9% |

Each change is the median of per-page time ratios minus one. Only 21 of 83 pages parsed faster. The [paired benchmark instructions](COMPATIBILITY.md#compare-two-parser-binaries) also work with `--holdout`. To inspect this run offline, use `python3 bench/compatibility_report.py bench/holdout-replay.json`.

## Protocol frozen before capture

The [site list](holdout.json) contains ten groups of ten public HTTPS URLs. We selected these sites by hand to include documentation, multilingual content, older markup, and modern applications. Each has a distinct host outside the [development set](sites.json) and the earlier [five-page benchmark](html.py). The groups have equal numbers of attempted downloads. This convenience sample cannot estimate compatibility across the web.

- Freeze the [Certus parser](https://github.com/relationalproof/certus/commit/0390857), the 32 [selectors and comparison rules](compatibility.cjs), and the site list before fetching any page.
- Make one stateless Certus download attempt per URL in list order. Follow normal redirect and resource limits. Keep errors in the download denominator. Do not retry or replace failed sites. Include every accepted HTML response, even if it looks like a challenge or an empty app shell.
- Compare the exact captured bytes against Chromium's inert HTML parser offline. Disable external requests and page scripts. Stop the evaluation on a tool failure or digest mismatch. Keep HTML local.
- The primary outcome is the fraction of downloaded pages where **all 32 ordered selector results, ordered href output, and normalized text** agree. Also report this count out of all 100 attempts. Score the element tree separately. Report selector agreement both including and excluding shared empty results. Use the [original metric definitions](COMPATIBILITY.md#what-counts-as-a-match).
- Measure live download time separately. For each downloaded page, run nine warmed batches per operation on one logical CPU, rotating parse, query, and Markdown. Report the median and nearest-rank p95 across per-page medians. No performance comparison across different sets of pages is planned.
- Publish the first results before tuning the parser. Future runs on these inputs count as regression tests.

The SHA-256 digest of the frozen URL list is `d8cd5ea4b5506c6db17e601f56901df1be77d454419f3affc1855f1d8a2cf589`. The parser digest is `299bc0073757e91f30de3809fbdfcf855444e08b32822d284cbec19b9fa55764`.

## Reproduce the report

From the repository root, use Python to print the summary, group results, and all 100 page rows without downloading anything.

```sh
python3 bench/compatibility_report.py bench/holdout-results.json
```

For a new capture, follow the [build instructions](../README.md#quick-start) and [Playwright setup](../README.md#chromium-demo). The live command replaces the local holdout manifest and page files. Skip it to reuse an existing capture. The development sample lives in a separate directory.

```sh
./build.sh
export NODE_PATH="$PWD/.work/node_modules"
node --test bench/compatibility.test.cjs
python3 bench/capture.py --live --holdout
taskset -c 14 node bench/compatibility.cjs --holdout
python3 bench/compatibility_report.py .work/holdout-results.json
```

Choose an available logical CPU if CPU 14 is unavailable. The offline comparator verifies the URL list and page hashes under `.work/holdout/`. It writes `.work/holdout-results.json` and leaves the published report untouched. Public pages change, and the original HTML stays local. Check page hashes before comparing any new capture with the recorded run.
