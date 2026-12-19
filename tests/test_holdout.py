"""Check the frozen benchmark inputs without contacting any site."""
from contextlib import redirect_stdout
import io
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch
from urllib.parse import urlsplit

from bench import capture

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
