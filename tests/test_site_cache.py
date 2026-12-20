"""Check the offline worker with trusted synthetic inputs only."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench import site_cache as replay, site_worker as worker
from transport import batch_worker, bytecode, javascript
from transport.session import Session


class SiteCache(unittest.TestCase):
    def test_orders_balance_positions_and_transitions(self):
        orders = replay.ORDERS
        self.assertEqual(len(orders), 4)
        for position in zip(*orders):
            self.assertEqual(sorted(position), list(range(4)))
        self.assertEqual(len({pair for order in orders for pair in zip(order, order[1:])}), 12)

    def test_inputs_keep_recaptures_separate(self):
        plans, costs = replay.inputs()
        self.assertEqual(len(costs), 506)
        for name, counts in (("pages", [83, 83]), ("inline", [63, 61]), ("network", [49, 47])):
            self.assertEqual(list(map(len, plans[name])), counts)
            for jobs in plans[name]:
                for job in jobs.values():
                    bytecode.origin_key(job["origin"])
        visits = plans["network"]
        full = list(replay.schedule(visits, False))
        pairs = list(replay.schedule(visits, True))
        self.assertEqual(sorted(full), sorted(pairs))
        self.assertNotEqual(full, pairs)
        for name in visits[0].keys() & visits[1].keys():
            self.assertEqual(pairs.index((0, name, visits[0][name])) + 1,
                             pairs.index((1, name, visits[1][name])))

    def test_body_integrity_and_identifiers(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(worker, "ROOT", Path(folder)):
            path = Path(folder) / ".work/holdout"
            path.mkdir(parents=True)
            (path / "one.html").write_bytes(b"test")
            self.assertEqual(worker.document("one", replay.digest(b"test")), "test")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                worker.document("one", replay.digest(b"changed"))
            with self.assertRaises(ValueError):
                worker.document("../one", "")
            with self.assertRaises(ValueError):
                worker.script("../source")

    def test_size_boundaries_and_lru(self):
        self.assertEqual([worker.bucket(b"S", n) for n in [1024, 16383, 16384, 65535, 65536]],
                         ["small", "small", "medium", "medium", "large"])
        cache, stats = bytecode.Cache(capacity=1600), Counter()
        worker.observe(cache, stats)
        with patch.object(bytecode, "compile_source", return_value=b"blob"):
            for origin in (b"a", b"a", b"b", b"a"):
                cache.lookup(origin, b"S", bytes(1024))
        self.assertEqual((stats["hit.small"], stats["miss.small"], stats["evictions"]), (1, 3, 2))


@unittest.skipUnless((javascript.ENGINE.parent / "prepare/certus_batch").is_file()
                     and hasattr(os, "memfd_create"), "build //js:prepare/certus_batch on Linux")
class SiteWorker(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(javascript, "ENGINE", javascript.ENGINE))
        stack.enter_context(patch.object(javascript.Bridge, "scripts", javascript.Bridge.scripts))
        self.cache = bytecode.LocalCache()
        self.run_job = worker.adapter(self.cache)

    def job(self, job, cached):
        with Session(js=True, budget=0) as session, self.cache.channel("https://example.org") as lookup:
            if cached:
                session.runtime.batch_cache = lookup
            return json.loads(self.run_job(session, job))

    def test_page_digest_covers_full_results_and_redacts_failures(self):
        html = "<p>Test</p><script>document.querySelector('p').textContent='New'</script>"
        with Session(js=True, budget=0) as session:
            raw = batch_worker.execute(session, dict(html=html, steps=worker.STEPS))
        with patch.object(worker, "document", return_value=html):
            result = self.job(dict(site="one", sha256=""), False)
            self.assertEqual(result, ["ok", replay.digest(raw), {}, 1, 1])
        with patch.object(worker, "document", return_value="<script>throw TypeError('private')</script>"):
            with self.assertRaises(ValueError) as error:
                self.job(dict(site="two", sha256=""), True)
        summary = str(error.exception)
        self.assertNotIn("private", summary)
        kind, _, stats = json.loads(summary)
        self.assertEqual((kind, stats["miss.boot"]), ("type", 1))

    def test_captured_scripts_prepare_source_and_mapped_objects(self):
        with patch.object(worker, "script", return_value=b"throw Error('private')".ljust(2048)):
            cold, first, second = [self.job(dict(scripts=["key"]), cached) for cached in (False, True, True)]
        self.assertEqual(cold[3:], [1, 0])
        self.assertEqual(cold[:2], first[:2])
        self.assertEqual(first[:2], second[:2])
        for row, label in ((first, "miss"), (second, "hit")):
            self.assertEqual(row[2][label + ".small"], 1)
            self.assertEqual(row[2][label + ".boot"], 1)
