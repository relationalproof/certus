"""Check arena structure and byte spans, independently of the Rust baseline."""
from pathlib import Path
import random
import subprocess
import unittest

BINARY = Path(__file__).resolve().parents[1] / "bazel-bin/parse/certus_html"


def run(data, *args):
    return subprocess.check_output([BINARY, *args], input=data, timeout=10)


class HTML(unittest.TestCase):
    def tree(self, data, *, ordered_spans=True):
        result, end = [], 0
        for line in run(data, "dump").splitlines():
            parent, kind, start, stop = line.split()
            parent, start, stop = int(parent), int(start), int(stop)
            self.assertTrue(0 <= parent <= len(result))
            if parent:
                self.assertIn(result[parent - 1][1], (b"E", b"B", b"D", b"H"))
            self.assertIn(kind, (b"E", b"T", b"B", b"D", b"H"))
            self.assertTrue(0 <= start < stop <= len(data))
            if ordered_spans:
                self.assertLessEqual(end, start)
            result.append((parent, kind, data[start:stop]))
            end = stop
        return result

    def test_quotes_comments_and_bytes(self):
        data = """<!doctype html><!-- > <fake> --><P a='>' b="x>y">嗨&lt;<br>!</p>""".encode()
        self.assertEqual(self.tree(data), [
            (0, b"E", b"P"), (1, b"T", "嗨&lt;".encode()),
            (1, b"E", b"br"), (1, b"T", b"!")])

    def test_raw_text(self):
        for tag in [b"script", b"style", b"textarea", b"title", b"iframe", b"xmp", b"noembed", b"noframes"]:
            text = b'if (x < y) "<b></' + tag + b'-other>"'
            data = b"<" + tag + b">" + text + b"</" + tag.upper() + b"><img/>"
            self.assertEqual(self.tree(data), [(0, b"E", tag), (1, b"T", text),
                                               (0, b"E", b"img")])

    def test_text_scan_at_word_boundaries(self):
        # Exercise every byte lane, short tails and adjacent '<' and '=' bytes.
        for n in range(33):
            prefix = (b"=\xff\x00\x80" * 8)[:n]
            text = prefix + b"<=</scriptX>" + prefix
            data = prefix + b"<script>" + text + b"</script><b>ok</b>" + prefix
            expected = [(0, b"T", prefix)] if prefix else []
            expected += [(0, b"E", b"script"), (len(expected) + 1, b"T", text),
                         (0, b"E", b"b"), (len(expected) + 3, b"T", b"ok")]
            if prefix:
                expected.append((0, b"T", prefix))
            self.assertEqual(self.tree(data), expected)

    def test_void_elements(self):
        tags = b"br hr img col wbr meta link area base input embed track param source".split()
        data = b"".join(b"<" + tag.upper() + b">" for tag in tags) + b"<span>ok</span>"
        self.assertEqual(self.tree(data), [(0, b"E", tag.upper()) for tag in tags] +
                         [(0, b"E", b"span"), (len(tags) + 1, b"T", b"ok")])

    def test_stray_quotes_do_not_hide_following_elements(self):
        data = b"""<svg><path stroke="red"" width="2" /></svg><a href='/docs'>Docs</a>"""
        self.assertEqual(self.tree(data), [
            (0, b"E", b"svg"), (1, b"E", b"path"), (0, b"E", b"a"), (3, b"T", b"Docs")])
        self.assertEqual(run(data, "attr", "2", "width"), b"2\n")
        self.assertEqual(run(data, "text"), b"Docs\n")
        self.assertEqual(run(data, "matches-attr", "a", "href"), b"/docs\n")

    def test_quoted_and_unquoted_value_boundaries(self):
        for space in (b" ", b"\t", b"\r", b"\n", b"\f"):
            data = b"""<p v=x=y" data= """ + space + b"""'x>y'>text</p><hr>"""
            self.assertEqual(run(data, "attr", "1", "data"), b"x>y\n")
            self.assertEqual(run(data, "attr", "1", "v"), b'x=y"\n')
            self.assertEqual(run(data, "text"), b"text\n")
        page = b'<a href=/><span>Home</span></a><a href="/"/><b/>'
        self.assertEqual(run(page, "query-all", "a > span"), b"2\n")
        self.assertEqual(run(page, "query-all", "a > b"), b"")
        self.assertEqual(run(page, "matches-attr", "a", "href"), b"/\n/\n")

    def test_malformed(self):
        self.assertEqual(self.tree(b""), [])
        self.assertEqual(self.tree(b"<div><p>x</div></other>y<!--eof"), [
            (0, b"E", b"div"), (1, b"E", b"p"), (2, b"T", b"x"), (0, b"T", b"y")])
        for data in [b"<", b"<p a='>", b"\xff\x00"]:
            self.assertEqual(self.tree(data), [(0, b"T", data)])

    def test_static_tree_semantics(self):
        # B is anchored to the opening bracket of the first tr.
        self.assertEqual(self.tree(b"<table><tr></tr></table><template><i/></template>"), [
            (0, b"E", b"table"), (1, b"B", b"<"), (2, b"E", b"tr"),
            (0, b"E", b"template")])

    def test_list_items_close_only_in_their_own_list(self):
        page = b"<ul><li><b>1<li>2<ol><li>3<li>4</ol><LI>5</ul>"
        self.assertEqual(run(page, "query-all", "ul > li"), b"2\n5\n12\n")
        self.assertEqual(run(page, "query-all", "ul > li > ol > li"), b"8\n10\n")
        self.assertEqual(run(page, "query-all", "b li"), b"")

    def test_reconstruct_link_across_list_items(self):
        page = b'<ul><li><a href="/one">one</li>\n<li> <a href="/two">two</a></li></ul>'
        self.assertEqual(self.tree(page, ordered_spans=False), [
            (0, b"E", b"ul"), (1, b"E", b"li"), (2, b"E", b"a"), (3, b"T", b"one"),
            (1, b"E", b"a"), (5, b"T", b"\n"), (1, b"E", b"li"), (7, b"E", b"a"),
            (8, b"T", b" "), (7, b"E", b"a"), (10, b"T", b"two")])
        self.assertEqual(run(page, "query-all", "li > a"), b"3\n8\n10\n")
        self.assertEqual(run(page, "matches-attr", "a", "href"), b"/one\n" * 3 + b"/two\n")

    def test_link_reconstruction_boundaries(self):
        start = b"<OL><LI><A href=/x>X"
        end = b"<a href=/y>Y</a></li></ol>"
        for middle, copies in [(b"</LI>\n<li>", 2), (b"</li><li> ", 1),
                               (b"</li><li>", 0), (b"</a></li>\n<li> ", 0),
                               (b"</li></ol> <ul><li> ", 0)]:
            with self.subTest(middle=middle):
                page = start + middle + end
                self.assertEqual(run(page, "matches-attr", "a", "href"),
                                 b"/x\n" * (1 + copies) + b"/y\n")
        page = start + b"</li>\n<li>Next</li></ol>"
        self.assertEqual(run(page, "query-all", "ol > a > li"), b"7\n")

    def test_nested_link_in_block_heading(self):
        page = (b'<main><a href="/outer"><div><img></div><div><h2>'
                b'<a href="/inner">more</a></h2></div></a></main>')
        self.assertEqual(run(page, "query-all", "main > div > a"), b"6\n")
        self.assertEqual(run(page, "query-all", "div > h2 > a"), b"8\n9\n")
        self.assertEqual(run(page, "matches-attr", "a", "href"), b"/outer\n" * 3 + b"/inner\n")
        self.assertEqual(run(page, "query-all", "a a"), b"")
        self.assertEqual(run(page, "query-all", "a > div > img"), b"4\n")
        valid = b'<a href="/one"><div><h2>title</h2></div></a><a href="/two">next</a>'
        self.assertEqual(run(valid, "matches-attr", "a", "href"), b"/one\n/two\n")

    def test_anchors_do_not_nest(self):
        page = b"<main><a href=/a>First<a href=/b>Second</a></a></main>"
        self.assertEqual(run(page, "query-all", "main > a"), b"2\n4\n")
        self.assertEqual(run(page, "text", "a"), b"First\n")
        self.assertEqual(run(page, "matches-attr", "a", "href"), b"/a\n/b\n")
        nested = b"<a><table><tr><td><a>in cell</a></table><a>next"
        self.assertEqual(run(nested, "query-all", "a a"), b"6\n")
        self.assertEqual(run(nested, "query-all", "td > a"), b"6\n")

    def test_cell_boundaries(self):
        page = b"<table><tr><th>1<td><i>2<td><table><tr><td>3</table></table>"
        self.assertEqual(run(page, "query-all", "tr > td"), b"6\n9\n13\n")
        self.assertEqual(run(page, "query-all", "td > table"), b"10\n")
        self.assertEqual(run(page, "query-all", "th td"), b"")

    def test_paragraph_recovery(self):
        data = b"<section><p><p>text</p></p><P><b>bold<h2>Title</h2></section>"
        self.assertEqual(run(data, "query-all", "section > p"), b"2\n3\n5\n6\n")
        self.assertEqual(run(data, "query-all", "section > h2"), b"9\n")
        self.assertEqual(run(data, "text"), b"text\nbold\nTitle\n")
        self.assertEqual(self.tree(b"</p>"), [(0, b"E", b"p")])
        self.assertEqual(run(b"<p><button><div>x</div></button></p>", "query",
                             "p > button > div"), b"3\n")

    def test_form_end_preserves_open_descendants(self):
        page = (b"<main><form><div><div><input></form><a>help</a></div>"
                b"<span>note</span></div><button>next</button></main>")
        self.assertEqual(run(page, "query", "form > div > div > a"), b"6\n")
        self.assertEqual(run(page, "query", "form > div > span"), b"8\n")
        self.assertEqual(run(page, "query", "main > button"), b"10\n")
        self.assertEqual(run(page, "query", "form button"), b"")

    def test_nested_and_sequential_forms(self):
        page = b"<main><form><form><input></form></form><form><input></form><hr>"
        self.assertEqual(run(page, "query-all", "main > form"), b"2\n4\n")
        self.assertEqual(run(page, "query-all", "form > input"), b"3\n5\n")
        self.assertEqual(run(page, "query", "main > hr"), b"6\n")

    def test_duplicate_html_preserves_root_and_insertion_point(self):
        page = b'<html id="root"><!--note--><HTML><head></head><body><html><p>ok'
        self.assertEqual(run(page, "query-all", "html"), b"1\n")
        self.assertEqual(run(b'<html><html class="app"><html class="later">', "query-all", "html.app"),
                         b"1\n")
        self.assertEqual(run(page, "query", "#root > body > p"), b"4\n")

    def test_bare_break_end_tags(self):
        page = b"<p>one</br></BR>two</p><script></br></script>"
        self.assertEqual(run(page, "query-all", "p > br"), b"3\n4\n")
        self.assertEqual(run(page, "text"), b"one\ntwo\n")

    def test_early_metadata_and_late_head(self):
        page = b'<html><meta id="a"><head><title>title</title></head><body>ok'
        self.assertEqual(self.tree(page)[1], (1, b"H", b"<"))
        self.assertEqual(run(page, "query-all", "html > head"), b"2\n")
        self.assertEqual(run(page, "query-all", "head > meta#a"), b"3\n")
        self.assertEqual(run(page, "query-all", "head[id]"), b"")
        self.assertEqual(run(page, "text"), b"ok\n")

    def test_embedded_document_boundaries_keep_open_container(self):
        page = (b'<html><meta/><head></head><body><section><html><head></head>'
                b'<body><span>inside</span></body></html><p>after</p></section>')
        self.assertEqual(run(page, "query-all", "head > meta"), b"3\n")
        self.assertEqual(run(page, "query-all", "body"), b"4\n")
        self.assertEqual(run(page, "query", "section > p"), b"8\n")

    def test_body_start_implicitly_closes_head(self):
        for tag in [b"div", b"svg"]:
            page = b"<html><head><script>init()</script><" + tag + b"></" + tag + b">"
            page += b'</head><body id="main">ok'
            self.assertEqual(run(page, "query-all", "html > body#main"), b"5\n")
            self.assertEqual(run(page, "query-all", "body > " + tag.decode()), b"6\n")
        page = b'<html><head><meta><body>ok'
        self.assertEqual(self.tree(page)[3], (1, b"E", b"body"))
        self.assertEqual(run(page, "text"), b"ok\n")

    def test_head_noscript_moves_content_to_body(self):
        page = (b'<html><head><noscript><!-- note --><img alt="logo"></noscript>'
                b'<script>init()</script></head><body class="late"><p>page</p></body></html>')
        self.assertEqual(self.tree(page, ordered_spans=False)[3], (1, b"E", b"body"))
        self.assertEqual(run(page, "query-all", "html > body.late"), b"4\n")
        self.assertEqual(run(page, "query-all", "body > img"), b"5\n")
        self.assertEqual(run(page, "query-all", "body > script"), b"6\n")
        self.assertEqual(run(page, "query-all", "body > p"), b"8\n")
        self.assertEqual(run(page, "text"), b"logo\npage\n")

    def test_head_noscript_without_explicit_body(self):
        page = b'<html><head><noscript><img alt="icon" id="x"></noscript>'
        self.assertIn(b"1 D ", run(page, "dump"))
        self.assertEqual(run(page, "query-all", "body > img#x"), b"5\n")
        self.assertEqual(run(page, "query-all", "body[id]"), b"")
        for text in (b"body", b"title", b"content"):
            data = b"<html><head><noscript>" + text
            self.assertEqual(self.tree(data)[-1], (4, b"T", text))
        valid = b"<html><head><noscript> <link></noscript></head><body><noscript><img>"
        self.assertEqual(run(valid, "query-all", "head noscript > link"), b"5\n")
        self.assertEqual(run(valid, "query-all", "body noscript > img"), b"8\n")

    def test_deep(self):
        depth = 8192
        nodes = self.tree(b"<div>" * depth + b"x" + b"</div>" * depth + b"<hr>")
        self.assertEqual(len(nodes), depth + 2)
        self.assertEqual(nodes[-2:], [(depth, b"T", b"x"), (0, b"E", b"hr")])

    def test_generated_documents(self):
        for seed in range(32):
            rng = random.Random(seed)
            expected, parts = [], []

            def element(parent, depth):
                # Keep the generated tree explicit. Block children would implicitly
                # close a paragraph and invalidate this generator's parent oracle.
                name = rng.choice([b"section", b"article" if depth else b"p", b"span", b"div", b"my-tag"])
                parts.append(b"<" + name + b" data-a='>'>")
                expected.append((parent, b"E", name))
                node = len(expected)
                if depth:
                    for _ in range(rng.randint(1, 3)):
                        element(node, depth - 1)
                else:
                    parts.append(b"text<!--<ignored>--><img />")
                    expected.extend([(node, b"T", b"text"), (node, b"E", b"img")])
                parts.append(b"</" + name.upper() + b">")

            element(0, 5)
            self.assertEqual(self.tree(b"".join(parts)), expected)

    def test_arbitrary_bytes(self):
        rng = random.Random(91)
        for _ in range(64):
            data = b"".join(rng.choice([b"</", b"<!--", b"-->", b"'", b"<p", b">",
                                       b"</q>", b"<script>", rng.randbytes(8)]) for _ in range(100))
            self.tree(data)

    def test_guard(self):
        page = b"<main><button>Buy</button><button>Next</button></main>"
        for target, changed, expected in [(2, 0, b"allow"), (2, 2, b"deny"), (4, 2, b"allow"),
                                          (3, 0, b"deny"), (0, 0, b"deny"), (6, 0, b"deny")]:
            self.assertEqual(run(page, "guard", str(target), str(changed)).strip(), expected)

    def test_checked_reorder_benchmark(self):
        for size in [2, 32, 33, 34, 64, 128, 256, 512, 1024]:
            self.assertGreater(int(run(b"", "bench-reorder", str(size))), 0)
        for args in [[], ["0"], ["1"], ["1025"], ["2", "extra"]]:
            result = subprocess.run([BINARY, "bench-reorder", *args], timeout=5)
            self.assertEqual(result.returncode, 2)

    def test_checked_append_benchmark(self):
        for size in [1, 64, 128, 256, 512, 1024]:
            self.assertGreater(int(run(b"", "bench-append", str(size))), 0)
        for args in [[], ["0"], ["1025"], ["2", "extra"]]:
            result = subprocess.run([BINARY, "bench-append", *args], timeout=5)
            self.assertEqual(result.returncode, 2)
