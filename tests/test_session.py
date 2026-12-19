"""Session integration using real Rattle processes and deterministic HTTP responses."""
import io
import json
import subprocess
import unittest
from unittest.mock import patch

from test_mcp import INIT, READY, rpc
from test_transport import peer, PUBLIC, ROOT
from transport import client, mcp, session, worker

SITE = "https://site.example/"
PAGE = b'<base href="/docs/"><main><a href="next?a=1&amp;b=2">Go</a><p>Page</p></main>'


def html(body=PAGE, headers=b""):
    return peer(body, headers=b"Content-Type: text/html\r\n" + headers)


def download(url, cookies, previous, secure):
    ctx = worker.Cookies(json.loads(json.dumps(cookies)), previous)
    try:
        meta, data = worker.fetch(url, ctx, secure)
    except worker.FetchError as exc:
        raise client.CertusError(str(exc)) from exc
    return {**meta, "cookies": ctx.export()}, data


def navigate(url=SITE):
    return dict(action="navigate", url=url)


SNAP = dict(action="snapshot")
QUERY = dict(action="query", selector="main a[href]")


def click(epoch=2, node=3):
    return dict(action="click", epoch=epoch, id=node)


class Session(unittest.TestCase):
    def setUp(self):
        self.ctx = session.Session(2)
        self.addCleanup(self.ctx.close)
        self.run_op = self.ctx.run
        for p in (patch.object(client, "download", side_effect=download),
                  patch.object(worker, "resolve", return_value=[PUBLIC])):
            p.start()
            self.addCleanup(p.stop)

    def test_browse_and_replace(self):
        target = html()
        with patch.object(worker, "connect", side_effect=[html(), target]) as connect:
            self.assertEqual(self.run_op(navigate())["epoch"], 1)
            with self.assertRaisesRegex(client.CertusError, "snapshot-required"):
                self.run_op(QUERY)
            snap = self.run_op(SNAP)
            self.assertIn("[Go](next?a=1&b=2)", snap["markdown"])
            self.assertEqual(self.run_op(QUERY)["ids"], [3])
            self.assertEqual(self.run_op(QUERY)["epoch"], snap["epoch"])
            for bad in [1, 2, 4, 5, 999]:
                with self.assertRaisesRegex(client.CertusError, "not-a-link"):
                    self.run_op(click(node=bad))
            self.assertEqual(self.run_op(QUERY)["budget"], 2)
            page = self.run_op(click())
            self.assertEqual(page["url"], SITE + "docs/next?a=1&b=2")
            self.assertEqual(page["budget"], 1)
            self.assertIn(b"GET /docs/next?a=1&b=2 HTTP", target.sendall.call_args.args[0])
            with self.assertRaisesRegex(client.CertusError, "snapshot-required"):
                self.run_op(click())
            self.assertEqual(self.run_op(SNAP)["epoch"], 4)
            with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
                self.run_op(click())
            self.assertEqual(connect.call_count, 2)

    def test_refresh_and_failed_navigation(self):
        with patch.object(worker, "connect", side_effect=[html(), peer(status=404)]):
            self.run_op(navigate())
            self.run_op(SNAP)
            self.run_op(SNAP)
            with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
                self.run_op(click())
            with self.assertRaisesRegex(client.CertusError, "404"):
                self.run_op(navigate(SITE + "missing"))
            self.assertEqual(self.run_op(QUERY)["epoch"], 3)
            self.assertEqual(self.run_op(QUERY)["budget"], 2)

    def test_denied_click_consumes_authorized_attempt(self):
        body = b'<a href="http://site.example/">Down</a><a href="javascript:void(0)">JS</a>'
        with patch.object(worker, "connect", return_value=html(body)) as connect:
            self.run_op(navigate())
            self.run_op(SNAP)
            for node, left in [(1, 1), (3, 0)]:
                with self.assertRaisesRegex(client.CertusError, f"budget={left}"):
                    self.run_op(click(node=node))
            with self.assertRaisesRegex(client.CertusError, "click-denied"):
                self.run_op(click(node=1))
            self.assertEqual(connect.call_count, 1)

    def test_large_frames_and_errors(self):
        body = b"<a href='/'>first</a>" * 10000
        with patch.object(worker, "connect", return_value=html(body)):
            self.run_op(navigate())
        self.assertTrue(self.run_op(SNAP)["truncated"])
        with self.assertRaisesRegex(client.CertusError, "invalid-selector"):
            self.run_op(dict(action="query", selector="a::before"))
        q = self.run_op(dict(action="query", selector="a\n"))
        self.assertEqual((len(q["ids"]), q["total"], q["truncated"]), (100, 10000, True))
        self.assertEqual(self.run_op(QUERY)["ids"], [])

    def test_cookie_lifetime_and_isolation(self):
        landing = peer(status=302, headers=b"Location: /docs/\r\nSet-Cookie: visit=first; Secure; Path=/docs\r\n")
        result = html(headers=b"Set-Cookie: token=abc; HttpOnly; Path=/\r\n"
                             b"Set-Cookie: skip=1; Domain=site.example\r\n")
        next_page = html(headers=b"Set-Cookie: token=; Path=/; Max-Age=0\r\n")
        outside, sibling, clear, http = html(), html(), html(), html()
        chain = [landing, result, next_page, outside, sibling, clear, http]
        with patch.object(worker, "connect", side_effect=chain):
            nav = self.run_op(navigate())
            self.assertNotIn("cookies", nav)
            self.run_op(SNAP)
            self.run_op(click())
            self.run_op(navigate(SITE + "docs2"))
            self.run_op(navigate("https://sub.site.example/docs/"))
            self.run_op(navigate(SITE + "docs/"))
            self.run_op(navigate("http://site.example/docs/"))
        self.assertIn(b"Cookie: visit=first\r\n", result.sendall.call_args.args[0])
        self.assertIn(b"Cookie: visit=first; token=abc\r\n", next_page.sendall.call_args.args[0])
        for target in [outside, sibling, clear, http]:
            self.assertNotIn(b"Cookie:", target.sendall.call_args.args[0])

    def test_cookies_not_shared_across_sessions_or_stateless_fetch(self):
        first = html(headers=b"Set-Cookie: id=private; Path=/\r\n")
        second, bare = html(), html()
        with patch.object(worker, "connect", side_effect=[first, second, bare]):
            self.run_op(navigate())
            with session.Session() as other:
                other.run(navigate())
            worker.fetch(SITE)
        self.assertTrue(self.ctx.cookies)
        for target in [second, bare]:
            self.assertNotIn(b"Cookie:", target.sendall.call_args.args[0])

    def test_failed_chain_does_not_commit_cookies(self):
        first = html(headers=b"Set-Cookie: v=original; Path=/\r\n")
        hop = peer(status=302, headers=b"Location: /missing\r\nSet-Cookie: v=changed; Path=/\r\n")
        last = html()
        with patch.object(worker, "connect", side_effect=[first, hop, peer(status=404), last]):
            self.run_op(navigate())
            with self.assertRaisesRegex(client.CertusError, "404"):
                self.run_op(navigate(SITE + "bad"))
            self.run_op(navigate())
        self.assertIn(b"Cookie: v=original\r\n", last.sendall.call_args.args[0])

    def test_cookie_caps(self):
        many = b"".join(f"Set-Cookie: c{i}=1\r\n".encode() for i in range(65))
        big = b"".join(f"Set-Cookie: b{i}=".encode() + b"a" * 3000 + b"\r\n" for i in range(3))
        with patch.object(worker, "connect", side_effect=[html(headers=many), html(headers=big), html()]):
            with self.assertRaisesRegex(client.CertusError, "cookie limit"):
                self.run_op(navigate())
            self.assertFalse(self.ctx.cookies)
            self.run_op(navigate())
            with self.assertRaisesRegex(client.CertusError, "8 KiB"):
                self.run_op(navigate())

    def test_click_private_target_is_rechecked(self):
        with patch.object(worker, "connect", return_value=html(b'<a href="https://127.0.0.1/">Local</a>')) as connect:
            self.run_op(navigate())
            self.run_op(SNAP)
            with patch.object(worker, "resolve", return_value=[worker.ipaddress.ip_address("127.0.0.1")]):
                with self.assertRaisesRegex(client.CertusError, "network policy denied"):
                    self.run_op(click(node=1))
            self.assertEqual(connect.call_count, 1)

    def test_mcp_session(self):
        ops = [navigate(), SNAP, QUERY, click(), click()]
        data = INIT + READY + rpc("tools/list", 2)
        for i, args in enumerate(ops):
            data += rpc("tools/call", i+3, name="certus_session", arguments=args)
        out = io.BytesIO()
        with patch.object(worker, "connect", side_effect=[html(), html()]):
            mcp.serve(io.BytesIO(data), out, self.ctx)
        replies = [json.loads(x)["result"] for x in out.getvalue().splitlines()]
        self.assertEqual([t["name"] for t in replies[1]["tools"]], ["certus_fetch", "certus_session"])
        self.assertEqual(replies[4]["structuredContent"]["ids"], [3])
        self.assertEqual(replies[5]["structuredContent"]["budget"], 1)
        self.assertTrue(replies[6]["isError"])

    def test_invalid_arguments(self):
        for obj in [None, [], {}, dict(action=[]), click(True), click(2, -1),
                    dict(action="snapshot", cookies=[]), dict(action="query", selector=None)]:
            with self.assertRaises(ValueError):
                self.run_op(obj)

    def test_worker_failure(self):
        self.ctx.page.proc.kill()
        self.ctx.page.proc.wait()
        with self.assertRaisesRegex(client.CertusError, "unavailable"):
            self.run_op(SNAP)

    def test_stdio_error_recovery(self):
        data = b"!" * 70000 + b"\n{\n" + b'{"action":"navigate","url":"http://127.0.0.1/"}\n{"action":"snapshot"}\n'
        output = subprocess.check_output([ROOT/"certus", "session", "--budget", "0"], input=data, timeout=8)
        errors = [json.loads(x)["error"] for x in output.splitlines()]
        self.assertEqual(len(errors), 4)
        self.assertIn("denied", errors[2])
        self.assertEqual(errors[3], "no-page")
