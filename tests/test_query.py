"""Functional tests for byte-oriented attributes, selectors, and extraction."""
from html.entities import html5
import random
import subprocess
import unittest

from test_html import BINARY, run


class Query(unittest.TestCase):
    def test_attributes(self):
        page = b"""<a ID=first id=duplicate disabled data-X='a > b' href="/?x=1&amp;y=2" title="">"""
        for key, expected in [("id", b"first"), ("DISABLED", b""), ("data-x", b"a > b"),
                              ("href", b"/?x=1&y=2"), ("title", b"")]:
            self.assertEqual(run(page, "attr", "1", key), expected + b"\n")
        for key in ["missing", "data", "hrefx"]:
            self.assertEqual(subprocess.run([BINARY, "attr", "1", key], input=page).returncode, 3)

    def test_compound(self):
        page = b"""<main id=doc><A class="one two" DATA-K="x>y">text</A><p><a class="two">go</a></p><a></a></main>"""
        for selector, ids in [
            ("#doc  a", [2, 5, 7]), ("main > a", [2, 7]), ("main>p>a", [5]),
            ("MAIN#doc > a.one.two[data-k='x>y']", [2]), ("main > *", [2, 4, 7]),
            ("[data-k]", [2]), (".two", [2, 5]), ("a.tw", []), ("#DOC", []),
            ("  main  p > a.two  ", [5]), (".two.one", [2]), ("main main a", []),
        ]:
            with self.subTest(selector=selector):
                result = [int(x) for x in run(page, "querySelectorAll", selector).splitlines()]
                self.assertEqual(result, ids)
                self.assertEqual(run(page, "querySelector", selector),
                                 f"{ids[0]}\n".encode() if ids else b"")

    def test_entities(self):
        page = '<div id="寶&#x5bf6;" class="a&#32;b">x&#65;&#x1F30E;&amp;lt;&unknown;</div>'.encode()
        self.assertEqual(run(page, "query", "#寶寶.b"), b"1\n")
        self.assertEqual(run(page, "text"), "xA🌎&lt;&unknown;\n".encode())

    def test_all_named_references(self):
        # Attribute output preserves whitespace, including Tab, NewLine, and nbsp.
        keys = sorted(key for key in html5 if key.endswith(";"))
        self.assertEqual(len(keys), 2125)
        page = '<p title="' + '|'.join('&' + key for key in keys) + '">'
        expected = '|'.join(html5[key] for key in keys) + '\n'
        self.assertEqual(run(page.encode(), "attr", "1", "title"), expected.encode())

    def test_all_legacy_named_references(self):
        keys = sorted(key for key in html5 if not key.endswith(";"))
        self.assertEqual(len(keys), 106)
        text = "|".join("&" + key for key in keys)
        expected = ("|".join(html5[key] for key in keys) + "\n").encode()
        self.assertEqual(run(text.encode(), "text"), expected)
        self.assertEqual(run(f'<p title="{text}">'.encode(), "attr", "1", "title"), expected)

    def test_legacy_reference_context_and_longest_match(self):
        page = b'<p title="&notin &amp=1 &copy!">&notin; &notin &amp=1 &copy!</p>'
        self.assertEqual(run(page, "text"), "∉ ¬in &=1 ©!\n".encode())
        self.assertEqual(run(page, "attr", "1", "title"), "&notin &amp=1 ©!\n".encode())
        self.assertEqual(run(b'<img alt="&copy2026 &copy">', "text"), "&copy2026 ©\n".encode())
        self.assertEqual(run(b"<p>&copy2026 &amp;copy &trade</p>", "text"), "©2026 &copy &trade\n".encode())

    def test_named_references_are_case_sensitive_and_decoded_once(self):
        page = (b'<p id="x&trade;">&NotEqualTilde; &mdash; &rsquo; &equiv; &middot; '
                b'&reg; &amp;trade; &TRADE; &TrAdE; &trade &amp;&lt;</p>')
        self.assertEqual(run(page, "query", "#x™"), b"1\n")
        self.assertEqual(run(page, "text"), "≂\u0338 — ’ ≡ · ® &trade; ™ &TrAdE; &trade &<\n".encode())

    def test_numeric_reference_boundaries(self):
        self.assertEqual(run(b"<p>Gracie&#39s &#x41g&#X42; &#65&#66</p>", "text"),
                         b"Gracie's AgB AB\n")
        self.assertEqual(run(b'<a title="&#x80 &#159; &#xD800; &#0; &#1114112;">',
                             "attr", "1", "title"), "€ Ÿ � � �\n".encode())
        self.assertEqual(run(b"<p>&#; &#x; &#xyz &#-2; &amp;#65;</p>", "text"),
                         b"&#; &#x; &#xyz &#-2; &#65;\n")
        page = b"<p>&#" + b"9" * 4096 + b"X &#x" + b"0" * 4096 + b"1f30e;</p>"
        self.assertEqual(run(page, "text"), "�X 🌎\n".encode())

    def test_reject(self):
        for css in ["", " ", "a >", "a>>b", ">", "[", "a[]", "[a='x]", "a#", ".",
                    "a[b=]", "a:visited", "a+b", "a,b", "a]*", "p * >"]:
            result = subprocess.run([BINARY, "query", css], input=b"<a>", capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (2, b""), css)

    def test_generated(self):
        # Independent oracle over known attributes and a fixed tree shape.
        rng = random.Random(45)
        parts = ["<section>"]
        ids = []
        for i in range(500):
            value = rng.choice(["blue", "blue green", "green", "blueish", "green\tblue"])
            state = rng.choice(["no", "yes"])
            parts.append(f'<p class="{value}" data-ok={state}><a href="/{i}">hit</a></p>')
            if "blue" in value.split() and state == "yes":
                ids.append(3 + i * 3)
        page = "".join(parts).encode()
        got = run(page, "query-all", "section > p.blue[data-ok=yes] a[href]")
        self.assertEqual(list(map(int, got.splitlines())), ids)

    def test_table(self):
        page = b"<table><tr><td>x</td><tr><td>y</td></tr></table>"
        self.assertEqual(run(page, "query-all", "table > tbody > tr"), b"3\n6\n")
        self.assertEqual(run(page, "query", "tbody"), b"2\n")
        self.assertEqual(run(page, "query-all", "tbody[id]"), b"")
        explicit = b"<table><tbody id=x><tr><td></td></tr></tbody></table>"
        self.assertEqual(run(explicit, "query-all", "tbody#x > tr"), b"3\n")

    def test_template_and_body(self):
        page = (b'<html><body><template><template><a></a></template>'
                b'<script>"</template>"</script><a/></template><a/></body><script></script></html>')
        self.assertEqual(run(page, "query-all", "a"), b"4\n")
        self.assertEqual(run(page, "query-all", "body > script"), b"5\n")

    def test_document_boundaries(self):
        page = (b"<html><head></head> <script>init()</script><meta name='v'>"
                b"<body><p>page</p></body></html><script>later()</script><b>end</b>")
        self.assertEqual(run(page, "query-all", "head > script"), b"4\n")
        self.assertEqual(run(page, "query-all", "head > meta"), b"6\n")
        self.assertEqual(run(page, "query-all", "html > body"), b"7\n")
        self.assertEqual(run(page, "query-all", "body > script"), b"10\n")
        self.assertEqual(run(page, "text"), b"page\nend\n")
        self.assertEqual(run(b"<head></head>read <b>more</b>", "text"), b"read more\n")


class Extraction(unittest.TestCase):
    def test_markdown(self):
        page = b"""<head><title>skip</title></head><body><h1>One</h1>
        <main><p>See <a href='/x?a=1&amp;b=2'>this</a>.</p>
        <ul><li><strong>two</strong></li><li><em>three</em></li></ul></main></body>"""
        self.assertEqual(run(page, "markdown"), b"# One\nSee [this](/x?a=1&b=2).\n- **two**\n- *three*\n")
        self.assertEqual(run(page, "text", "main"), b"See this.\ntwo\nthree\n")
        self.assertEqual(run(page, "markdown", "li"), b"- **two**\n")
        self.assertEqual(run(page, "markdown", "aside"), b"")

    def test_skip_and_links(self):
        page = (b'<p hidden><strong>no</strong></p><div aria-hidden="true">no</div>'
                b'<script>no</script><style>no</style><a href="/blank"><img></a>'
                b'<a href="javascript:bad">keep</a><br><img alt="one &amp; two">')
        self.assertEqual(run(page, "markdown"), b"keep\none & two\n")
        self.assertEqual(run(page, "text", "strong"), b"")
        self.assertEqual(run(page, "text"), b"keep\none & two\n")
