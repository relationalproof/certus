"""Check the public CLI comparison on synthetic replies."""
import json
import unittest

from bench import site_cli
from bench.site_cache import digest, encode


class PublicOutput(unittest.TestCase):
    def test_full_content_error_and_rejection(self):
        names = ["a", "b", "c"]
        results = [{"markdown": "✓"}]
        expected = {"a": ["ok", digest(json.dumps(results, separators=(",", ":")).encode())],
                    "b": ["type", digest(b"lost")], "c": ["ok", ""]}
        raw = b"\n".join([encode(dict(line=1, results=results)), encode(dict(line=2, error="lost")),
                          encode(dict(line=3, error="job exceeds 1 MiB"))])
        self.assertEqual(site_cli.check(raw, expected, ["c"], names), dict(ok=1, failed=1, oversized=1))
        for bad in (raw.replace(b"markdown", b"text"), raw.replace(b"lost", b"changed"),
                    raw.replace(b"1 MiB", b"2 MiB"), raw.replace(b'"line":2', b'"line":3'), raw.splitlines()[0]):
            with self.assertRaises(ValueError):
                site_cli.check(bad, expected, ["c"], names)
