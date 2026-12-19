"""Offline QuickJS integration using the real subprocesses and network gate."""
import io
import json
import subprocess
import unittest
from unittest.mock import patch

from test_mcp import INIT, READY, rpc
from transport import client, javascript, mcp
from transport.session import Session

PAGE = '<main><p id="name">Hi <b>there</b></p><a href="/old">Link</a></main>'
SNAP = {"action": "snapshot"}
RUN = {"action": "runScripts"}


def load(html=PAGE):
    return {"action": "load", "html": html}


def query(css="a"):
    return {"action": "query", "selector": css}


def evaluate(source):
    return {"action": "evaluate", "source": source}


def click(q):
    return {"action": "click", "epoch": q["epoch"], "id": q["ids"][0]}


class Defaults(unittest.TestCase):
    def test_requires_opt_in(self):
        with Session() as ctx:
            for op in [RUN, evaluate("1+1"), load()]:
                with self.assertRaises(ValueError):
                    ctx.run(op)
            self.assertNotIn("evaluate", mcp.Server(ctx).tools[1]["inputSchema"]["properties"]["action"]["enum"])


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js for QuickJS integration")
class JavaScript(unittest.TestCase):
    def setUp(self):
        self.ctx = Session(js=True)
        self.addCleanup(self.ctx.close)
        self.op = self.ctx.run
        self.op(load())
        self.initial = self.op(SNAP)

    def test_live_class_list(self):
        result = self.op(evaluate(r"""const p = document.querySelector('p'), list = p.classList;
            p.className = 'x  x y\tz';
            const before = [list === p.classList, list.length, list.item(5), list[1], [...list]];
            list.add('new', 'new', 'x');
            list.remove('x', 'missing');
            [before, list.toggle('y'), list.toggle('new', true), list.replace('z','a'),
             list.replace('absent', 'b'), list.contains('new'), p.className]"""))
        self.assertEqual(result["value"], [[True, 3, None, 'y', ['x', 'y', 'z']],
                                           False, True, True, False, True, 'a new'])
        self.op(SNAP)
        self.assertEqual(self.op(query('.a.new'))["total"], 1)
        self.assertEqual(self.op(evaluate("list.value='later'; [list[0], String(list)]"))["value"],
                         ["later", "later"])

    def test_invalid_class_tokens_are_atomic(self):
        result = self.op(evaluate("""const list = document.querySelector('a').classList;
            const errors = [];
            for (const value of ['', 'bad token']) {
                try { list.add('good', value) } catch(e) { errors.push(e.name) }
            }
            list.remove('absent');
            [errors, list.toggle('absent', false), list.value]"""))
        self.assertEqual(result["value"], [["SyntaxError", "InvalidCharacterError"], False, ""])
        self.assertEqual(result["writes"], 0)

    def test_read_is_stable(self):
        result = self.op(evaluate("""const p = document.getElementById("name");
            [p.textContent, p.id, p === document.querySelector('#name'),
             document.querySelector('nav'), document.querySelectorAll('main *').length,
             p.getAttribute('class')]"""))
        self.assertEqual(result["value"], ["Hi there", "name", True, None, 3, None])
        self.assertEqual(result["writes"], 0)
        self.assertEqual(self.op(query())["epoch"], self.initial["epoch"])

    def test_mutate_with_earlier_handle_and_reject_stale_click(self):
        old = self.op(query())
        result = self.op(evaluate("""const a = document.querySelector('a');
            document.querySelector('p').textContent = '中文 <a> &amp;';
            a.setAttribute('href', '/new?a=1&b=2');
            a.className = 'done';
            [a === document.querySelector('.done'), a.getAttribute('HREF')]"""))
        self.assertEqual(result["value"], [True, "/new?a=1&b=2"])
        self.assertEqual(result["writes"], 3)
        self.assertEqual(result["epoch"], old["epoch"] + 1)
        with self.assertRaisesRegex(client.CertusError, "snapshot-required"):
            self.op(click(old))
        fresh = self.op(SNAP)
        self.assertIn("[Link](/new?a=1&b=2)", fresh["markdown"])
        self.assertNotEqual(self.op(query())["ids"], old["ids"])
        self.assertEqual(self.op(query("b"))["ids"], [])
        self.assertEqual(self.op(query("a.done"))["total"], 1)
        self.assertEqual(self.op(evaluate("document.querySelector('p').textContent"))["value"],
                         "中文 <a> &amp;")
        with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
            self.op(click(old))
        self.assertEqual(self.op(query())["budget"], 32)

    def test_reconstructed_links_have_independent_attributes(self):
        self.op(load('<ul><li><a href="/one">one</li>\n<li> <a href="/two">two</a></li></ul>'))
        result = self.op(evaluate("""const links = document.querySelectorAll('a');
            links[1].setAttribute('href', '/changed');
            Array.from(links, link => link.getAttribute('href'))"""))
        self.assertEqual(result["value"], ["/one", "/changed", "/one", "/two"])
        self.op(SNAP)
        self.assertEqual(self.op(query('a[href="/one"]'))["total"], 2)

    def test_same_slot_retarget_and_click_policy(self):
        old = self.op(query())
        self.op(evaluate("document.querySelector('a').setAttribute('href', 'https://127.0.0.1/')"))
        self.op(SNAP)
        current = self.op(query())
        self.assertEqual(current["ids"], old["ids"])
        with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
            self.op(click(old))
        with self.assertRaisesRegex(client.CertusError, "network policy denied"):
            self.op(click(current))
        self.assertEqual(self.op(query())["budget"], 31)

    def test_empty_subtrees_and_parent_remapping(self):
        self.op(load('<section><div></div><ul><li><a href="/x">next</a></li></ul></section>'))
        result = self.op(evaluate("""const a = document.querySelector('a');
            const d = document.querySelector('div');
            d.textContent = 'one'; d.textContent = ''; d.textContent = 'two';
            a.textContent = 'next page';
            document.querySelector('section > ul > li > a').textContent"""))
        self.assertEqual(result["value"], "next page")
        self.assertIn("[next page](/x)", self.op(SNAP)["markdown"])

    def test_inline_classic_only(self):
        self.op(load("""<p>original</p><script>let word = '✓';</script>
            <script src="/other.js">throw 1;</script><script type="module">throw 2;</script>
            <script type="application/json">{"test": true}</script>
            <script>document.querySelector("p").textContent = 1 < 2 ? word : 'no'</script>"""))
        self.assertEqual(self.op(SNAP)["markdown"], "original\n")
        with patch.object(client, "download", side_effect=AssertionError("unexpected network access")):
            self.assertEqual(self.op(RUN)["scripts"], 2)
        self.assertEqual(self.op(SNAP)["markdown"], "✓\n")
        self.assertEqual(self.op(evaluate("word"))["value"], "✓")

    def test_rollback(self):
        for source, err in [
            ("throw new Error('no')", "Error: no"),
            ("document.querySelector('a').setAttribute('onclick','bad')", "unsupported"),
            ("while (true) {}", "CPU limit|timed out"),
            ("new ArrayBuffer(33554432)", "out of memory"),
            ("function f(){return f()} f()", "stack overflow"),
            ("Promise.resolve().then(() => { throw Error() })", "unhandled Promise rejection"),
            ("'X'.repeat(65537)", "64 KiB"),
            ("for(let i=0; i<129; i++) document.querySelector('#missing'+i)", "call limit"),
            ("const a = {}; a.self=a; a", "circular|cycle"),
        ]:
            code = "document.querySelector('a').textContent='lost'; " + source
            with self.subTest(source=source), self.assertRaisesRegex(client.CertusError, err):
                self.op(evaluate(code))
            self.assertEqual(self.op(query())["epoch"], self.initial["epoch"])
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])

    def test_batch_rollback(self):
        self.op(load("""<p>before</p>
            <script>document.querySelector('p').textContent = 'after'</script>
            <script>throw Error('second script')</script>"""))
        snap = self.op(SNAP)
        with self.assertRaisesRegex(client.CertusError, "second script"):
            self.op(RUN)
        self.assertEqual(self.op(query("p"))["epoch"], snap["epoch"])
        self.assertEqual(self.op(SNAP)["markdown"], "before\n")

    def test_attribute_escaping_and_framing(self):
        text = 'a" onclick="x\nquery 1\n<&amp;>'
        self.op(evaluate("document.querySelector('a').setAttribute('title'," + json.dumps(text) + ")"))
        values = self.op(evaluate("""const a = document.querySelector('a');
            [a.getAttribute('title'), a.getAttribute('onclick'), a.getAttribute('href')]"""))
        self.assertEqual(values["value"], [text, None, "/old"])
        with self.assertRaisesRegex(client.CertusError, "attribute name"):
            self.op(evaluate(r"document.querySelector('a').getAttribute('id\ncommit')"))

    def test_detached_and_inert_text(self):
        with self.assertRaisesRegex(client.CertusError, "detached"):
            self.op(evaluate("""let b = document.querySelector('b');
                document.querySelector('p').textContent = 'new';
                b.textContent = 'lost'"""))
        self.op(evaluate("""document.querySelector('p').textContent='<script>bad()</script>'"""))
        self.assertEqual(self.op(RUN)["scripts"], 0)
        self.op(SNAP)
        self.assertEqual(self.op(query("script"))["total"], 0)

    def test_no_host_capabilities(self):
        result = self.op(evaluate("""[typeof fetch, typeof XMLHttpRequest, typeof process,
            typeof require, typeof std, typeof os, typeof __certus, typeof document.cookie]"""))
        self.assertEqual(result["value"], ["undefined"] * 8)
        for args in [RUN | {"source": "1"}, evaluate(None), load(4)]:
            with self.assertRaises(ValueError):
                self.op(args)

    def test_mcp(self):
        data = INIT + READY + rpc("tools/list", 2)
        for i, args in enumerate([evaluate("1+2"), evaluate("throw Error('fail')"), query()]):
            data += rpc("tools/call", 3+i, name="certus_session", arguments=args)
        out = io.BytesIO()
        mcp.serve(io.BytesIO(data), out, self.ctx)
        results = [json.loads(line)["result"] for line in out.getvalue().splitlines()]
        self.assertIn("runScripts", results[1]["tools"][1]["inputSchema"]["properties"]["action"]["enum"])
        self.assertEqual(results[2]["structuredContent"]["value"], 3)
        self.assertTrue(results[3]["isError"])
        self.assertEqual(results[4]["structuredContent"]["total"], 1)

    def test_cli(self):
        lines = [load(), evaluate("document.querySelector('a').textContent='new'"), SNAP]
        data = b"".join(json.dumps(x).encode() + b"\n" for x in lines)
        result = subprocess.check_output([client.ROOT / "certus", "session", "--js"], input=data, timeout=6)
        self.assertIn("[new](/old)", json.loads(result.splitlines()[-1])["markdown"])
