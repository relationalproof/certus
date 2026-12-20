"""Exercise the normal Certus collector with local script bodies."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from bench import script_capture as sc
from transport import client


class ScriptCapture(unittest.TestCase):
    def capture(self, body, worker):
        with TemporaryDirectory() as temp, patch.object(sc, "CACHE", Path(temp)), \
                patch.object(client, "download", return_value=({"url": "https://sample.test/a/"}, body)), \
                patch.object(client, "ResourceWorker", return_value=worker):
            directory = Path(temp) / "sources"
            directory.mkdir()
            _, page = sc.visit(("test", "https://sample.test/"))
            worker.close.assert_called_once()
            return page, sorted(p.read_bytes() for p in directory.iterdir())

    def test_order_defer_blank_module_and_duplicate_scripts(self):
        worker = Mock()
        worker.get.side_effect = [({}, b"middle"), ({}, b"later")]
        page, sources = self.capture(b'<base href="/files/"><script defer src="last"></script>'
                                     b'<script>one</script><script type="module">skip</script>'
                                     b'<script src="second"></script><script>  </script><script>one</script>', worker)
        self.assertEqual(sources, [b"later", b"middle", b"one"])
        self.assertEqual(page["inline"]["scripts"], [["inline", sc.digest(b"one")]] * 2)
        self.assertEqual(page["network"]["blank"], 1)
        self.assertEqual(page["network"]["scripts"], [
            ["inline", sc.digest(b"one")], ["external", sc.digest(b"middle")],
            ["inline", sc.digest(b"one")], ["external", sc.digest(b"later")]])
        self.assertEqual([call.args[1] for call in worker.get.call_args_list],
                         ["https://sample.test/files/second", "https://sample.test/files/last"])

    def test_stop_before_first_disallowed_or_oversized_input(self):
        for result, stop in [(client.CertusError("cross-origin resource denied"), "resource-origin"),
                             (({}, b"x" * sc.javascript.MAX_SOURCE), "source-limit")]:
            worker = Mock()
            worker.get.side_effect = [result]
            page, _ = self.capture(b'<script>one</script><script src="next"></script><script>two</script>', worker)
            self.assertEqual(page["network"]["stop"], stop)
            self.assertEqual(page["network"]["scripts"], [["inline", sc.digest(b"one")]])
            self.assertEqual(len(page["inline"]["scripts"]), 2)

    def test_collection_error_precedes_any_input(self):
        worker = Mock()
        page, _ = self.capture(b'<script>one</script><script integrity="test" src="next"></script>', worker)
        self.assertEqual(page["network"]["stop"], "collection-integrity-or-src")
        self.assertEqual(page["network"]["scripts"], [])
        worker.get.assert_not_called()

    def test_no_response_body_or_url_in_document_failure(self):
        with patch.object(client, "download", side_effect=client.CertusError("HTTP status 404")):
            self.assertEqual(sc.visit(("test", "https://sample.test/")), ("test", {"error": "document-http"}))
