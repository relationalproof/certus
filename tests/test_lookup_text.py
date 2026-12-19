"""Read short DOM text together with selector matches in one transaction."""
import struct
import unittest
from unittest.mock import Mock

from transport import client, javascript
from transport.session import Session


class LookupProtocol(unittest.TestCase):
    def test_malformed_replies(self):
        pair = struct.pack("<3Q", 2, 1, 2)
        empty = bytes(8)
        for raw in [b"", struct.pack("<Q", 1025), pair[:-1], pair + empty, pair + empty * 2 + b"x",
                    struct.pack("<2Q", 1, 0), struct.pack("<2Q", 1, 1048577),
                    pair + struct.pack("<Q", 1025), pair + struct.pack("<Q", 2) + b"x",
                    struct.pack("<3Q", 1, 1, 0)]:
            with self.subTest(raw=raw), self.assertRaises(client.CertusError):
                javascript.Bridge.lookup_text(raw)

    def test_selector_validation_and_budget_apply_before_dispatch(self):
        page = Mock()
        for args in [[], [1], ["x" * 1025], ["p", "q"]]:
            with self.assertRaises((client.CertusError, ValueError)):
                javascript.Bridge(page).call(["lookup-text", *args])
        bridge = javascript.Bridge(page)
        bridge.calls = 128
        with self.assertRaisesRegex(client.CertusError, "call limit"):
            bridge.call(["lookup-text", "p"])
        page.command.assert_not_called()


class LookupText(unittest.TestCase):
    def lookup(self, html, selector, count, prefetched):
        with Session() as session:
            session.load("about:blank", html.encode())
            page = session.page
            page.command("begin")
            bridge = javascript.Bridge(page)
            handles, values = bridge.call(["lookup-text", selector])
            self.assertEqual(bridge.calls, 1)
            self.assertEqual(len(handles), count)
            self.assertEqual(handles, bridge.call(["lookup", selector]))
            if prefetched:
                self.assertEqual(values, [bridge.call(["text", handle]) for handle in handles])
            else:
                self.assertEqual(values, [])
            _, writes, _ = page.command("commit")
            self.assertEqual(writes, 0)
            return values

    def test_nested_entities_unicode_and_empty_values(self):
        self.assertEqual(self.lookup("<p>雪<b> &amp;\n</b></p><p></p>", "p", 2, True), ["雪 &\n", ""])
        self.lookup("<div><div>x</div><script>a&amp;b</script></div>", "div", 2, True)

    def test_batch_bounds_leave_handles_available(self):
        for count in (0, 1, 2, 16, 17, 1024):
            self.lookup("<p>a</p>" * count, "p", count, 2 <= count <= 16)
        self.lookup("<p>" + "x" * 1025 + "</p><p>b</p>", "p", 2, False)
        for count in (4, 5):
            self.lookup(("<p>" + "x" * 1024 + "</p>") * count, "p", count, count == 4)
        for count in (128, 129):
            self.lookup("<div>" + "<i></i>" * count + "</div><div></div>", "div", 2, count == 128)
        with self.assertRaisesRegex(client.CertusError, "too-many-matches"):
            self.lookup("<p></p>" * 1025, "p", 1025, False)
