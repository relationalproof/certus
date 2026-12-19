"""Compare ordered removal and append groups with individual Rattle commands."""
import random
import unittest
from unittest.mock import Mock

from transport import client, javascript
from transport.session import Session


class EditGroups(unittest.TestCase):
    HTML = b"<main><div>A<i>1<b>x</b></i>B<u>2</u><a>3</a></div><p>end</p></main>"

    def test_frame_bounds_and_request_budget(self):
        page = Mock()
        bridge = javascript.Bridge(page)
        for args in ([], [1], [1, 1], [1, 0, 2], [1, 2, 2], [1, True, 2],
                     [1, 1, False], [0, 1, 2], [1, 1, 1048577], [1, 1] + [2] * 33):
            with self.subTest(args=args), self.assertRaises(client.CertusError):
                bridge.call(["edit-many", *args])
        page.command.assert_not_called()
        bridge.calls = 127
        bridge.call(["edit-many", 1, 2, *range(2, 34)])
        page.command.assert_called_once_with("edit-many 1 2 " + " ".join(map(str, range(2, 34))))
        with self.assertRaisesRegex(client.CertusError, "call limit"):
            bridge.call(["edit-many", 1, 1, 2])

    def exercise(self, grouped, detached):
        rng = random.Random(719)
        observations = []
        with Session() as session:
            size = session.load("about:blank", self.HTML)["nodes"]
            page = session.page
            page.command("begin")
            call = javascript.Bridge(page).call
            if detached:
                call(["remove", 1, 2])
            children = [h for h, _ in call(["children", 2])]
            page.command("commit")
            for _ in range(20):
                removed = rng.sample(children, rng.randint(1, len(children)))
                appended = rng.sample(removed, len(removed))
                # Also exercise repeated appends of existing siblings.
                appended.extend(rng.choices(children, k=2))
                page.command("begin")
                call = javascript.Bridge(page).call
                if grouped:
                    call(["edit-many", 2, len(removed), *removed, *appended])
                else:
                    for child in removed:
                        call(["remove", 2, child])
                    for child in appended:
                        call(["append", 2, child])
                tree = [(call(["children", h]), call(["parent", h]), call(["connected", h]),
                         call(["text", h])) for h in range(1, size + 1)]
                state, writes, base = page.command("commit")
                self.assertEqual(writes, 0 if detached else len(removed) + len(appended))
                observations.append((tree, state, base))
        return observations

    def test_mixed_subtrees_match_sequential_edits(self):
        for detached in (False, True):
            with self.subTest(detached=detached):
                self.assertEqual(self.exercise(True, detached), self.exercise(False, detached))

    def test_late_failure_restores_snapshot_and_every_prior_edit(self):
        with Session() as session:
            session.load("about:blank", self.HTML)
            snap = session.run({"action": "snapshot"})
            page = session.page
            for group, message in [([2, 3, 3], "invalid-tree-edit"),
                                   ([1, 3, 3, 1], "invalid-tree-edit"),
                                   ([1, 3, 9999], "detached-element")]:
                page.command("begin")
                call = javascript.Bridge(page).call
                before = call(["children", 2])
                with self.assertRaisesRegex(client.CertusError, message):
                    call(["edit-many", 2, *group])
                page.command("abort")
                page.command("begin")
                call = javascript.Bridge(page).call
                self.assertEqual(call(["children", 2]), before)
                self.assertEqual(call(["text", 2]), "A1xB23")
                page.command("commit")
                self.assertEqual(session.run({"action": "query", "selector": "a"})["epoch"], snap["epoch"])
