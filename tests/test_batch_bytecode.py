"""Exercise the internal compiler and the separate offline batch worker."""
import json
import os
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


@unittest.skipUnless(ENGINE.is_file() and hasattr(os, "memfd_create"), "Linux batch worker")
class MappedBytecode(unittest.TestCase):
    def run_worker(self, sealed=True, offset=0, marker=b"J", count=1):
        import fcntl
        import socket
        from contextlib import ExitStack
        from transport.bytecode import SharedObject
        with ExitStack() as stack:
            sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
            stack.callback(sender.close)
            stack.callback(receiver.close)
            fields = []
            for kind, source in [(b"b", javascript.BOOT.read_bytes()), (b"l", b"6 * 7")]:
                obj = subprocess.check_output([ENGINE, "--compile"], input=source)
                if sealed:
                    blob = SharedObject(obj)
                    fd = blob.fd
                    self.assertTrue(fcntl.fcntl(fd, fcntl.F_GET_SEALS) & fcntl.F_SEAL_WRITE)
                    with self.assertRaises(OSError):
                        os.pwrite(fd, b"x", 0)
                    with self.assertRaises(OSError):
                        os.ftruncate(fd, 0)
                else:
                    fd = os.memfd_create("unsealed")
                    stack.callback(os.close, fd)
                    os.write(fd, obj)
                socket.send_fds(sender, [marker], [fd] * count)
                fields.append(frame(b"M", kind + struct.pack("!I", len(obj) + offset)))
            return subprocess.run([ENGINE, "--worker", str(receiver.fileno())], pass_fds=(receiver.fileno(),),
                                  input=b"".join(fields) + frame(b"X"), capture_output=True, timeout=5)

    def test_mapped_code_survives_unmapping(self):
        result = self.run_worker()
        self.assertEqual((result.returncode, result.stdout), (0, frame(b"N") + frame(b"D", b"42")))

    def test_reject_unsealed_wrong_size_and_bad_ancillary_frames(self):
        for args in (dict(sealed=False), dict(offset=1), dict(marker=b"K"), dict(count=2), dict(count=0)):
            with self.subTest(args=args):
                self.assertEqual(self.run_worker(**args).returncode, 2)


PREPARE = ENGINE.parent / "prepare/certus_batch"


@unittest.skipUnless(PREPARE.is_file(), "build //js:prepare/certus_batch")
class PrepareOnly(unittest.TestCase):
    def test_prepare_source_and_object_without_running_either(self):
        script = b"throw Error('must not run')"
        obj = subprocess.check_output([ENGINE, "--compile"], input=script)
        data = (frame(b"B", javascript.BOOT.read_bytes()) + frame(b"S", script)
                + frame(b"s", obj) + frame(b"L", b"6 * 7") + frame(b"X"))
        reply = subprocess.check_output([PREPARE, "--worker"], input=data, timeout=5)
        self.assertEqual(reply, frame(b"N") * 3 + frame(b"D", b"42"))
        regular = subprocess.run([ENGINE, "--worker"], input=data, capture_output=True, timeout=5)
        self.assertNotEqual(regular.returncode, 0)
        self.assertIn(b"must not run", regular.stdout)

    def test_bad_syntax_still_fails(self):
        result = subprocess.run([PREPARE, "--worker"], input=frame(b"S", b"function ("),
                                capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"SyntaxError", result.stdout)
