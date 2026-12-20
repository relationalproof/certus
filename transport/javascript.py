"""Page-scoped QuickJS transactions over a restricted DOM protocol."""
import json
import os
import re
import select
import socket
import struct
import subprocess
import time
from urllib.parse import urljoin

from . import client

ENGINE = client.ROOT / "bazel-bin/js/certus_js"
BOOT = client.ROOT / "js/dom.js"
NETWORK_BOOT = client.ROOT / "js/network.js"
MAX_SOURCE = 256 * 1024
MAX_FRAME = 1024 * 1024
ARITY = {"create": 1, "create-text": 1, "tag": 1, "children": 1, "child-tree": 1, "first-element": 1, "next-element": 1,
         "connected": 1, "lookup": 1, "lookup-text": 1, "parent": 1, "text": 1, "attr": 2, "set-text": 2, "set-attr": 3, "remove-attr": 2}


class Resources:
    """One transaction's request budget. Origin is set by the host, never by JS."""
    def __init__(self, document, base, worker):
        self.worker = worker
        self.document = document
        self.base = base
        self.count = 0
        self.spent = 0

    def resolve(self, ref):
        if not self.document.startswith(("http://", "https://")):
            raise client.CertusError("resources require a navigated document")
        try:
            if not isinstance(ref, str) or len(ref) > 8192 or len(self.base) > 8192:
                raise ValueError()
            if any(ord(c) < 32 or c == "\\" for c in ref + self.base):
                raise ValueError()
            url = urljoin(urljoin(self.document, self.base), ref)
            client.check_string("url", url, 8192)
        except ValueError as exc:
            raise client.CertusError("invalid resource URL") from exc
        return url

    def get(self, ref, kind):
        if self.count >= 8 or self.spent >= 20:
            raise client.CertusError("resource budget exceeded")
        self.count += 1
        url = self.resolve(ref)
        start = time.monotonic()
        try:
            return self.worker.get(self.document, url, kind, min(10, 20 - self.spent))
        finally:
            self.spent += time.monotonic() - start


