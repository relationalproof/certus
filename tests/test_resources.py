"""Offline JS network tests. Only DNS and sockets are replaced below the gate."""
import gzip
import subprocess
import unittest
from unittest.mock import patch

from test_javascript import RUN, SNAP, evaluate, load, query
from test_session import SITE, html
from test_transport import peer, redirect, PUBLIC, PRIVATE
from transport import client, javascript, worker
from transport.session import Session


def resource(document, url, kind, timeout):
    try:
        return worker.fetch(url, kind=kind, document=document)
    except worker.FetchError as exc:
        raise client.CertusError(str(exc)) from exc


def data(body=b'{"n":42}', status=200, mime=b"application/json", headers=b""):
    return peer(body, status, headers=b"Content-Type: " + mime + b"\r\n" + headers)


def script(code):
    return data(code.encode(), mime=b"text/javascript; charset=utf-8")


class Policy(unittest.TestCase):
    def test_origins_before_dns(self):
        with patch.object(worker, "resolve", side_effect=AssertionError("unexpected DNS")):
            for url in ["https://sub.site.example/a", "http://site.example/", "https://127.0.0.1/",
                        "https://site.example:123", "https://a@site.example/", "file:///tmp/file"]:
                for kind in ["script", "fetch"]:
                    with self.subTest(url=url), self.assertRaises(worker.FetchError):
                        worker.fetch(url, document=SITE, kind=kind)
            with self.assertRaises(worker.FetchError):
                worker.fetch(SITE, cookies=worker.Cookies([], SITE), document=SITE, kind="fetch")

    def test_recheck_every_hop(self):
        for location, ips, error, count in [
            (b"//other.example/data", [PUBLIC], "cross-origin", 1),
            (b"/next", [PUBLIC, PRIVATE], "network policy", 2),
            (b"/next", [PRIVATE], "network policy", 2),
        ]:
            for kind in ["script", "fetch"]:
                with patch.object(worker, "resolve", side_effect=[[PUBLIC], ips]) as dns, \
                     patch.object(worker, "connect", return_value=redirect(location)) as connect:
                    with self.assertRaisesRegex(worker.FetchError, error):
                        worker.fetch(SITE, document=SITE, kind=kind)
                    self.assertEqual(dns.call_count, count)
                    self.assertEqual(connect.call_count, 1)

    def test_mime_status_and_limits(self):
        for kind, response in [
            ("fetch", data(mime=b"application/octet-stream")),
            ("script", data(mime=b"text/html")), ("script", data(mime=b"text/plain")),
            ("script", data(status=404, mime=b"text/javascript")),
            ("script", data(mime=b"text/javascript", headers=b"Content-Type: application/json\r\n")),
            ("script", data(b"x"*(worker.SCRIPT_LIMIT+1), mime=b"text/javascript")),
            ("fetch", data(b"x"*(worker.FETCH_LIMIT+1))),
            ("fetch", data(gzip.compress(b"x"*(worker.FETCH_LIMIT+1)), headers=b"Content-Encoding: gzip\r\n")),
        ]:
            with patch.object(worker, "resolve", return_value=[PUBLIC]), \
                 patch.object(worker, "connect", return_value=response), self.assertRaises(worker.FetchError):
                worker.fetch(SITE, document=SITE, kind=kind)

    def test_gate_and_real_worker_boundary(self):
        transport = client.ResourceWorker()
        self.addCleanup(transport.close)
        with self.assertRaisesRegex(client.CertusError, "cross-origin"):
            transport.get(SITE, "https://127.0.0.1/", "fetch", 3)
        transport.close()
        with self.assertRaisesRegex(client.CertusError, "network policy denied"):
            transport.get("https://127.0.0.1/", "https://127.0.0.1/x", "script", 3)

    def test_worker_survives_denial_but_cannot_change_document(self):
        transport = client.ResourceWorker()
        self.addCleanup(transport.close)
        for _ in range(2):
            with self.assertRaisesRegex(client.CertusError, "cross-origin"):
                transport.get(SITE, "https://other.example/", "fetch", 3)
        proc = transport.proc
        with self.assertRaisesRegex(client.CertusError, "unavailable"):
            transport.get("https://other.example/", "https://other.example/", "script", 3)
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(transport.proc)

    def test_explicit_opt_in(self):
        with self.assertRaises(ValueError):
            Session(network=True)
        run = subprocess.run([client.ROOT/"certus", "session", "--js-network"], capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn(b"requires --js", run.stderr)


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class Resources(unittest.TestCase):
    def setUp(self):
        self.ctx = Session(js=True, network=True)
        self.addCleanup(self.ctx.close)
        self.op = self.ctx.run
        for p in [patch.object(worker, "resolve", return_value=[PUBLIC]),
                  patch.object(client.ResourceWorker, "get", side_effect=resource)]:
            p.start()
            self.addCleanup(p.stop)
        self.ctx.load(SITE, b"<p>before</p>")

    def js(self, source):
        return self.op(evaluate(source))["value"]

    def test_document_origin_required(self):
        self.op(load("<base href='https://site.example/'>"))
        with patch.object(client.ResourceWorker, "get", side_effect=AssertionError("no network")):
            self.assertIn("navigated", self.js("fetch('/data').catch(e=>e.message)"))
            for options in ["{method:'POST'}", "{headers:{x:1}}", "{credentials:'include'}", "{mode:'cors'}"]:
                self.assertTrue(self.js("fetch('/x',"+options+").catch(e=>e instanceof TypeError)"))

    def test_async_fetch_and_dom(self):
        self.ctx.cookies = [["site.example", "session", "secret", "/", None]]
        self.ctx.load(SITE + "path/page", b'<base href="../assets/"><p>before</p>')
        landing = redirect(b"result.json")
        response = data(gzip.compress(b'{"n":42}'), headers=b"Content-Encoding: gzip\r\nSet-Cookie: session=other\r\n")
        self.op(SNAP)
        with patch.object(worker, "connect", side_effect=[landing, response]):
            r = self.op(evaluate("""(async () => {
                const r=await fetch('start'); const obj=await r.json();
                document.querySelector('p').textContent=obj.n;
                return [r.status,r.ok,r.redirected,r.url,r.headers.get('Content-Type'),
                    r.headers.get('Set-Cookie'),r.bodyUsed,await r.text().catch(e=>e.name)];
            })()"""))
        self.assertEqual(r["value"], [200, True, True, SITE+"assets/result.json", "application/json", None, True, "TypeError"])
        self.assertEqual((r["resources"], r["writes"]), (1, 1))
        self.assertIn(b"GET /assets/start ", landing.sendall.call_args.args[0])
        self.assertNotIn(b"Cookie:", response.sendall.call_args.args[0])
        self.assertEqual(self.ctx.cookies[0][2], "secret")
        with self.assertRaisesRegex(client.CertusError, "snapshot-required"):
            self.op(query("p"))
        self.assertEqual(self.op(SNAP)["markdown"], "42\n")

    def test_request_objects_resolve_without_fetching(self):
        self.ctx.load(SITE + "path/page", b'<base href="../assets/">')
        with patch.object(worker, "connect", side_effect=AssertionError("premature request")):
            result = self.op(evaluate("""const request = new Request('data', {method: 'get'});
                const copy = request.clone();
                [request.url, copy.url, request !== copy, copy.method, copy.mode, copy.credentials]"""))
        self.assertEqual(result["resources"], 0)
        self.assertEqual(result["value"], [SITE+"assets/data"] * 2 + [True, "GET", "same-origin", "omit"])
        with patch.object(worker, "connect", return_value=data()) as connect:
            result = self.op(evaluate("fetch(copy).then(r=>r.json()).then(obj=>obj.n)"))
        self.assertEqual((result["value"], result["resources"], connect.call_count), (42, 1, 1))

    def test_request_objects_obey_fetch_policy(self):
        with patch.object(worker, "connect", side_effect=AssertionError("unexpected network access")):
            self.assertEqual(self.js("""try {new Request('/x',{credentials:'include'})}
                                       catch(e){e.name}"""), "TypeError")
            self.assertEqual(self.js("fetch(new Request('/x'),{method:'POST'}).catch(e=>e.name)"), "TypeError")
            self.assertIn("cross-origin", self.js("fetch(new Request('https://other.example/')).catch(e=>e.message)"))
        with Session(js=True) as session:
            session.run(load())
            self.assertEqual(session.run(evaluate("typeof Request"))["value"], "undefined")

    def test_task_order_and_multiple_requests(self):
        with patch.object(worker, "connect", side_effect=[data(), data(b"missing",404,b"text/plain")]):
            result = self.js("""const order = [];
                const a = fetch('/one').then(r=>r.json()).then(o=>order.push(o.n));
                const b = fetch('/two').then(async r=>order.push(r.ok,r.status,await r.text()));
                queueMicrotask(()=>order.push("microtask"));
                order.push("sync"); Promise.all([a,b]).then(()=>order)""")
        self.assertEqual(result, ["sync", "microtask", 42, False, 404, "missing"])

    def test_external_script_order_and_defer(self):
        self.ctx.load(SITE, b"""<p>before</p><script>let order=[1];</script>
            <script src="/last.js" defer></script><script src="/second.js"></script>
            <script type="module" src="/ignored.js"></script>
            <script>order.push(3)</script>""")
        second = script("order.push(2)")
        last = script("order.push(4);fetch('/x').then(r=>r.json()).then(x=>document.querySelector('p').textContent=x.n)")
        with patch.object(worker, "connect", side_effect=[second, last, data()]):
            result = self.op(RUN)
        self.assertEqual((result["scripts"], result["writes"], result["resources"]), (4, 1, 3))
        self.assertIn(b"GET /second.js ", second.sendall.call_args.args[0])
        self.assertIn(b"GET /last.js ", last.sendall.call_args.args[0])
        self.assertEqual(self.js("order"), [1,2,3,4])
        self.assertEqual(self.op(SNAP)["markdown"], "42\n")

    def test_no_prefetch_past_script_error(self):
        self.ctx.load(SITE, b'<script>throw Error("stop")</script><script src="skip.js"></script>')
        with patch.object(worker, "connect", side_effect=AssertionError("unexpected prefetch")):
            with self.assertRaisesRegex(client.CertusError, "stop"):
                self.op(RUN)

    def test_script_batch_rollback(self):
        for src in ['src="/no.js"', 'src="https://other.example/"', 'src="/x" integrity="test"']:
            self.ctx.load(SITE, ('<p>before</p><script>document.querySelector("p").textContent="lost"</script>'
                                 '<script '+src+'></script>').encode())
            snap = self.op(SNAP)
            with patch.object(worker, "connect", return_value=html()), self.assertRaises(client.CertusError):
                self.op(RUN)
            self.assertEqual(self.op(query("p"))["epoch"], snap["epoch"])
            self.assertEqual(self.op(SNAP)["markdown"], snap["markdown"])

    def test_rejections_and_rollback(self):
        with patch.object(worker, "connect", side_effect=[data(b"not JSON"), data(b"{}")]):
            self.assertEqual(self.js("fetch('/x').then(r=>r.json()).catch(e=>e.name)"), "SyntaxError")
            self.assertIn("cross-origin", self.js("fetch('https://other.example/').catch(e=>e.message)"))
            self.assertTrue(self.js("fetch('/x').then(r=>r.ok)"))
        with self.assertRaisesRegex(client.CertusError, "JS context reset"):
            self.js("document.querySelector('p').textContent='lost';fetch('http://site.example/')")
        self.assertEqual(self.op(SNAP)["markdown"], "before\n")

    def test_fetch_from_timer(self):
        self.js("setTimeout(async()=>document.querySelector('p').textContent=await (await fetch('/late')).text(),5)")
        with patch.object(worker, "connect", return_value=data(b"done", mime=b"text/plain")):
            self.assertEqual(self.op({"action":"tick","ms":5})["resources"], 1)
        self.assertEqual(self.op(SNAP)["markdown"], "done\n")

    def test_request_cap(self):
        with patch.object(worker, "connect", side_effect=[data() for _ in range(8)]) as connect:
            reply = self.op(evaluate("""(async()=>{
                for (let i=0;i<8;i++) await fetch('/item');
                return fetch('/ninth').catch(e=>e.message);
            })()"""))
        self.assertIn("budget exceeded", reply["value"])
        self.assertEqual((reply["resources"], connect.call_count), (8,8))


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class PersistentResources(unittest.TestCase):
    def test_real_ipc_reuse_and_reset(self):
        from demo.resources import SITE as fixture_site, offline
        with offline(), Session(js=True, network=True) as session:
            session.navigate(fixture_site)
            self.assertEqual(session.run(RUN)["resources"], 2)
            self.assertEqual(session.run(SNAP)["markdown"], "Certus 42\n")
            proc = session.runtime.network.proc
            session.run(evaluate("fetch('/api/item').then(r=>r.json())"))
            self.assertIs(session.runtime.network.proc, proc)
            session.run(load())
            self.assertIsNotNone(proc.poll())
            self.assertIsNone(session.runtime.network.proc)
