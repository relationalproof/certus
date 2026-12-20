"""One offline batch owns the cache, compiler, and all private worker pipes."""
from collections import OrderedDict
from concurrent.futures import Future
from contextlib import contextmanager
import array
import os
from weakref import finalize
import re
import socket
import stat
import struct
import subprocess
from threading import Lock
from urllib.parse import urlsplit

from . import javascript

ENGINE = javascript.ENGINE.with_name("certus_batch")
CAPACITY = 12 * 1024 * 1024
LOCAL_CAPACITY = 1024 * 1024
MIN_SOURCE = 1024
REQUEST = b"\0"
HEADER = struct.Struct("!HcI")
SIZE = struct.Struct("!I")
MAPPED = 1 << 31


def origin_key(label):
    """A caller-supplied partition for trusted jobs, never a navigation URL."""
    if not isinstance(label, str) or not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", label):
        raise ValueError("expected HTTP(S) origin without path, query, or credentials")
    parts = urlsplit(label)
    host = parts.hostname
    if len(host) > 253 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                              for part in host.split(".")):
        raise ValueError("invalid origin hostname")
    default = 443 if parts.scheme == "https" else 80
    port = parts.port if parts.port is not None else default
    if not port:
        raise ValueError("invalid origin port")
    return f"{parts.scheme}://{host}:{port}".encode("ascii")


def compile_source(source):
    # A fresh compiler cannot observe page state. No caller-supplied object
    # or path can become an entry. Fall back to normal source evaluation.
    try:
        proc = subprocess.run([ENGINE, "--compile"], input=source, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, cwd="/", env={}, timeout=1.5)
    except (OSError, subprocess.TimeoutExpired):
        return b""
    if proc.returncode or len(proc.stdout) > javascript.MAX_FRAME:
        return b""
    return proc.stdout


def required_seals():
    import fcntl
    return fcntl.F_SEAL_SEAL | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_WRITE


class SharedObject:
    """Keep the fd alive through eviction until the last sender releases it."""
    def __init__(self, data):
        import fcntl
        fd = os.memfd_create("certus-bytecode", os.MFD_ALLOW_SEALING | os.MFD_CLOEXEC)
        try:
            remaining = memoryview(data)
            while remaining:
                n = os.write(fd, remaining)
                if not n:
                    raise OSError("short memfd write")
                remaining = remaining[n:]
            fcntl.fcntl(fd, fcntl.F_ADD_SEALS, required_seals())
        except BaseException:
            os.close(fd)
            raise
        self._own(fd, len(data))

    @classmethod
    def receive(cls, receiver, size):
        """Adopt exactly one sealed object from the dispatcher's private queue."""
        import fcntl
        fds = array.array("i")
        marker, ancillary, flags, _ = receiver.recvmsg(
            1, socket.CMSG_SPACE(fds.itemsize), socket.MSG_DONTWAIT | socket.MSG_CMSG_CLOEXEC)
        try:
            for level, kind, data in ancillary:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    fds.frombytes(data)
            if (marker != b"J" or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC)
                    or len(ancillary) != 1 or len(fds) != 1):
                raise ValueError("invalid cache descriptor message")
            fd = fds[0]
            seals = required_seals()
            if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals:
                raise ValueError("unsealed cache descriptor")
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_size != size
                    or not 0 < size <= javascript.MAX_FRAME):
                raise ValueError("invalid cache descriptor size")
            blob = cls.__new__(cls)
            blob._own(fd, size)
            fds.pop()
            return blob
        finally:
            for fd in fds:
                os.close(fd)

    def _own(self, fd, size):
        self.fd = fd
        self.size = size
        finalize(self, os.close, fd)

    def __len__(self):
        return self.size


def eligible(action, size):
    return action in (b"B", b"S", b"L") and MIN_SOURCE <= size <= javascript.MAX_SOURCE


def send_object(sender, blob):
    if sender is None or socket.send_fds(sender, [b"J"], [blob.fd]) != 1:
        raise OSError("failed to send cache descriptor")
    return len(blob)


