"""Compare bounded preorder reads with the individual page commands."""
import struct
import unittest

from transport import client, javascript
from transport.session import Session


class ChildTree(unittest.TestCase):
    def test_wire_validation(self):
        def row(handle, parent=0, tag=b"i"):
            return struct.pack("<QQQ", handle, parent, len(tag)) + tag

        decode = javascript.Bridge.child_tree
        self.assertEqual(decode(1, 1, row(3) + row(2, 1, b"")), [True, [(3, 0, "i"), (2, 1, "")]])
        for flag, raw in [(2, b""), (0, b"x"), (0, struct.pack("<QB", 2, 2)),
                          (0, struct.pack("<QB", 1, 0)), (0, bytes(9217)),
                          (1, row(1)), (1, row(0)), (1, row(1048577)), (1, row(2) * 2),
                          (1, row(2, 1)), (1, row(2) + row(3) + row(4, 1)),
                          (1, row(2, 0, b"") + row(3, 1)), (1, row(2, 0, b"z" * 129)),
                          (1, row(2, 0, b"\xff")), (1, row(2)[:-1]), (1, row(2)[:23]),
                          (1, b"".join(row(i) for i in range(2, 67)))]:
            with self.subTest(flag=flag, length=len(raw)), self.assertRaises(client.CertusError):
                decode(1, flag, raw)

    def test_exact_snapshot_and_direct_child_limits(self):
        for count in (0, 64, 65, 1024, 1025):
            with self.subTest(count=count), Session() as session:
                session.load("about:blank", b"<main>" + b"<i></i>" * count + b"</main>")
                session.page.command("begin")
                call = javascript.Bridge(session.page).call
                if count > 1024:
                    with self.assertRaisesRegex(client.CertusError, "too-many-children"):
                        call(["child-tree", 1])
                    continue
                complete, rows = call(["child-tree", 1])
                self.assertEqual(complete, count <= 64)
                self.assertEqual(len(rows), count)
                self.assertEqual([r[:2] for r in rows], call(["children", 1]))

    def test_tag_boundary_falls_back_for_the_whole_subtree(self):
        for length in (128, 129):
            with self.subTest(length=length), Session() as session:
                tag = b"x" * length
                session.load("about:blank", b"<main><b><" + tag + b"></" + tag + b"></b></main>")
                session.page.command("begin")
                call = javascript.Bridge(session.page).call
                self.assertEqual(call(["tag", 3]), tag.decode())
                expected = [True, [(2, 0, "b"), (3, 1, tag.decode())]] if length == 128 else [False, [(2, 0)]]
                self.assertEqual(call(["child-tree", 1]), expected)

    def test_stable_handles_on_detached_reordered_tree(self):
        with Session() as session:
            session.load("about:blank", b"<main><div>A<B>c</B><i></i></div></main>")
            session.page.command("begin")
            call = javascript.Bridge(session.page).call
            call(["remove", 1, 2])
            call(["append", 2, 3])
            self.assertEqual(call(["child-tree", 2]), [True, [
                (4, 0, call(["tag", 4])), (5, 1, ""), (6, 0, call(["tag", 6])), (3, 0, "")]])
            self.assertEqual(call(["child-tree", 5]), [True, []])
            self.assertEqual(call(["child-tree", 1]), [True, []])
