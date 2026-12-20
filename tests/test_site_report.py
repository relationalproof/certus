"""Reproduce published results without downloading or running any site code."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from bench import site_report as report

BENCH = Path(__file__).resolve().parents[1] / "bench"


class SiteReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packed = json.loads((BENCH / "site-cache.json").read_bytes())
        cls.data = report.unpack(deepcopy(cls.packed))

    def test_reproduce_and_round_trip(self):
        self.assertEqual(report.report(self.data), (BENCH / "site-cache-results.md").read_text())
        self.assertEqual(report.pack(deepcopy(self.data)), self.packed)
        self.assertEqual(len(self.data["trials"]), 64)
        self.assertEqual(sum(len(p["ns"]) for t in self.data["trials"] for p in t["passes"]), 7712)

    def test_reject_partial_or_changed_trials(self):
        for mutation in ("order", "timing", "error", "tier", "evictions", "cli", "script"):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                rows = data["trials"]
                if mutation == "order":
                    rows.reverse()
                elif mutation == "timing":
                    rows[0]["passes"][0]["ns"].pop()
                elif mutation == "error":
                    row = rows[1]["passes"][0]
                    row["replies"] = deepcopy(row["replies"])
                    failed = next(r for r in row["replies"].values() if r[0] != "ok")
                    failed[1] = "0" * 64
                elif mutation == "tier":
                    rows[2]["passes"][0]["worker"]["miss.boot"] -= 1
                elif mutation == "evictions":
                    rows[5]["passes"][1]["shared"]["evictions"] += 1
                elif mutation == "cli":
                    data["public"]["counts"]["local"]["ok"] -= 1
                else:
                    rows[5]["passes"][1]["shared"]["hit.large"] = 1
                report.report(data)

    def test_response_index_is_bounded(self):
        packed = deepcopy(self.packed)
        packed["trials"][0]["passes"][0]["index"] = -1
        with self.assertRaises(ValueError):
            report.unpack(packed)
