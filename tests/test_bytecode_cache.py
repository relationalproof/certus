"""Cache accounting, isolation, and concurrency independent of timing."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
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


@unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
class DescriptorLifetime(unittest.TestCase):
    @patch.object(bc, "compile_source", return_value=b"data")
    def test_eviction_keeps_inflight_sender_alive_only_until_release(self, compile_source):
        cache = bc.Cache(capacity=7, transport="memfd")
        first = cache.lookup(b"a", b"L", b"x")
        fd = first.fd
        self.assertIs(first, cache.lookup(b"a", b"L", b"x"))
        cache.lookup(b"a", b"L", b"y")
        self.assertEqual((cache.evictions, cache.used), (1, 7))
        self.assertEqual(os.pread(fd, 4, 0), b"data")
        del first
        with self.assertRaises(OSError):
            os.fstat(fd)

    @patch.object(bc, "compile_source", return_value=b"data")
    def test_sealing_failure_uses_pipe_and_closes_fd(self, compile_source):
        with patch("fcntl.fcntl", side_effect=OSError("cannot seal")) as seal:
            cache = bc.Cache(transport="memfd")
            self.assertEqual(cache.lookup(b"a", b"L", b"x"), b"data")
            self.assertEqual(cache.fallbacks, 1)
            with self.assertRaises(OSError):
                os.fstat(seal.call_args.args[0])

    def test_unexpected_or_invalid_size_signals(self):
        for fd, size in [(None, 10), (7, 0), (7, 2**27)]:
            reader = io.BytesIO(bc.SIZE.pack(bc.MAPPED | size))
            lookup = bc.channel("https://a.example", reader, io.BytesIO(), fd)
            with self.assertRaises(ValueError):
                lookup(b"L", bytes(1024))


@unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
class LocalCacheTests(unittest.TestCase):
    def read(self, lookup, action, source):
        import socket
        size = lookup(action, source)
        with socket.socket(fileno=os.dup(lookup.socket_fd)) as receiver:
            receiver.settimeout(1)
            marker, fds, _, _ = socket.recv_fds(receiver, 1, 1)
        self.assertEqual(marker, b"J")
        fd, = fds
        try:
            return os.fstat(fd).st_ino, os.pread(fd, size, 0)
        finally:
            os.close(fd)

    @patch.object(bc, "compile_source", side_effect=lambda source: source[:4])
    def test_reuse_is_local_to_worker_origin_action_and_exact_source(self, compile_source):
        cache = bc.LocalCache()
        other = bc.LocalCache()
        source = b"z" * 1024
        with cache.channel("https://APP.test:443") as lookup:
            first = self.read(lookup, b"L", source)
            self.assertEqual(lookup(b"T", source), b"")
            self.assertEqual(lookup(b"L", source[:-1]), b"")
            self.assertEqual(lookup(b"S", bytes(bc.javascript.MAX_SOURCE + 1)), b"")
        with self.assertRaises(OSError):
            os.fstat(lookup.socket_fd)
        with cache.channel("https://app.test") as lookup:
            self.assertEqual(self.read(lookup, b"L", source), first)
            self.assertNotEqual(self.read(lookup, b"S", source), first)
            self.assertNotEqual(self.read(lookup, b"L", source + b"x"), first)
        with cache.channel("https://different.test") as lookup:
            self.assertNotEqual(self.read(lookup, b"L", source), first)
        with other.channel("https://app.test") as lookup:
            self.assertNotEqual(self.read(lookup, b"L", source), first)
        self.assertEqual((cache.hits, cache.misses, other.misses, compile_source.call_count), (1, 4, 1, 5))

    @patch.object(bc, "compile_source", side_effect=[b"a" * 600000, b"b" * 600000, b""])
    def test_bounded_cache_and_new_queue_after_abandoned_delivery(self, compile_source):
        cache = bc.LocalCache()
        with cache.channel("https://app.test") as lookup:
            self.assertEqual(lookup(b"B", b"a" * 1024), 600000)
        with cache.channel("https://app.test") as lookup:
            self.assertEqual(self.read(lookup, b"L", b"b" * 1024)[1], b"b" * 600000)
            self.assertEqual(lookup(b"L", b"c" * 1024), b"")
        self.assertEqual(cache.capacity, 1024 * 1024)
        self.assertLessEqual(cache.peak, cache.capacity)
        self.assertEqual((cache.evictions, cache.failures, len(cache.entries)), (1, 1, 1))

    @patch.object(bc, "compile_source", return_value=b"serialized")
    def test_local_seal_failure_reuses_bytes(self, compile_source):
        cache = bc.LocalCache()
        with cache.channel("https://app.test") as lookup, patch("fcntl.fcntl", side_effect=OSError()):
            for _ in range(2):
                self.assertEqual(lookup(b"B", b"a" * 1024), b"serialized")
        self.assertEqual((cache.hits, cache.fallbacks, compile_source.call_count), (1, 1, 1))


@unittest.skipUnless(hasattr(os, "memfd_create"), "requires Linux memfd")
class HybridCacheTests(unittest.TestCase):
    def setUp(self):
        import socket
        self.sender, self.receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
        self.addCleanup(self.sender.close)
        self.addCleanup(self.receiver.close)

    def test_descriptor_survives_dispatcher_eviction_and_worker_hits_skip_ipc(self):
        obj = bc.SharedObject(b"compiled")
        identity = os.fstat(obj.fd).st_ino
        bc.send_object(self.sender, obj)
        reader = io.BytesIO(bc.SIZE.pack(bc.MAPPED | len(obj)))
        del obj
        writer = io.BytesIO()
        cache = bc.HybridCache(reader, writer, self.receiver)
        key = (b"https://app.test:443", b"S", b"x" * 1024)
        with patch.object(bc, "compile_source", side_effect=AssertionError("local compile")):
            blob = cache.lookup(*key)
            first = writer.tell()
            self.assertGreater(first, 0)
            self.assertIs(blob, cache.lookup(*key))
            self.assertEqual(writer.tell(), first)
        self.assertEqual(os.fstat(blob.fd).st_ino, identity)
        self.assertFalse(os.get_inheritable(blob.fd))
        self.assertEqual(os.pread(blob.fd, len(blob), 0), b"compiled")
        fd = blob.fd
        del blob
        cache.capacity = cache.used
        reader.write(bc.SIZE.pack(8) + b"fallback")
        reader.seek(bc.SIZE.size)
        self.assertEqual(cache.lookup(key[0], b"L", key[2]), b"fallback")
        self.assertEqual((cache.hits, cache.misses, cache.evictions, cache.fallbacks), (1, 2, 1, 1))
        with self.assertRaises(OSError):
            os.fstat(fd)

    def test_reject_bad_ancillary_messages_and_close_all_received_descriptors(self):
        import socket
        blob = bc.SharedObject(b"test")
        raw = os.memfd_create("unsealed")
        self.addCleanup(os.close, raw)
        os.write(raw, b"test")
        for marker, fds, size in [(b"J", [raw], 4), (b"J", [blob.fd], 3),
                                  (b"K", [blob.fd], 4), (b"JJ", [blob.fd], 4),
                                  (b"J", [], 4), (b"J", [blob.fd] * 2, 4), (b"J", [blob.fd] * 4, 4)]:
            with self.subTest(marker=marker, count=len(fds), size=size):
                before = set(os.listdir("/proc/self/fd"))
                socket.send_fds(self.sender, [marker], fds)
                with self.assertRaises(ValueError):
                    bc.SharedObject.receive(self.receiver, size)
                self.assertEqual(set(os.listdir("/proc/self/fd")), before)
        with self.assertRaises(BlockingIOError):
            bc.SharedObject.receive(self.receiver, 4)

    def test_compile_failure_is_not_cached_and_byte_fallback_is_reused(self):
        raw = bc.SIZE.pack(0) + bc.SIZE.pack(4) + b"data"
        cache = bc.HybridCache(io.BytesIO(raw), io.BytesIO(), self.receiver)
        key = (b"https://app.test:443", b"B", bytes(1024))
        self.assertEqual(cache.lookup(*key), b"")
        for _ in range(2):
            self.assertEqual(cache.lookup(*key), b"data")
        self.assertEqual((cache.failures, cache.fallbacks, cache.hits), (1, 1, 1))