class Cache:
    def __init__(self, capacity=CAPACITY, transport="pipe"):
        if transport not in ("pipe", "memfd", "hybrid"):
            raise ValueError("unknown cache transport")
        if transport != "pipe" and not hasattr(os, "memfd_create"):
            raise ValueError("memfd transport requires Linux with memfd support")
        self.transport = transport
        self.fallbacks = 0
        self.capacity = capacity
        self.lock = Lock()
        self.entries = OrderedDict()
        self.pending = {}
        self.used = self.peak = 0
        self.hits = self.misses = self.waits = self.evictions = self.failures = 0

    def _load(self, origin, action, source):
        blob = compile_source(source)
        if blob and self.transport != "pipe":
            try:
                return SharedObject(blob)
            except OSError:
                # Descriptor or memory pressure must not discard valid code.
                with self.lock:
                    self.fallbacks += 1
        return blob

    def lookup(self, origin, action, source):
        key = origin, action, source
        with self.lock:
            if key in self.entries:
                self.hits += 1
                self.entries.move_to_end(key)
                return self.entries[key]
            pending = self.pending.get(key)
            if pending is None:
                self.misses += 1
                self.pending[key] = future = Future()
            else:
                self.waits += 1
        if pending is not None:
            return pending.result()
        try:
            blob = self._load(origin, action, source)
            with self.lock:
                size = len(origin) + len(action) + len(source) + len(blob)
                if not blob:
                    self.failures += 1
                elif size <= self.capacity:
                    while self.used + size > self.capacity:
                        old, value = self.entries.popitem(last=False)
                        self.used -= sum(map(len, old)) + len(value)
                        self.evictions += 1
                    self.entries[key] = blob
                    self.used += size
                    self.peak = max(self.peak, self.used)
            future.set_result(blob)
            return blob
        except BaseException as error:
            future.set_exception(error)
            raise
        finally:
            with self.lock:
                del self.pending[key]

    def respond(self, reader, writer, sender=None):
        # The dispatcher consumed the NUL prefix. Only source can be sent
        # upstream. The reverse direction carries compiler output or a miss.
        header = reader.read(HEADER.size)
        if len(header) != HEADER.size:
            raise ValueError("incomplete cache request")
        length, action, n = HEADER.unpack(header)
        if not 0 < length <= 280 or not eligible(action, n):
            raise ValueError("invalid cache request")
        origin, source = reader.read(length), reader.read(n)
        if len(origin) != length or len(source) != n:
            raise ValueError("incomplete cache source")
        blob = self.lookup(origin, action, source)
        if isinstance(blob, SharedObject):
            writer.write(SIZE.pack(MAPPED | send_object(sender, blob)))
        else:
            writer.write(SIZE.pack(len(blob)))
            writer.write(blob)
        writer.flush()


def request_object(reader, writer, origin, action, source):
    writer.write(REQUEST + HEADER.pack(len(origin), action, len(source)) + origin)
    writer.write(source)
    writer.flush()
    header = reader.read(SIZE.size)
    if len(header) != SIZE.size:
        raise ValueError("missing cache reply")
    size, = SIZE.unpack(header)
    if size & MAPPED:
        size &= ~MAPPED
        if not 0 < size <= javascript.MAX_FRAME:
            raise ValueError("unexpected mapped cache reply")
        return size
    if size > javascript.MAX_FRAME:
        raise ValueError("invalid cache reply")
    blob = reader.read(size)
    if len(blob) != size:
        raise ValueError("incomplete cache reply")
    return blob


def channel(label, reader, writer, socket_fd=None):
    origin = origin_key(label)

    def lookup(action, source):
        if not eligible(action, len(source)):
            return b""
        blob = request_object(reader, writer, origin, action, source)
        if isinstance(blob, int) and socket_fd is None:
            raise ValueError("unexpected mapped cache reply")
        return blob

    lookup.socket_fd = socket_fd
    return lookup


class LocalCache(Cache):
    """One LRU per Python worker. Only the entries survive a successful job."""
    def __init__(self):
        super().__init__(capacity=LOCAL_CAPACITY, transport="memfd")

    @contextmanager
    def channel(self, label):
        origin = origin_key(label)
        sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
        with sender, receiver:
            def lookup(action, source):
                if not eligible(action, len(source)):
                    return b""
                blob = self.lookup(origin, action, source)
                if isinstance(blob, SharedObject):
                    return send_object(sender, blob)
                return blob

            lookup.socket_fd = receiver.fileno()
            yield lookup


class HybridCache(LocalCache):
    """Fetch local misses from the shared compiler and retain the same sealed file."""
    def __init__(self, reader, writer, receiver):
        super().__init__()
        self.reader = reader
        self.writer = writer
        self.receiver = receiver

    def _load(self, origin, action, source):
        result = request_object(self.reader, self.writer, origin, action, source)
        if isinstance(result, int):
            return SharedObject.receive(self.receiver, result)
        if result:
            self.fallbacks += 1
        return result
