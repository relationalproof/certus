"""Exercise the internal compiler and the separate offline batch worker."""
import json
import struct
import subprocess
import unittest

from transport import javascript

ENGINE = javascript.ENGINE.with_name("certus_batch")


def frame(kind, data=b""):
    return struct.pack("!cI", kind, len(data)) + data


@unittest.skipUnless(ENGINE.is_file(), "run ./build.sh --js")
class BatchBytecode(unittest.TestCase):
    def compile(self, source):
        return subprocess.run([ENGINE, "--compile"], input=source, capture_output=True, timeout=5)

    def test_compile_only_and_source_bounds(self):
        self.assertTrue(self.compile(b"throw Error('no execution')").stdout)
        self.assertTrue(self.compile(b"0".ljust(javascript.MAX_SOURCE)).stdout)
        for source in (b"function (", b"", bytes(javascript.MAX_SOURCE + 1)):
            result = self.compile(source)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_fresh_heaps_and_source_only_public_protocol(self):
        boot = self.compile(javascript.BOOT.read_bytes()).stdout
        script = self.compile(b"globalThis.seen = (globalThis.seen || 0) + 1").stdout
        data = frame(b"b", boot) + frame(b"s", script) + frame(b"l", script) + frame(b"X")
        for _ in range(2):
            result = subprocess.run([ENGINE, "--worker"], input=data, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, frame(b"N") * 2 + frame(b"D", json.dumps(2).encode()))
        public = subprocess.run([javascript.ENGINE], input=data, capture_output=True, timeout=5)
        self.assertEqual((public.returncode, public.stdout), (2, b""))
