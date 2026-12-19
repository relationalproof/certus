"""Check the frozen benchmark inputs without contacting any site."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from statistics import median
import tempfile
import unittest
from unittest.mock import call, patch
from urllib.parse import urlsplit

from bench import capture, compatibility_report

BENCH = Path(__file__).resolve().parents[1] / "bench"


class Holdout(unittest.TestCase):
    def test_frozen_site_list(self):
        raw = (BENCH / "holdout.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "d8cd5ea4b5506c6db17e601f56901df1be77d454419f3affc1855f1d8a2cf589")
        sites = json.loads(raw)
        self.assertEqual(len(sites), 10)
        previous = json.loads((BENCH / "sites.json").read_text())
        hosts = {urlsplit(url).hostname.removeprefix("www.")
                 for group in previous.values() for url in group.values()}
        hosts.add("example.com")
        names = set()
        for entries in sites.values():
            self.assertEqual(len(entries), 10)
            for name, url in entries.items():
                self.assertRegex(name, r"^[a-z][a-z0-9-]*$")
                self.assertNotIn(name, names)
                names.add(name)
                parsed = urlsplit(url)
                self.assertEqual(parsed.scheme, "https")
                host = parsed.hostname.removeprefix("www.")
                self.assertFalse(any(host == old or host.endswith("." + old) or
                                     old.endswith("." + host) for old in hosts), url)
                hosts.add(host)

    def test_capture_keeps_failures_and_isolates_samples(self):
        sites = {"group": {"first": "https://a.example/", "second": "https://b.example/"}}
        with tempfile.TemporaryDirectory() as folder, patch.object(capture, "ROOT", Path(folder)):
            bench = Path(folder) / "bench"
            bench.mkdir()
            data = json.dumps(sites).encode()
            (bench / "holdout.json").write_bytes(data)
            (bench / "sites.json").write_bytes(b"{}")
            cache = Path(folder) / ".work"
            with patch.object(capture.client, "download") as download, redirect_stdout(io.StringIO()):
                download.side_effect = [
                    capture.client.CertusError("HTTP status 403"),
                    ({"status": 200, "redirects": 1, "url": "https://c.example/?query"}, b"ok"),
                ]
                capture.capture(True)
                capture.capture(False)
            self.assertEqual(download.call_args_list, [call(url) for url in sites["group"].values()])
            sample = cache / "holdout"
            result = json.loads((sample / "manifest.json").read_text())
            self.assertEqual(result["sites_sha256"], hashlib.sha256(data).hexdigest())
            first, second = result["pages"].values()
            self.assertEqual(first["error"], "HTTP status 403")
            self.assertEqual(second["final_host"], "c.example")
            self.assertEqual(second["sha256"], hashlib.sha256(b"ok").hexdigest())
            self.assertEqual((sample / "second.html").read_bytes(), b"ok")
            self.assertEqual(json.loads((cache / "compatibility/manifest.json").read_text())["pages"], {})

    def test_report_denominators_and_tree_independence(self):
        score = dict(all_mismatch=[], same_hrefs=True, same_text=True, same_tree=False,
                     both_empty=[0], certus_counts=[0], chromium_counts=[0],
                     first_mismatch=[], count_mismatch=[])
        page = dict(url="https://a.example/", group="mixed", fetch_ns=1000, comparison=score,
                    timing={mode: {"median_ns": 1000}
                            for mode in ("bench", "bench-query", "bench-markdown")})
        failed = dict(url="https://b.example/", group="mixed", error="HTTP status 403")
        data = {"selectors": ["a"], "pages": {
            "match": page,
            "mismatch": dict(page, comparison=dict(score, same_hrefs=False, same_tree=True)),
            "failure": failed, "unavailable": dict(failed, group="offline")}}
        with redirect_stdout(io.StringIO()) as output:
            compatibility_report.report(data)
        tables = output.getvalue()
        self.assertIn("Ordered results, excluding shared empty sets | n/a", tables)
        self.assertIn("All selectors, href output, and text | 1/2 (50.0%)", tables)
        self.assertIn("Download and combined agreement | 1/4 (25.0%)", tables)
        self.assertIn("| mixed | 2/3 | 1/2 (50.0%) | 1/3 (33.3%) | 1/2 (50.0%) |", tables)
        self.assertIn("| offline | 0/1 | n/a | 0/1 (0.0%) | n/a |", tables)
        for key, value in (("all_mismatch", [0]), ("same_hrefs", False), ("same_text", False)):
            self.assertFalse(compatibility_report.combined(dict(score, **{key: value})))

    def test_first_run_matches_frozen_inputs_and_raw_batches(self):
        raw = (BENCH / "holdout.json").read_bytes()
        data = json.loads((BENCH / "holdout-results.json").read_text())
        self.assertEqual(data["sites_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(data["parser_sha256"],
                         "299bc0073757e91f30de3809fbdfcf855444e08b32822d284cbec19b9fa55764")
        expected = [(name, group, url) for group, sites in json.loads(raw).items()
                    for name, url in sites.items()]
        self.assertEqual([(name, p["group"], p["url"]) for name, p in data["pages"].items()],
                         expected)
        width = len(data["selectors"])
        self.assertEqual(width, 32)
        scores = []
        for name, page in data["pages"].items():
            with self.subTest(page=name):
                if "error" in page:
                    self.assertNotIn("comparison", page)
                    self.assertNotIn("timing", page)
                    continue
                self.assertRegex(page["sha256"], r"^[a-f0-9]{64}$")
                c = page["comparison"]
                scores.append(c)
                counts = c["certus_counts"], c["chromium_counts"]
                for values in counts:
                    self.assertEqual(len(values), width)
                self.assertEqual(c["both_empty"], [i for i, pair in enumerate(zip(*counts))
                                                   if pair == (0, 0)])
                self.assertEqual(c["count_mismatch"], [i for i, (x, y) in enumerate(zip(*counts))
                                                       if x != y])
                self.assertTrue(set(c["count_mismatch"]) <= set(c["all_mismatch"]))
                self.assertTrue(set(c["first_mismatch"]) <= set(c["all_mismatch"]))
                self.assertEqual(c["same_tree"], c["first_tree_diff"] is None)
                self.assertEqual(set(page["timing"]), {"bench", "bench-query", "bench-markdown"})
                for timing in page["timing"].values():
                    batches = timing["batches_ns"]
                    self.assertEqual(len(batches), 9)
                    self.assertGreater(min(batches), 0)
                    self.assertAlmostEqual(median(batches) / timing["iterations"],
                                           timing["median_ns"], delta=0.5)
        self.assertEqual(len(scores), 83)
        self.assertEqual(sum(map(compatibility_report.combined, scores)), 75)
        self.assertEqual(sum(len(c["all_mismatch"]) for c in scores), 94)

    def test_replays_keep_inputs_and_chromium_reference(self):
        for first, replay, n in [("holdout-results", "holdout-replay", 83),
                                 ("compatibility-optimized", "compatibility-post-holdout", 34)]:
            original, current = [json.loads((BENCH / (name + ".json")).read_text())
                                 for name in (first, replay)]
            for key in ("utc", "selectors", "chromium", "playwright"):
                self.assertEqual(current[key], original[key])
            if replay == "holdout-replay":
                self.assertEqual(current["baseline_sha256"], original["parser_sha256"])
            self.assertEqual(list(current["pages"]), list(original["pages"]))
            checked = 0
            for name, page in current["pages"].items():
                with self.subTest(replay=replay, page=name):
                    before = original["pages"][name]
                    if "error" in before:
                        self.assertEqual(page, before)
                        continue
                    self.assertEqual(page["sha256"], before["sha256"])
                    c = page["comparison"]
                    self.assertEqual(c["chromium_counts"], before["comparison"]["chromium_counts"])
                    self.assertTrue(c["same_tree"] and compatibility_report.combined(c))
                    self.assertEqual(c["first_mismatch"], [])
                    self.assertEqual(c["count_mismatch"], [])
                    checked += 1
            self.assertEqual(checked, n)

    def test_dynamic_report_uses_the_same_pages_and_scores_every_turn(self):
        static = json.loads((BENCH / "holdout-replay.json").read_text())
        dynamic = json.loads((BENCH / "dynamic-results.json").read_text())
        for key in ("chromium", "parser_sha256"):
            self.assertEqual(dynamic[key], static[key])
        self.assertEqual(list(dynamic["pages"]), list(static["pages"]))
        for name, result in dynamic["pages"].items():
            original = static["pages"][name]
            if "error" in original:
                self.assertEqual(result, {"error": original["error"]})
                continue
            self.assertEqual(result["sha256"], original["sha256"])
            index = static["selectors"].index("h1")
            headings = original["comparison"]["chromium_counts"][index]
            self.assertEqual(result["reference"], {"values": [headings, ["attached", True]], "requests": 0})
            self.assertTrue(result["match"])
            self.assertEqual(result["reference"], result["actual"])
        cases = dynamic["fixtures"]
        self.assertEqual(len({c["name"] for c in cases}), 12)
        for group in ("dom", "events", "fetch", "hydration"):
            outcomes = [c["match"] for c in cases if c["group"] == group]
            self.assertCountEqual(outcomes, [True, True, False])
        for case in cases:
            self.assertEqual(case["match"], case["reference"] == case["actual"])

    def test_dynamic_replay_preserves_reference_and_input_digests(self):
        original = json.loads((BENCH / "dynamic-results.json").read_text())
        replay = json.loads((BENCH / "dynamic-replay.json").read_text())
        self.assertEqual(replay["pages"], original["pages"])
        self.assertEqual(replay["chromium"], original["chromium"])
        self.assertEqual(len(replay["fixtures"]), 12)
        for before, after in zip(original["fixtures"], replay["fixtures"]):
            with self.subTest(case=before["name"]):
                for key in ("group", "name", "reference"):
                    self.assertEqual(before[key], after[key])
                self.assertTrue(after["match"])
                self.assertEqual(after["actual"], before["reference"])
