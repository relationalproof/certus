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
