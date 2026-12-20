"""Only the locally compiled object may reach the QuickJS bytecode reader."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bench import script_cost as cost


class ScriptCost(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.object(cost, "CACHE", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        (cost.CACHE / "sources").mkdir()

    def add(self, body):
        key = cost.digest(body)
        (cost.CACHE / "sources" / key).write_bytes(body)
        return key

    def test_reject_invalid_script_keys_and_changed_files(self):
        key = self.add(b"ok")
        (cost.CACHE / "sources" / key).write_bytes(b"bad")
        for bad in (key, "../x", "." * 64, self.add(bytes(262145))):
            with self.assertRaises(ValueError):
                cost.measure(bad)

    @unittest.skipUnless(cost.BINARY.is_file(), "build //js:script_cost")
    def test_throw_is_never_executed_and_bad_syntax_is_retained(self):
        row = cost.measure(self.add(b"throw Error('never evaluated')"))
        self.assertGreater(row["bytecode"], 0)
        self.assertEqual(len(row["samples"]), 10)
        for sample in row["samples"]:
            self.assertEqual(len(sample), 5)
            self.assertTrue(all(value >= 0 for value in sample))
        self.assertTrue(all(median(col) > 0 for col in zip(*row["samples"])))
        self.assertEqual(cost.measure(self.add(b"function ("))["error"], "compile")
