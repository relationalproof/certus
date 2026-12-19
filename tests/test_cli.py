import random
from pathlib import Path
import subprocess
import unittest

from model import oracle

BINARY = Path(__file__).resolve().parents[1] / "bazel-bin/cli/certus"


class Replay(unittest.TestCase):
    def check_trace(self, slots, budget, actions):
        data = f"{slots} {budget}\n" + "\n".join(actions)
        result = subprocess.run([BINARY], input=data.encode(), capture_output=True, check=True)
        self.assertEqual(result.stdout, oracle(slots, budget, actions))
        self.assertRegex(result.stderr, rb"^replay_ns=\d+\n$")

    def test_reuse_and_unrelated(self):
        self.check_trace(2, 3, [
            "click 0 0", "snapshot", "click 1 0", "replace 0", "replace 0",
            "click 1 0", "click 1 1", "snapshot", "click 1 0", "click 2 0", "click 2 1"
        ])

    def test_navigation(self):
        self.check_trace(1, 5, [
            "snapshot", "navigate", "click 1 0", "click 2 0", "snapshot",
            "click 1 0", "click 3 0", "snapshot", "click 3 0", "click 4 0"
        ])

    def test_bounds(self):
        for n in [0, 1, 8]:
            for b in [0, 1, 2**64 - 1]:
                self.check_trace(n, b, [
                    "snapshot", f"replace {n}", f"click 1 {n}", "click 1 0",
                    f"click 1 {2**64 - 1}", f"click {2**64 - 1} 0", "replace 0"
                ])

    def test_invalid_traces(self):
        for data in ["", "1 -1", "1048577 0", "1 1 replace", "1 1 click 0",
                     "1 1 unknown", f"1 1 click {2**64} 0"]:
            result = subprocess.run([BINARY], input=data.encode(), capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (2, b""))

    def test_randomized(self):
        for seed in range(32):
            rng = random.Random(seed)
            slots, budget = rng.randrange(1, 80), rng.randrange(1, 400)
            epoch, actions = 0, []
            for _ in range(4096):
                event, slot = rng.randrange(100), rng.randrange(slots + 1)
                if event < 10:
                    epoch += 1
                    actions.append("snapshot" if event < 8 else "navigate")
                elif event < 40:
                    actions.append(f"replace {slot}")
                else:
                    request = epoch if event < 90 else rng.randrange(epoch + 3)
                    actions.append(f"click {request} {slot}")
            self.check_trace(slots, budget, actions)
