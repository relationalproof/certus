"""Cache accounting, isolation, and concurrency independent of timing."""
from concurrent.futures import ThreadPoolExecutor
import io
from threading import Event
import unittest
from unittest.mock import patch

from transport import bytecode as bc


class CacheTests(unittest.TestCase):
    def test_origin_partition(self):
        self.assertEqual(bc.origin_key("https://Example.test:443"), bc.origin_key("https://example.test"))
        for other in ("http://example.test", "https://example.test:8443", "https://other.test"):
            self.assertNotEqual(bc.origin_key(other), bc.origin_key("https://example.test"))
        for invalid in (None, "opaque", "https://a.test/", "https://user@a.test", "https://a.test?",
                        "https://a.test#x", "https://a.test:0", "https://.test", "https://a:65536"):
            with self.assertRaises(ValueError):
                bc.origin_key(invalid)

    @patch.object(bc, "compile_source", side_effect=lambda source: source + b"!")
    def test_byte_exact_lru_and_oversize(self, compile_source):
        cache = bc.Cache(10)
        def get(source, origin=b"a", frame=b"S"):
            return cache.lookup(origin, frame, source)
        for source in (b"x", b"y", b"x", b"z"):
            self.assertEqual(get(source), source + b"!")
        self.assertEqual((cache.used, cache.peak, cache.evictions, cache.hits), (10, 10, 1, 1))
        self.assertEqual(get(b"oversize"), b"oversize!")
        self.assertEqual(cache.used, 10)
        get(b"x")
        get(b"x", b"b")
        get(b"x", b"b", b"L")
        self.assertEqual((cache.hits, cache.misses, compile_source.call_count), (2, 6, 6))

    def test_concurrent_miss_compiles_once_without_blocking_other_keys(self):
        ready, release = Event(), Event()
        def compile_source(source):
            if source == b"x":
                ready.set()
                self.assertTrue(release.wait(5))
            return b"data"
        cache = bc.Cache()
        with patch.object(bc, "compile_source", compile_source), ThreadPoolExecutor(3) as pool:
            first = pool.submit(cache.lookup, b"a", b"L", b"x")
            self.assertTrue(ready.wait(5))
            second = pool.submit(cache.lookup, b"a", b"L", b"x")
            self.assertEqual(pool.submit(cache.lookup, b"a", b"L", b"y").result(5), b"data")
            release.set()
            self.assertEqual(first.result(), second.result())
        self.assertEqual((cache.misses, cache.waits + cache.hits), (2, 1))
        self.assertFalse(cache.pending)

    @patch.object(bc, "compile_source", side_effect=[b"", b"ok"])
    def test_failed_compilation_and_incomplete_frames(self, compile_source):
        cache = bc.Cache()
        self.assertFalse(cache.lookup(b"a", b"B", b"x"))
        self.assertEqual(cache.lookup(b"a", b"B", b"x"), b"ok")
        self.assertEqual(cache.failures, 1)
        for raw in (b"", bc.HEADER.pack(1, b"B", 1024), bc.HEADER.pack(1, b"Q", 1024)):
            with self.assertRaises(ValueError):
                cache.respond(io.BytesIO(raw), io.BytesIO())
        for raw in (b"", bc.SIZE.pack(10) + b"short", bc.SIZE.pack(2**30)):
            lookup = bc.channel("https://a.test", io.BytesIO(raw), io.BytesIO())
            with self.assertRaises(ValueError):
                lookup(b"L", b"x" * 1024)
