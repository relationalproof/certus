"""Exercise the offline batch protocol against real Certus processes."""
import io
import os
import json
import select
import subprocess
import unittest

from test_transport import ROOT
from transport import batch, javascript

SNAP = {"action": "snapshot"}


def job(html, *steps):
    return json.dumps({"html": html, "steps": steps or [SNAP]}).encode() + b"\n"


def evaluate(source):
    return {"action": "evaluate", "source": source}


def cli(data, *args, status=0):
    proc = subprocess.run([ROOT / "certus", "batch", *args], input=data, capture_output=True, timeout=30)
    if proc.returncode != status or proc.stderr:
        raise AssertionError((proc.returncode, proc.stderr))
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert sorted(r["line"] for r in replies) == list(range(1, len(data.splitlines()) + 1))
    return sorted(replies, key=lambda r: r["line"])


class Batch(unittest.TestCase):
    def test_parallel_jobs_have_distinct_state_and_line_numbers(self):
        data = b"".join(job(f"<p>item {i}</p>", SNAP, {"action": "query", "selector": "p"})
                        for i in range(25))
        for i, reply in enumerate(cli(data.rstrip(b"\n"))):
            snap, match = reply["results"]
            self.assertEqual(snap["markdown"].strip(), f"item {i}")
            self.assertEqual((snap["epoch"], snap["budget"], match["total"]), (2, 0, 1))

    def test_no_navigation_click_or_implicit_scripts(self):
        page = "<script>throw Error('unrequested')</script><p>ok</p>"
        blocked = [evaluate("1"), {"action": "navigate", "url": "https://example.com/"},
                   {"action": "click", "id": 1, "epoch": 2}, {"action": "tick", "ms": 0},
                   {"action": "runScripts"}, {"action": "load", "html": ""}]
        rows = cli(b"".join(job(page, step) for step in blocked) + job(page), "--workers", "1", status=1)
        self.assertTrue(all("allowed batch actions" in r["error"] for r in rows[:-1]))
        self.assertIn("ok", rows[-1]["results"][0]["markdown"])

    def test_invalid_and_oversized_lines_drain_without_losing_the_next_job(self):
        data = b'\xff\n[]\n{\n\n' + job("", *([SNAP] * 65)) + b"x" * (batch.LIMIT * 2) + b"\n" + job("ok")
        rows = cli(data, "--workers", "2", status=1)
        self.assertTrue(all("error" in r for r in rows[:-1]))
        self.assertIn("1 MiB", rows[-2]["error"])
        self.assertIn("ok", rows[-1]["results"][0]["markdown"])
        line = job("boundary")
        padded = line[:-1].ljust(batch.LIMIT - 1) + b"\n"
        self.assertEqual(list(batch.jobs(io.BytesIO(padded))), [(1, padded)])

    def test_results_are_bounded_and_following_job_survives(self):
        rows = cli(job("<p>" + "x" * 31000 + "</p>", *([SNAP] * 40)) + job("ok"),
                   "--workers", "1", status=1)
        self.assertIn("results exceed", rows[0]["error"])
        self.assertIn("ok", rows[1]["results"][0]["markdown"])

    def test_a_reply_does_not_wait_for_more_input_or_eof(self):
        with subprocess.Popen([ROOT / "certus", "batch", "--workers", "2"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                for number in (1, 2, 3):
                    proc.stdin.write(job("ok"))
                    proc.stdin.flush()
                    self.assertTrue(select.select([proc.stdout], [], [], 10)[0])
                    self.assertEqual(json.loads(proc.stdout.readline())["line"], number)
            finally:
                proc.stdin.close()
            self.assertEqual(proc.wait(timeout=10), 0)

    def test_empty_input_and_worker_limits(self):
        self.assertEqual(cli(b"", "--workers", "1"), [])
        for count in [0, 33]:
            with self.assertRaises(ValueError):
                batch.serve(io.BytesIO(), io.BytesIO(), count, False)

    def test_dead_worker_fails_once_and_is_replaced(self):
        worker = batch.Worker(False)
        self.addCleanup(worker.close)
        worker.child.kill()
        worker.child.wait()
        self.assertIn("error", worker.request(job("lost")))
        self.assertIsNone(worker.child)
        self.assertIn("ok", worker.request(job("ok"))["results"][0]["markdown"])

    @unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js for QuickJS integration")
    def test_js_state_is_local_and_errors_discard_partial_results(self):
        data = (job("<p>A</p>", evaluate("globalThis.secret=42"), evaluate("secret"))
                + job("<p>B</p>", evaluate("[typeof secret, typeof fetch, document.querySelector('p').textContent]"))
                + job("C", SNAP, evaluate("throw Error('stop')"))
                + job("D", {"action": "navigate", "url": "https://example.com/"})
                + job("E", evaluate("typeof secret")))
        a, b, c, d, e = cli(data, "--js", "--workers", "1", status=1)
        self.assertEqual(a["results"][-1]["value"], 42)
        self.assertEqual(b["results"][0]["value"], ["undefined", "undefined", "B"])
        self.assertEqual(set(c), {"line", "error"})
        self.assertIn("allowed batch actions", d["error"])
        self.assertEqual(e["results"][0]["value"], "undefined")


@unittest.skipUnless(javascript.ENGINE.with_name("certus_batch").is_file(), "run ./build.sh --js")
class CachedBatch(unittest.TestCase):
    def tagged(self, source, origin="https://example.test"):
        return json.dumps({"html": "<main>ok</main>", "origin": origin,
                           "steps": [evaluate(source)]}).encode() + b"\n"

    def test_explicit_opt_in_and_opaque_jobs(self):
        from transport.bytecode import Cache
        line = self.tagged("1")
        self.assertIn("error", cli(line, "--js", "--workers", "1", status=1)[0])
        with self.assertRaisesRegex(ValueError, "requires --js"):
            batch.serve(io.BytesIO(), io.BytesIO(), 1, False, Cache())
        cache = Cache()
        data = job("<p>opaque</p>", evaluate("1".ljust(1024)))
        self.assertEqual(batch.serve(io.BytesIO(data * 2), io.BytesIO(), 2, True, cache), 0)
        self.assertEqual(cache.misses, 0)
        bad = self.tagged("1", "https://example.test/path")
        rows = cli(bad + line, "--js", "--bytecode-cache", "--workers", "1", status=1)
        self.assertIn("origin", rows[0]["error"])
        self.assertEqual(rows[1]["results"][0]["value"], 1)

    def test_workers_share_code_but_not_state_or_other_origins(self):
        from transport.bytecode import Cache
        source = """if ('previous' in globalThis) throw Error('leak');
        globalThis.previous=5;document.querySelector('main').textContent""".ljust(1024)
        cache = Cache()
        a, b = batch.Worker(True, cache), batch.Worker(True, cache)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        for worker, origin in [(a, "https://a.test"), (b, "https://a.test"), (b, "https://b.test")]:
            reply = worker.request(self.tagged(source, origin))
            self.assertEqual(reply["results"][0]["value"], "ok")
        self.assertEqual((cache.misses, cache.hits, len(cache.entries)), (4, 2, 4))
        changed = source.replace("=5", "=6")
        self.assertIn("results", a.request(self.tagged(changed, "https://a.test")))
        self.assertEqual((cache.misses, cache.hits), (5, 3))
        self.assertFalse(Cache().entries)

    def test_inline_script_timer_and_error_recovery(self):
        script = "globalThis.n=1;setTimeout(()=>n++,1)".ljust(1024)
        page = "<script>" + script + "</script>"
        data = job(page, {"action": "runScripts"}, {"action": "tick", "ms": 1}, evaluate("n"))
        expected = cli(data, "--js", "--workers", "1")[0]["results"]
        tagged = json.loads(data)
        tagged["origin"] = "https://app.test"
        tagged = json.dumps(tagged).encode() + b"\n"
        rows = cli(tagged + self.tagged("function (".ljust(1024)) + tagged,
                   "--js", "--bytecode-cache", "--workers", "1", status=1)
        self.assertEqual(rows[0]["results"], expected)
        self.assertIn("error", rows[1])
        self.assertEqual(rows[2]["results"], expected)

    def test_source_limit_still_applies_to_hits(self):
        script = "void 0".ljust(140000)
        data = self.tagged(script)
        tagged = json.loads(data)
        tagged.update(html=("<script>" + script + "</script>") * 2, steps=[{"action": "runScripts"}])
        rows = cli((json.dumps(tagged).encode() + b"\n") * 2, "--js", "--bytecode-cache",
                   "--workers", "1", status=1)
        self.assertTrue(all("256 KiB" in r["error"] for r in rows))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_memfd_equivalence_with_parallel_jobs_and_retirement(self):
        source = "if ('seen' in globalThis) throw Error('leak');globalThis.seen=42;seen".ljust(3000)
        lines = [self.tagged(source, f"https://{i % 2}.example") for i in range(12)]
        lines.insert(4, self.tagged("throw Error('retire')".ljust(2048)))
        lines.insert(6, job("opaque", evaluate("typeof seen")))
        data = b"".join(lines)
        args = ("--js", "--workers", "3", "--bytecode-cache")
        expected = cli(data, *args, status=1)
        self.assertEqual(cli(data, *args, "memfd", status=1), expected)
        self.assertEqual(expected[6]["results"][0]["value"], "undefined")
        self.assertEqual(expected[-1]["results"][0]["value"], 42)

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_memfd_cross_lane_hit_and_dead_worker_replacement(self):
        from transport.bytecode import Cache
        cache = Cache(transport="memfd")
        a, b = batch.Worker(True, cache), batch.Worker(True, cache)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        line = self.tagged("1".ljust(1024))
        reply = a.request(line)
        self.assertIn("results", reply)
        self.assertEqual(reply, b.request(line))
        old = b.sender
        b.child.kill()
        b.child.wait()
        self.assertIn("error", b.request(line))
        self.assertEqual(old.fileno(), -1)
        self.assertEqual(b.request(line), reply)
        self.assertEqual((cache.hits, cache.misses, cache.fallbacks), (4, 2, 0))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_pipe_fallback_between_two_mapped_objects_preserves_queue_order(self):
        from unittest.mock import patch
        from transport.bytecode import Cache
        import fcntl

        cache = Cache(transport="memfd")
        worker = batch.Worker(True, cache)
        self.addCleanup(worker.close)
        line = json.dumps({"origin": "https://example.test", "html": "<main>ok</main>",
                           "steps": [evaluate("globalThis.x = 20".ljust(1024)),
                                     evaluate("x * 2 + 2".ljust(1024))]}).encode() + b"\n"
        seal = fcntl.fcntl
        attempts = 0

        def fail_second(fd, op, arg):
            nonlocal attempts
            if op == fcntl.F_ADD_SEALS:
                attempts += 1
                if attempts == 2:
                    raise OSError("sealing unavailable")
            return seal(fd, op, arg)

        with patch.object(fcntl, "fcntl", fail_second):
            first = worker.request(line)
        self.assertEqual([r["value"] for r in first["results"]], [20, 42])
        self.assertEqual(worker.request(line), first)
        self.assertEqual((cache.misses, cache.hits, cache.fallbacks), (3, 3, 1))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_local_worker_reuses_code_without_dispatcher_or_page_state(self):
        from transport import batch_worker
        from transport.bytecode import LocalCache

        source = "if ('seen' in globalThis) throw Error('leak');globalThis.seen=42;seen".ljust(2000)
        line = self.tagged(source)
        data = line + job("opaque", evaluate("typeof seen")) + line
        cache = LocalCache()
        output = io.BytesIO()
        batch_worker.serve(io.BytesIO(data), output, True, local=cache)
        values = [json.loads(row)[0]["value"] for row in output.getvalue().splitlines()]
        self.assertEqual(values, [42, "undefined", 42])
        self.assertEqual((cache.hits, cache.misses, cache.fallbacks), (2, 2, 0))
        worker = batch.Worker(True, "local")
        self.addCleanup(worker.close)
        self.assertIsNone(worker.sender)
        self.assertIsNone(worker.cache)
        first = worker.request(line)
        self.assertEqual(first["results"][0]["value"], 42)
        self.assertEqual(first, worker.request(line))
        self.assertIn("error", worker.request(self.tagged("throw Error('retire')".ljust(2048))))
        self.assertIsNone(worker.child)
        self.assertEqual(first, worker.request(line))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_worker_caches_match_shared_cache_on_scripts_and_failures(self):
        script = "globalThis.n=1;setTimeout(()=>n++,1)".ljust(1024)
        tagged = json.loads(job("<script>" + script + "</script>", {"action": "runScripts"},
                                {"action": "tick", "ms": 1}, evaluate("n")))
        tagged["origin"] = "https://app.test"
        line = json.dumps(tagged).encode() + b"\n"
        data = (line * 5 + self.tagged("function (".ljust(2048)) + self.tagged("1", "opaque")
                + self.tagged("1".ljust(javascript.MAX_SOURCE + 1)) + line * 4)
        args = ("--js", "--workers", "2", "--bytecode-cache")
        expected = cli(data, *args, "memfd", status=1)
        for mode in ("local", "hybrid"):
            self.assertEqual(cli(data, *args, mode, status=1), expected)
        self.assertEqual(expected[-1]["results"][-1]["value"], 2)
        self.assertIn("256 KiB", expected[7]["error"])

    def test_local_requires_js(self):
        with self.assertRaisesRegex(ValueError, "requires --js"):
            batch.serve(io.BytesIO(), io.BytesIO(), 1, False, "local")

    def test_local_requires_descriptor_support_before_starting_workers(self):
        from unittest.mock import patch
        with patch.object(batch, "os", object()), patch.object(batch, "Worker") as worker:
            with self.assertRaisesRegex(ValueError, "Linux"):
                batch.serve(io.BytesIO(), io.BytesIO(), 1, True, "local")
            worker.assert_not_called()

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_worker_cache_inline_hits_still_count_against_source_budget(self):
        script = "void 0".ljust(140000)
        element = "<script>" + script + "</script>"
        def inline(html):
            tagged = json.loads(job(html, {"action": "runScripts"}))
            tagged["origin"] = "https://app.test"
            return json.dumps(tagged).encode() + b"\n"
        for mode in ("local", "hybrid"):
            rows = cli(inline(element) + inline(element * 2) + inline(element),
                       "--js", "--workers", "1", "--bytecode-cache", mode, status=1)
            self.assertIn("results", rows[0])
            self.assertIn("256 KiB", rows[1]["error"])
            self.assertEqual(rows[0]["results"], rows[2]["results"])

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_hybrid_compiles_once_and_reuses_without_dispatcher_traffic(self):
        from transport.bytecode import Cache
        cache = Cache(transport="hybrid")
        a, b = batch.Worker(True, cache), batch.Worker(True, cache)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        script = "if ('seen' in globalThis) throw Error('leak');globalThis.seen=42;seen".ljust(2048)
        line = self.tagged(script)
        first = a.request(line)
        self.assertEqual(first["results"][0]["value"], 42)
        self.assertEqual(b.request(line), first)
        self.assertEqual((cache.misses, cache.hits), (2, 2))
        for worker in (a, b):
            self.assertEqual(worker.request(self.tagged(script, "https://EXAMPLE.test:443")), first)
            self.assertEqual(worker.request(job("opaque", evaluate("typeof seen")))["results"][0]["value"],
                             "undefined")
        self.assertEqual((cache.misses, cache.hits), (2, 2))
        self.assertEqual(a.request(self.tagged(script, "https://other.test")), first)
        self.assertEqual((cache.misses, cache.hits), (4, 2))
        self.assertIn("error", b.request(self.tagged("throw Error('stop')")))
        self.assertIsNone(b.child)
        self.assertEqual(b.request(line), first)
        self.assertEqual((cache.misses, cache.hits, cache.fallbacks), (4, 4, 0))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_hybrid_retains_a_hot_script_after_dispatcher_eviction(self):
        from transport.bytecode import Cache
        cache = Cache(capacity=130000, transport="hybrid")
        worker = batch.Worker(True, cache)
        self.addCleanup(worker.close)
        line = self.tagged("40+2".ljust(1024))
        first = worker.request(line)
        self.assertEqual(first["results"][0]["value"], 42)
        self.assertEqual(worker.request(self.tagged("40+2".ljust(1024), "https://next.test")), first)
        self.assertGreater(cache.evictions, 0)
        before = (cache.misses, cache.hits)
        self.assertEqual(worker.request(line), first)
        self.assertEqual((cache.misses, cache.hits), before)

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_hybrid_mixed_sealed_and_byte_deliveries(self):
        from unittest.mock import patch
        from transport.bytecode import Cache
        cache = Cache(transport="hybrid")
        worker = batch.Worker(True, cache)
        self.addCleanup(worker.close)
        self.assertIn("results", worker.request(self.tagged("1")))
        line = self.tagged("21 * 2".ljust(1024))
        with patch("transport.bytecode.os.memfd_create", side_effect=OSError()):
            reply = worker.request(line)
        self.assertEqual(reply["results"][0]["value"], 42)
        self.assertEqual(worker.request(line), reply)
        self.assertEqual((cache.misses, cache.hits, cache.fallbacks), (2, 0, 1))

    @unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
    def test_hybrid_local_eviction_fetches_existing_object_without_recompiling(self):
        from transport.bytecode import Cache
        cache = Cache(transport="hybrid")
        worker = batch.Worker(True, cache)
        self.addCleanup(worker.close)
        # Five large source keys fill a worker LRU but fit in the dispatcher.
        lines = [self.tagged(f"{i} + 1".ljust(212000)) for i in range(5)]
        for i, line in enumerate(lines):
            self.assertEqual(worker.request(line)["results"][0]["value"], i + 1)
        self.assertEqual((cache.misses, cache.hits, cache.evictions), (6, 0, 0))
        for _ in range(2):
            self.assertEqual(worker.request(lines[0])["results"][0]["value"], 1)
        self.assertEqual((cache.misses, cache.hits, cache.evictions), (6, 1, 0))
