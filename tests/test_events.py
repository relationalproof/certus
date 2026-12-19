"""Page isolation, stable element identities, and deterministic QuickJS jobs."""
import json
import subprocess
import unittest
from unittest.mock import patch

from test_javascript import SNAP, RUN, click, evaluate, load, query
from transport import client, javascript, mcp
from transport.session import Session


def tick(ms=0):
    return {"action": "tick", "ms": ms}


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js for QuickJS integration")
class Events(unittest.TestCase):
    def setUp(self):
        self.session = Session(js=True)
        self.addCleanup(self.session.close)
        self.op = self.session.run
        self.op(load())

    def js(self, code):
        return self.op(evaluate(code))["value"]

    def test_globals_are_page_scoped(self):
        self.js("let n=40; const next=()=>++n; setTimeout(next, 20)")
        worker = self.session.runtime.proc
        self.assertEqual(self.js("next()"), 41)
        self.op(SNAP)
        self.assertEqual(self.op(tick(20))["timers"], 1)
        self.assertEqual(self.js("n"), 42)
        self.assertIs(self.session.runtime.proc, worker)
        with Session(js=True) as other:
            other.run(load())
            self.assertEqual(other.run(evaluate("typeof n"))["value"], "undefined")
        self.op(load())
        self.assertIsNotNone(worker.poll())
        self.assertEqual(self.js("typeof next"), "undefined")

    def test_fresh_mode(self):
        with Session(js="fresh") as s:
            s.run(load())
            s.run(evaluate("let n=7; document.querySelector('a').textContent='fresh'"))
            self.assertIsNone(s.runtime.proc)
            self.assertEqual(s.run(evaluate("typeof n"))["value"], "undefined")
            self.assertIn("[fresh]", s.run(SNAP)["markdown"])
            with self.assertRaises(ValueError):
                s.run(tick())
            self.assertNotIn("tick", mcp.Server(s).tools[1]["inputSchema"]["properties"]["action"]["enum"])

    def test_navigation_resets_only_after_success(self):
        self.js("let secret=10")
        with patch.object(client, "download", side_effect=client.CertusError("no network")):
            with self.assertRaisesRegex(client.CertusError, "no network"):
                self.session.navigate("https://example.com/")
        self.assertEqual(self.js("secret"), 10)
        with patch.object(client, "download", return_value=({"url": "https://example.com/", "cookies": []}, b"<p>Next")):
            self.session.navigate("https://example.com/")
        self.assertEqual(self.js("typeof secret"), "undefined")

    def test_await_and_pending_results(self):
        result = self.op(evaluate("let done; const job = new Promise(r => done = r); job"))
        self.assertTrue(result["promisePending"])
        self.assertIsNone(result["value"])
        self.js("setTimeout(()=>done(41), 5)")
        self.op(tick(4))
        self.assertTrue(self.op(evaluate("job"))["promisePending"])
        self.op(tick(1))
        self.assertEqual(self.js("(async () => (await job) + 1)()"), 42)
        self.assertEqual(self.js("Promise.reject(6).catch(x=>x * 7)"), 42)

    def test_inline_job_checkpoint(self):
        self.op(load("""<p>0</p><script>let order = [1];
            Promise.resolve().then(() => order.push(2));</script>
            <script>order.push(3); queueMicrotask(()=>order.push(4))</script>"""))
        self.op(RUN)
        self.assertEqual(self.js("order"), [1, 2, 3, 4])

    def test_timer_order_cancel_and_interval(self):
        self.js("""const order = [];
            setTimeout(()=>{order.push('a'); queueMicrotask(()=>order.push('b'))},5);
            clearTimeout(setTimeout(()=>order.push('no'),4));
            setTimeout(()=>order.push('c'),5);
            const id = setInterval(()=>{order.push(performance.now());
                if (performance.now()===6) clearInterval(id)},3);""")
        self.assertEqual(self.op(tick(2))["timers"], 0)
        self.assertEqual(self.op(tick(8))["timers"], 4)
        self.assertEqual(self.js("order"), [3, "a", "b", "c", 6])
        self.assertEqual(self.js("performance.now()"), 10)
        self.assertEqual(self.op(tick())["timers"], 0)
        for ms in (-1, 1.5, True, "1", 86400001):
            with self.assertRaises(ValueError):
                self.op(tick(ms))

    def test_identity_and_listener_after_remap(self):
        self.js("""const a = document.querySelector('a'), order = [];
            const cancel = e => {order.push(e.target === a);e.preventDefault()};
            a.addEventListener('click', cancel);
            a.addEventListener('click', cancel);
            a.addEventListener('click', () => order.push('once'), {once:true});
            document.querySelector('main').addEventListener('click', e=>order.push(e.currentTarget===a));
            document.addEventListener('click', ()=>order.push('doc'));
            window.addEventListener('click', ()=>order.push('window'));""")
        self.js("document.querySelector('p').textContent='short'")
        self.assertTrue(self.js("a===document.querySelector('a')"))
        self.op(SNAP)
        target = click(self.op(query()))
        with patch.object(client, "download", side_effect=AssertionError("canceled navigation")):
            for left in [31, 30]:
                event = self.op(target)
                self.assertTrue(event["defaultPrevented"])
                self.assertEqual(event["budget"], left)
        self.assertEqual(self.js("order"), [True, "once", False, "doc", "window", True, False, "doc", "window"])
        self.js("a.removeEventListener('click', cancel)")
        self.assertTrue(self.js("a.dispatchEvent(new Event('click',{cancelable:true}))"))

    def test_detached_handle_not_reused(self):
        self.js("let b=document.querySelector('b')")
        self.js("document.querySelector('p').textContent=''")
        with self.assertRaisesRegex(client.CertusError, "detached"):
            self.js("b.textContent='lost'")
        self.assertEqual(self.js("document.querySelector('a').textContent"), "Link")

    def test_capture_target_and_bubble_order(self):
        self.js("""const parent = document.querySelector('p'), child = document.querySelector('b');
            const order = [], log = label => e => order.push(label + e.eventPhase);
            window.addEventListener('check', log('w'), true);
            document.addEventListener('check', log('d'), {capture:true, once:true});
            parent.addEventListener('check', log('p'), true);
            child.addEventListener('check', log('t'));
            child.addEventListener('check', log('c'), true);
            parent.addEventListener('check', log('b'));
            const event = new Event('check', {bubbles:true}); child.dispatchEvent(event)""")
        self.assertEqual(self.js("[order, event.eventPhase, event.currentTarget]"),
                         [["w1", "d1", "p1", "c2", "t2", "b3"], 0, None])
        self.assertEqual(self.js("order.length=0; child.dispatchEvent(new Event('check')); order"),
                         ["w1", "p1", "c2", "t2"])

    def test_remove_capture_only_and_stop_before_target(self):
        self.js("""const parent = document.querySelector('p'), child = document.querySelector('b');
            const seen = [], fn = e => seen.push(e.eventPhase);
            for (const c of [true, true, false]) parent.addEventListener('click', fn, c);
            child.addEventListener('click', fn);
            child.click()""")
        self.assertEqual(self.js("seen"), [1, 2, 3])
        self.assertEqual(self.js("""seen.length=0; parent.removeEventListener('click',fn,{capture:true});
            child.click(); seen"""), [2, 3])
        self.assertEqual(self.js("""seen.length=0;
            parent.addEventListener('click', e=>e.stopPropagation(), true);
            parent.addEventListener('click', fn, true); child.click(); seen"""), [1])

    def test_capture_can_cancel_authorized_navigation(self):
        self.js("document.addEventListener('click', e=>e.preventDefault(), true)")
        self.op(SNAP)
        with patch.object(client, "download", side_effect=AssertionError("canceled navigation")):
            result = self.op(click(self.op(query())))
        self.assertTrue(result["defaultPrevented"])
        self.assertFalse(result["navigated"])
        self.assertEqual(result["budget"], 31)

    def test_custom_event_and_stop(self):
        self.js("""let seen = 0; const el = document.querySelector('p');
            el.addEventListener('hello', e => {seen=e.detail; e.stopImmediatePropagation()});
            el.addEventListener('hello', () => seen=-1);
            document.addEventListener('hello', () => seen=-2)""")
        self.js("el.dispatchEvent(new CustomEvent('hello',{detail:42,bubbles:true}))")
        self.assertEqual(self.js("seen"), 42)

    def test_authorized_button_click_and_stale_result(self):
        self.op(load("<button>Click</button><p></p>"))
        self.js("""let count=0;document.querySelector('button').addEventListener('click',
            () => Promise.resolve().then(()=>document.querySelector('p').textContent=++count))""")
        self.op(SNAP)
        target = click(self.op(query("button")))
        result = self.op(target)
        self.assertEqual((result["writes"], result["budget"], result["navigated"]), (1, 31, False))
        self.assertIn("1", self.op(SNAP)["markdown"])
        with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
            self.op(target)
        self.assertEqual(self.js("count"), 1)
        self.assertEqual(self.op(query())["budget"], 31)

    def test_click_that_retargets_link_stays_on_page(self):
        self.js("""const a=document.querySelector('a');
            a.addEventListener('click', ()=>a.setAttribute('href','https://example.com/'))""")
        self.op(SNAP)
        with patch.object(client, "download", side_effect=AssertionError("unexpected navigation")):
            self.assertFalse(self.op(click(self.op(query())))["navigated"])
        self.assertIn("https://example.com/", self.op(SNAP)["markdown"])

    def test_event_budget_checked_before_listener(self):
        with Session(js=True, budget=1) as ctx:
            ctx.run(load("<button>Go</button>"))
            ctx.run(evaluate("let n=0; document.addEventListener('click',()=>n++)"))
            ctx.run(SNAP)
            action = click(ctx.run(query("button")))
            self.assertEqual(ctx.run(action)["budget"], 0)
            with self.assertRaisesRegex(client.CertusError, "click-denied"):
                ctx.run(action)
            self.assertEqual(ctx.run(evaluate("n"))["value"], 1)

    def test_unmodified_link_navigates_and_releases_worker(self):
        self.op(load('<a href="https://example.com/next">Next</a>'))
        self.js("const pageName='first'; document.addEventListener('click',()=>{})")
        worker = self.session.runtime.proc
        self.op(SNAP)
        meta = {"url": "https://example.com/next", "cookies": []}
        with patch.object(client, "download", return_value=(meta, b"<p>Next")) as download:
            result = self.op(click(self.op(query())))
            self.assertEqual(download.call_args.args[0], result["url"])
        self.assertEqual(result["budget"], 31)
        self.assertIsNotNone(worker.poll())
        self.assertEqual(self.js("typeof pageName"), "undefined")

    def test_failed_click_listener_rolls_back_without_refund(self):
        self.js("""document.addEventListener('click',()=>{
            document.querySelector('a').textContent = 'changed';
            throw Error('failed listener');
        })""")
        snap = self.op(SNAP)
        with self.assertRaisesRegex(client.CertusError, "failed listener.*budget=31"):
            self.op(click(self.op(query())))
        self.assertEqual(self.op(query())["epoch"], snap["epoch"])
        self.assertEqual(self.op(SNAP)["markdown"], snap["markdown"])

    def test_tick_rollback_and_worker_reset(self):
        self.js("""let x=4;setTimeout(()=>document.querySelector('a').textContent='bad',0);
            setTimeout(()=>Promise.reject('error'),1)""")
        snap = self.op(SNAP)
        with self.assertRaisesRegex(client.CertusError, "JS context reset"):
            self.op(tick(1))
        self.assertEqual(self.op(query())["epoch"], snap["epoch"])
        self.assertEqual(self.js("typeof x"), "undefined")
        self.assertEqual(self.op(tick(2))["timers"], 0)
        self.assertEqual(self.op(SNAP)["markdown"], snap["markdown"])

    def test_starvation_limits(self):
        with self.assertRaisesRegex(client.CertusError, "microtask limit"):
            self.js("function again(){queueMicrotask(again)}; again()")
        self.js("setInterval(()=>{},1)")
        with self.assertRaisesRegex(client.CertusError, "timer limit"):
            self.op(tick(200))
        self.assertEqual(self.js("1+1"), 2)

    def test_stdio_events(self):
        output = subprocess.check_output([client.ROOT/"certus", "session", "--js"],
                                         input=(client.ROOT/"demo/events.jsonl").read_bytes(), timeout=8)
        replies = [json.loads(line) for line in output.splitlines()]
        self.assertEqual(replies[5]["value"], [1, "1"])
        self.assertEqual([r["timers"] for r in replies[6:8]], [0, 1])
        self.assertEqual(replies[9]["error"], "stale-snapshot")
        self.assertEqual(replies[10]["value"], "done 1")
