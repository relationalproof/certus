"""Small traces with exact entry sizes, timing charges and eviction order."""
import unittest

from bench.script_reuse import Cache, Cost, reuse, saving, permutations

COSTS = dict(a=Cost(10, 26, 100, 20, 10, 3, 1), b=Cost(10, 26, 90, 20, 10, 3, 1),
             c=Cost(10, 26, 30, 15, 10, 2, 1), big=Cost(12, 125, 20, 5, 3, 2, 1))


def seq(s, origin="site"):
    return [(origin, "inline", k) for k in s]


class ScriptReuse(unittest.TestCase):
    def test_exact_fit_new_origin_and_oversized_write(self):
        cache = Cache(100)
        first = cache.replay(seq("aa"), COSTS)
        self.assertEqual(first["hits"], 1)
        self.assertEqual(first["retained"], 0)
        self.assertEqual(first["baseline"], 200)
        self.assertEqual(saving(first), 100 - 23 - 14)
        large = cache.replay(seq(["big"]), COSTS)
        self.assertEqual((large["oversized"], saving(large), cache.used), (1, -7, 100))
        another = cache.replay(seq("a", "other"), COSTS)
        self.assertEqual((another["hits"], another["evictions"]), (0, 1))
        self.assertEqual(Cache(0).replay(seq("aa"), COSTS)["overhead"], 0)

    def test_lru_recency_and_prior_pass_accounting(self):
        cache = Cache(200)
        cache.replay(seq("ab"), COSTS)
        second = cache.replay(seq("aacbb"), COSTS)
        self.assertEqual((second["retained"], second["hits"], second["evictions"]), (1, 3, 2))
        self.assertEqual(list(cache.items), [("site", "c"), ("site", "b")])
        self.assertEqual(cache.used, 200)

    def test_source_identity_differs_from_cross_origin_reuse(self):
        counts = reuse(seq("ab") + seq("aa", "other"), seq("ac"), COSTS)
        self.assertEqual((counts["same"], counts["cross"], counts["return"]), (1, 1, 1))
        self.assertEqual(counts["crossCPU"], 100)

    def test_permutations_keep_script_order_and_errors_out(self):
        pages = {i: {"origin": i, "inline": {"scripts": [("inline", "a"), ("inline", "b")]}}
                 for i in range(6)}
        pages[6] = {"error": "document-http"}
        runs = list(permutations({"pages": pages}, "inline", 10))
        self.assertEqual(runs, list(permutations({"pages": pages}, "inline", 10)))
        self.assertNotEqual(runs[0], runs[1])
        for run in runs:
            self.assertEqual(len(run), 12)
            for i in range(0, 12, 2):
                self.assertEqual(run[i:i+2], seq("ab", run[i][0]))


class PublishedReuse(unittest.TestCase):
    def test_report_reproduces_without_network_or_script_sources(self):
        import json
        from bench import script_reuse as sr
        data = json.loads(sr.SITES.with_name("script-reuse.json").read_bytes())
        self.assertEqual(sr.report(data), sr.SITES.with_name("script-reuse-results.md").read_text())

    def test_reject_missing_scripts_bad_clocks_and_mixed_modes(self):
        import json
        from bench import script_reuse as sr
        source = sr.SITES.with_name("script-reuse.json").read_bytes()
        for mutation in ("missing", "clock", "pass", "site", "kind", "frames", "source"):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                data = json.loads(source)
                page = next(p for p in data["passes"][0]["pages"].values()
                            if "inline" in p and p["inline"]["scripts"])
                costs = data["costs"]
                cost = next(iter(costs.values()))
                if mutation == "missing":
                    costs.popitem()
                elif mutation == "clock":
                    cost["samples"][0][0] = -1
                elif mutation == "pass":
                    data["passes"].reverse()
                elif mutation == "site":
                    data["passes"][1]["pages"].popitem()
                elif mutation == "kind":
                    page["inline"]["scripts"][0][0] = "external"
                elif mutation == "frames":
                    page["network"]["scripts"] = [["external", next(iter(costs))]] * 9
                elif mutation == "source":
                    cost["source"] = 262145
                sr.validate(data)