class Bridge:
    def __init__(self, page, resources=None):
        self.page = page
        self.resources = resources
        self.calls = 0

    def call(self, request):
        self.calls += 1
        if self.calls > 128:
            raise client.CertusError("DOM call limit exceeded")
        if not isinstance(request, list) or not request or not isinstance(request[0], str):
            raise client.CertusError("invalid DOM operation")
        op, *args = request
        if op == "build" and len(args) == 1:
            return self.build(args[0])

        if op in ("resolve-url", "fetch") and self.resources and len(args) == 1:
            try:
                if op == "resolve-url":
                    return {"url": self.resources.resolve(args[0])}
                meta, body = self.resources.get(args[0], "fetch")
                return {**meta, "body": body.decode()}
            except client.CertusError as exc:
                return {"error": str(exc)}
        if op in ("append-many", "edit-many"):
            if op == "edit-many":
                if len(args) < 3 or type(args[1]) is not int or not 1 <= args[1] <= len(args) - 2:
                    raise client.CertusError("invalid removal count")
                handles = [args[0], *args[2:]]
            else:
                handles = args
            if not 2 <= len(handles) <= 33 or any(type(n) is not int or not 1 <= n <= 1048576 for n in handles):
                raise client.CertusError("invalid edit group")
            self.page.command(" ".join([op, *map(str, args)]))
            return None
        if op in ("append", "replace", "insert", "remove"):
            if len(args) != (3 if op == "insert" else 2) or any(type(n) is not int or not 1 <= n <= 1048576 for n in args):
                raise client.CertusError("invalid element handles")
            self.page.command(" ".join([op, *map(str, args)]))
            return None
        if len(args) != ARITY.get(op) or not all(isinstance(s, str) for s in args[1:]):
            raise client.CertusError("invalid DOM arguments")
        if op == "create-text":
            if not isinstance(args[0], str):
                raise client.CertusError("invalid DOM value")
            value = args[0].encode()
            if len(value) > 65536 or b"\0" in value:
                raise client.CertusError("invalid DOM value")
            _, handle, _ = self.page.command(f"create-text {len(value)}", value)
            return handle
        if op == "create":
            if not isinstance(args[0], str) or not re.fullmatch("[a-z][a-z0-9-]{0,127}", args[0]):
                raise client.CertusError("invalid element name")
            _, handle, _ = self.page.command(f"create {args[0]}")
            return handle
        if op in ("lookup", "lookup-text"):
            client.check_string("selector", args[0], 1024)
            css = args[0].encode()
            _, _, raw = self.page.command(f"{op} {len(css)}", css)
            if op == "lookup-text":
                return self.lookup_text(raw)
            return [x for x, in struct.iter_unpack("<Q", raw)]
        handle = args[0]
        if type(handle) is not int or not 1 <= handle <= 1048576:
            raise client.CertusError("invalid element handle")
        key = args[1] if op in ("attr", "set-attr", "remove-attr") else "-"
        if not re.fullmatch(r"[a-zA-Z0-9_:.-]{1,128}", key):
            raise client.CertusError("unsupported attribute name")
        value = args[-1].encode() if op in ("set-attr", "set-text") else b""
        if len(value) > 65536 or b"\0" in value:
            raise client.CertusError("invalid DOM value")
        _, present, raw = self.page.command(f"{op} {handle} {key} {len(value)}", value)
        if op == "child-tree":
            return self.child_tree(handle, present, raw)
        if op == "children":
            return list(struct.iter_unpack("<QB", raw))
        if op == "connected":
            return bool(present)
        if op in ("parent", "first-element", "next-element"):
            return present
        if op == "attr" and not present:
            return None
        return raw.decode()

    @staticmethod
    def child_tree(root, complete, raw):
        """Validate the whole snapshot before JavaScript installs any links."""
        invalid = "invalid child tree reply"
        seen = {root}
        rows = []
        if complete == 0:
            if len(raw) % 9 or len(raw) > 9216:
                raise client.CertusError(invalid)
            for handle, text in struct.iter_unpack("<QB", raw):
                if not 1 <= handle <= 1048576 or handle in seen or text > 1:
                    raise client.CertusError(invalid)
                seen.add(handle)
                rows.append((handle, text))
            return [False, rows]
        if complete != 1:
            raise client.CertusError(invalid)
        offset = 0
        ancestors = [0]
        while offset < len(raw):
            if len(rows) >= 64 or offset + 24 > len(raw):
                raise client.CertusError(invalid)
            handle, parent, length = struct.unpack_from("<QQQ", raw, offset)
            offset += 24
            if (not 1 <= handle <= 1048576 or handle in seen or length > 128
                    or offset + length > len(raw)):
                raise client.CertusError(invalid)
            seen.add(handle)
            while ancestors and ancestors[-1] != parent:
                ancestors.pop()
            if not ancestors:
                raise client.CertusError(invalid)
            tag = raw[offset:offset + length]
            if not tag.isascii():
                raise client.CertusError(invalid)
            offset += length
            rows.append((handle, parent, tag.decode("ascii")))
            if tag:
                ancestors.append(len(rows))
        return [True, rows]

    @staticmethod
    def lookup_text(raw):
        """A handle vector followed by either zero or one UTF-8 value per match."""
        offset = 0

        def number(limit):
            nonlocal offset
            if offset + 8 > len(raw):
                raise client.CertusError("truncated lookup reply")
            value, = struct.unpack_from("<Q", raw, offset)
            offset += 8
            if value > limit:
                raise client.CertusError("oversized lookup reply")
            return value

        count = number(1024)
        handles = [number(1048576) for _ in range(count)]
        if 0 in handles:
            raise client.CertusError("invalid lookup handle")
        if offset == len(raw):
            return handles, []
        if not 2 <= count <= 16:
            raise client.CertusError("invalid lookup group")
        values = []
        for _ in handles:
            size = number(1024)
            end = offset + size
            if end > len(raw):
                raise client.CertusError("truncated lookup text")
            values.append(raw[offset:end].decode())
            offset = end
        if offset != len(raw):
            raise client.CertusError("trailing lookup data")
        return handles, values

    @staticmethod
    def construction_steps(commands):
        """Expand short text leaves in allocation order, with no nested groups."""
        created = 0
        for command in commands:
            if not isinstance(command, list) or not command:
                raise client.CertusError("invalid construction step")
            if command[0] != "leaves":
                yield command
                if command[0] in ("create", "create-text"):
                    created += 1
                continue
            if len(command) != 2 or not isinstance(command[1], list) or not 1 <= len(command[1]) <= 4:
                raise client.CertusError("invalid leaf group")
            for leaf in command[1]:
                if not isinstance(leaf, list) or len(leaf) != 3:
                    raise client.CertusError("invalid leaf")
                name, text, parent = leaf
                if not isinstance(text, str) or len(text) > 512:
                    raise client.CertusError("invalid leaf text")
                if parent is not None and (type(parent) is not int or parent < -created):
                    raise client.CertusError("invalid leaf parent")
                yield ["create", name]
                yield ["create-text", text]
                yield ["append", -created - 1, -created - 2]
                if parent is not None:
                    yield ["append", parent, -created - 1]
                created += 2

    def build(self, commands):
        """Send a bounded construction batch as one length-delimited page command."""
        if not isinstance(commands, list) or not 1 <= len(commands) <= 8:
            raise client.CertusError("invalid DOM batch")
        payload = bytearray()
        steps = []
        created = 0
        attached = set()
        for command in self.construction_steps(commands):
            op, *args = command
            if op in ("create", "create-text") and len(args) == 1:
                value = args[0]
                if not isinstance(value, str) or len(value) > 4096 or "\0" in value:
                    raise client.CertusError("invalid DOM value")
                if op == "create" and not re.fullmatch("[a-z][a-z0-9-]{0,127}", value):
                    raise client.CertusError("invalid element name")
                raw = value.encode()
                steps.extend(("e" if op == "create" else "t", str(len(raw))))
                payload.extend(raw)
                created += 1
            elif op == "append" and len(args) == 2:
                parent, child = args
                if (type(parent) is not int or type(child) is not int or
                        not -created <= child < 0 or child in attached or
                        not -created <= parent <= 1048576 or parent == 0):
                    raise client.CertusError("invalid construction reference")
                steps.extend(("local" if parent < 0 else "existing", str(abs(parent)), str(-child)))
                attached.add(child)
            else:
                raise client.CertusError("invalid construction step")
        header = " ".join(["build", str(len(payload)), *steps])
        _, _, result = self.page.command(header, bytes(payload))
        if len(result) != created * 8:
            raise client.CertusError("invalid construction reply")
        return [handle for handle, in struct.iter_unpack("<Q", result)]

    def scripts(self):
        scripts, deferred = [], []
        for handle in self.call(["lookup", "script"]):
            kind = self.call(["attr", handle, "type"]) or ""
            if kind.strip().lower() not in ("", "text/javascript", "application/javascript"):
                continue
            src = self.call(["attr", handle, "src"])
            if src is None:
                scripts.append((b"S", self.call(["text", handle]).encode()))
            elif self.resources:
                if not src.strip() or self.call(["attr", handle, "integrity"]) is not None:
                    raise client.CertusError("empty src or unsupported script integrity")
                late = self.call(["attr", handle, "defer"]) is not None
                (deferred if late else scripts).append((b"U", src.strip()))
        return scripts + deferred


