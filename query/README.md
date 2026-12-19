# Static HTML queries and extraction

Run `./bazelw build //parse:certus_html` from the repository root. Each command reads the same HTML from stdin. Node IDs are one-based line numbers in `dump` and include text and implied `tbody` nodes. Query again whenever the HTML changes.

```sh
bin=bazel-bin/parse/certus_html
page='<main><h1>Docs</h1><p><a class="ref" data-lang="en" href="/guide">Guide</a></p></main>'
printf %s "$page" | "$bin" query 'main > p a.ref[data-lang=en]'
printf %s "$page" | "$bin" query-all 'a[href]'
printf %s "$page" | "$bin" attr 5 href
printf %s "$page" | "$bin" text main
printf %s "$page" | "$bin" markdown main
```

Both queries print `5`. The attribute command prints `/guide`. The last command produces two lines.

```markdown
# Docs
[Guide](/guide)
```

| Command | Output |
| --- | --- |
| `query CSS` or `querySelector CSS` | ID of the first matching element |
| `query-all CSS` or `querySelectorAll CSS` | All matching IDs in document order, one per line |
| `attr ID NAME` | Decoded value of the first attribute with this name, or a blank line for a Boolean or empty attribute |
| `text [CSS]` | Text of the entire page or the first matching subtree |
| `markdown [CSS]` | Simplified Markdown for the entire page or the first matching subtree |
| `matches-text CSS`, `matches-markdown CSS` | All matching subtrees in document order, emitting nested content only once |
| `matches-attr CSS NAME` | The specified attribute of each match in document order, skipping elements without it |

All commands also work through `./certus html`. For [live page fetching](../transport/README.md), `--select` extracts all matching subtrees by default.

A query with no matches exits with code 0 and empty stdout. Invalid syntax or arguments return 2. A missing node ID or attribute returns 3. Each ID represents a position in one parse.

## Supported selectors

- Combine `*`, tag names, `#id`, `.class`, `[attr]`, and `[attr=value]`. Use whitespace for descendants and `>` for direct children. Names may contain ASCII letters, digits, underscores, hyphens, and non-ASCII bytes. Attribute values can use single or double quotes. Groups, sibling combinators, pseudo-classes, and CSS escapes are unsupported.
- Tag and attribute names ignore ASCII case. Values, IDs, and classes are case-sensitive. Class names split on ASCII whitespace. The first duplicate attribute wins. The query engine parses attributes on demand from the original tags, so tree construction timing excludes full attribute parsing.
- Text and attribute decoding supports decimal and hexadecimal references with an optional semicolon and all 2,125 semicolon-terminated HTML5 names. The 106 legacy names can omit the semicolon. Text uses the longest matching prefix. In an attribute, a following ASCII letter, digit, or equals sign prevents decoding a name without its semicolon. The decoder preserves unknown references and decodes each reference once. Named references can produce two Unicode characters. `&nbsp;` produces U+00A0. Run `python3 tools/generate_entities.py` to regenerate the [lookup table](src/entities.rt) from Python's `html.entities.html5`. Input uses UTF-8 bytes without automatic transcoding.
- The [extractor](../parse/src/extract.rt) reconstructs closing events from parent links, collapses whitespace, and skips `head`, `script`, `style`, `iframe`, `template`, `hidden`, and `aria-hidden=true` subtrees. It supports headings, lists, block quotes, bold and italic text, inline code, image alt text, and some links. It preserves relative paths and keeps label text when it cannot emit a link. It applies no CSS, runs no JavaScript, and offers no guarantee of complete Markdown escaping or sanitization.

## Verification and compatibility

The [query library](src/lib.rt) uses `#![total]` throughout and shares [Rattle's verification assumptions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md). The [specification](specs/Lib.antt), [loop invariants](proofs/Invariants.antt), and [proofs](proofs/Lib.antt) cover three groups of properties.

- The scanner and single-attribute parser agree with the specification on name, value, and next cursor. On success, the name is nonempty, the cursor advances, and spans stay in bounds.
- The Boolean checks for children and descendants match their specifications. Every pass preserves one flag per node. Individual element tests reject text nodes.
- The collector selects exactly the positions whose flags are true, using one-based IDs. On success, `query_selector_all` returns strictly increasing, unique IDs within bounds.

[Tests](../tests/test_query.py) cover full selector behavior, lookup across attributes, decoding, and Markdown output. Cases include 500 attribute variations, invalid syntax, nested templates, tables, and formatting. The local theorems leave end-to-end browser equivalence unproven.

The [Chromium comparison](../bench/dom.cjs) used `DOMParser` to build inert documents from five [cached pages](../bench/html-results.json). It compared first and full results for 22 selectors per page using element preorder indices. All 110 cases matched Chromium 145.0.7632.6. Follow the [Playwright setup](../README.md#chromium-demo) and [HTML benchmark instructions](../html/README.md#real-page-benchmarks) to prepare the dependencies and samples. Then run this command from the repository root.

```sh
NODE_PATH="$PWD/.work/node_modules" node bench/dom.cjs
```
