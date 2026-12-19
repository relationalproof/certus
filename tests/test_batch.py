"""Exercise the offline batch protocol against real Certus processes."""
import io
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
