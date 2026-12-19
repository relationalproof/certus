"""Check the frozen benchmark inputs without contacting any site."""
import hashlib
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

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