class Context:
    """The worker owns one JS heap. Only successful transactions may reuse it."""
    def __init__(self, page, fresh=False, network=False):
        self.page = page
        self.batch_cache = None
        self.fresh = fresh
        self.network = client.ResourceWorker() if network else None
        self.proc = None
        self.sock = None

    def start(self):
        command = [ENGINE]
        pass_fds = ()
        if self.batch_cache is not None:
            command = [ENGINE.with_name("certus_batch"), "--worker"]
            fd = self.batch_cache.socket_fd
            if fd is not None:
                command.append(str(fd))
                pass_fds = (fd,)
        if not command[0].is_file():
            raise client.CertusError("missing QuickJS worker, run ./build.sh --js first")
        sock, child = socket.socketpair()
        try:
            with child:
                self.proc = subprocess.Popen(command, stdin=child, stdout=child, pass_fds=pass_fds,
                                             stderr=subprocess.DEVNULL, env={}, cwd="/")
        except Exception:
            sock.close()
            raise
        self.sock = sock

    def close(self, *, discard=False):
        if self.network:
            self.network.close()
        if self.proc is None:
            return
        proc, sock = self.proc, self.sock
        self.proc = self.sock = None
        try:
            if not discard:
                sock.settimeout(0.25)
                sock.sendall(struct.pack("!cI", b"X", 0))
                if hasattr(os, "pidfd_open"):
                    fd = os.pidfd_open(proc.pid)
                    try:
                        if select.select([fd], [], [], 0.25)[0]:
                            proc.wait()
                    finally:
                        os.close(fd)
                else:
                    proc.wait(timeout=0.25)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            sock.close()
            if proc.poll() is None:
                proc.kill()
            proc.wait()

    def exchange(self, bridge, frames):
        deadline = time.monotonic() + 2

        def remaining():
            left = deadline + (bridge.resources.spent if bridge.resources else 0) - time.monotonic()
            if left <= 0:
                raise TimeoutError()
            return left

        def receive(n):
            data = bytearray()
            while len(data) < n:
                self.sock.settimeout(remaining())
                chunk = self.sock.recv(n - len(data))
                if not chunk:
                    raise client.CertusError("QuickJS stopped before returning a result")
                data.extend(chunk)
            return bytes(data)

        def send(kind, data):
            if len(data) > MAX_FRAME:
                raise client.CertusError("oversized JavaScript frame")
            self.sock.settimeout(remaining())
            self.sock.sendall(struct.pack("!cI", kind, len(data)) + data)

        if self.proc is None:
            self.start()
            if self.network:
                frames.insert(0, (b"A", NETWORK_BOOT.read_bytes() + b"\n" + BOOT.read_bytes()))
            else:
                frames.insert(0, (b"B", BOOT.read_bytes()))
        source_bytes = 0
        for index, (action, payload) in enumerate(frames):
            if action == b"U":
                _, payload = bridge.resources.get(payload, "script")
                action = b"S"
            if action in (b"S", b"L"):
                source_bytes += len(payload)
                if source_bytes > MAX_SOURCE:
                    raise client.CertusError("JavaScript source exceeds 256 KiB")
            # Always enforce the original source budget before a cache lookup.
            if self.batch_cache is not None:
                obj = self.batch_cache(action, payload)
                if isinstance(obj, int):
                    # The dispatcher sent this object directly to QuickJS.
                    action, payload = b"M", struct.pack("!cI", action.lower(), obj)
                elif obj:
                    action, payload = action.lower(), obj
            send(action, payload)
            last = index == len(frames) - 1
            while True:
                kind, n = struct.unpack("!cI", receive(5))
                if n > MAX_FRAME:
                    raise client.CertusError("invalid QuickJS message")
                raw = receive(n)
                if kind == b"N" and not last:
                    break
                if kind == b"Q":
                    value = bridge.call(json.loads(raw))
                    send(b"R", json.dumps(value, ensure_ascii=False).encode())
                elif kind == b"E":
                    raise client.CertusError(raw.decode("utf-8", "replace"))
                elif kind == b"D" and last:
                    result = json.loads(raw)
                    json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                    return {"value": result}
                elif kind == b"P" and last:
                    return {"value": None, "promisePending": True}
                else:
                    raise client.CertusError("invalid QuickJS response")

    def run(self, action, arg=None, *, document="", base=""):
        bridge = Bridge(self.page, Resources(document, base, self.network) if self.network else None)
        self.page.command("begin")
        count = 0
        try:
            if action in ("tick", "click"):
                frames = [(b"T" if action == "tick" else b"C", struct.pack("!I", arg))]
            elif action == "runScripts":
                frames = bridge.scripts()
                count = len(frames)
                frames.append((b"L", b""))
            else:
                count = 1
                frames = [(b"L", arg.encode())]
            response = self.exchange(bridge, frames)
            if self.fresh:
                self.close()
        except Exception as exc:
            # QuickJS has no heap rollback. Never retain globals, closures, or
            # queued jobs that could refer to a transaction we just discarded.
            self.close(discard=True)
            self.page.command("abort")
            if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
                msg = "JavaScript timed out"
            elif isinstance(exc, client.CertusError):
                msg = str(exc)
            else:
                msg = "invalid JavaScript data or runtime failure"
            raise client.CertusError(msg + " (JS context reset)") from exc
        try:
            state, writes, base = self.page.command("commit")
        except Exception:
            self.close(discard=True)
            raise
        if action == "tick":
            response = {"timers": response["value"]}
        elif action == "click":
            response = {"defaultPrevented": response["value"]}
        if bridge.resources:
            response["resources"] = bridge.resources.count
        return {**state, "writes": writes, "scripts": count, **response}, base
