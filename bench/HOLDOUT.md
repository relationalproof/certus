# First evaluation on 100 new sites

## Protocol frozen before capture

The [site list](holdout.json) contains ten groups of ten public HTTPS URLs. We selected these sites by hand to include documentation, multilingual content, older markup, and modern applications. Each has a distinct host outside the [development set](sites.json) and the earlier [five-page benchmark](html.py). The groups have equal numbers of attempted downloads. This convenience sample cannot estimate compatibility across the web.

- Freeze the [Certus parser](https://github.com/relationalproof/certus/commit/0390857), the 32 [selectors and comparison rules](compatibility.cjs), and the site list before fetching any page.
- Make one stateless Certus download attempt per URL in list order. Follow normal redirect and resource limits. Keep errors in the download denominator. Do not retry or replace failed sites. Include every accepted HTML response, even if it looks like a challenge or an empty app shell.
- Compare the exact captured bytes against Chromium's inert HTML parser offline. Disable external requests and page scripts. Stop the evaluation on a tool failure or digest mismatch. Keep HTML local.
- The primary outcome is the fraction of downloaded pages where **all 32 ordered selector results, ordered href output, and normalized text** agree. Also report this count out of all 100 attempts. Score the element tree separately. Report selector agreement both including and excluding shared empty results. Use the [original metric definitions](COMPATIBILITY.md#what-counts-as-a-match).
- Measure live download time separately. For each downloaded page, run nine warmed batches per operation on one logical CPU, rotating parse, query, and Markdown. Report the median and nearest-rank p95 across per-page medians. No performance comparison across different sets of pages is planned.
- Publish the first results before tuning the parser. Future runs on these inputs count as regression tests.

The SHA-256 digest of the frozen URL list is `d8cd5ea4b5506c6db17e601f56901df1be77d454419f3affc1855f1d8a2cf589`. The parser digest is `299bc0073757e91f30de3809fbdfcf855444e08b32822d284cbec19b9fa55764`.
