"""Process boundary shared by the command line and MCP server."""
import json
import os
from pathlib import Path
import resource
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "bazel-bin/parse/certus_html"
REPLAY = ROOT / "bazel-bin/cli/certus"
GATE = ROOT / "bazel-bin/gate/certus_policy"
WORKER = ROOT / "transport/worker.py"
MAX_RESULT = 8 * 1024 * 1024


class CertusError(Exception):
    pass


def limits():
    # Child processes are started from a single-threaded parent. Preserve
    # stricter inherited limits, and bound both file writes and address space.
    for kind, bound in [(resource.RLIMIT_AS, 512 * 1024 * 1024),
                        (resource.RLIMIT_FSIZE, MAX_RESULT), (resource.RLIMIT_CORE, 0)]:
        soft, hard = resource.getrlimit(kind)
        target = min(n for n in (soft, hard, bound) if n != resource.RLIM_INFINITY)
        resource.setrlimit(kind, (target, target))


def child(command, data, timeout, stage, *, in_memory=False):
    try:
        with (os.fdopen(os.memfd_create("certus-session"), "w+b")
              if in_memory else tempfile.TemporaryFile()) as output:
            proc = subprocess.run(command, input=data, stdout=output, stderr=subprocess.PIPE,
                                  timeout=timeout, preexec_fn=limits)
            if proc.returncode:
                if stage == "fetch" and proc.returncode == 1:
                    raise CertusError(proc.stderr[:256].decode("utf-8", "replace").strip() or "fetch failed")
                if stage == "extract" and proc.returncode == 2:
                    raise CertusError("invalid or unsupported selector")
                raise CertusError(f"{stage} failed or exceeded resource limits")
            if output.tell() >= MAX_RESULT:
                raise CertusError("output limit reached")
            output.seek(0)
            return output.read()
    except subprocess.TimeoutExpired as exc:
        raise CertusError(f"{stage} timed out") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise CertusError(f"could not start {stage}, run ./build.sh first") from exc


def check_string(key, value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value
            or (not value.isprintable() and key != "selector")):
        raise ValueError(f"invalid {key}")
    value.encode("utf-8")


def validate(url, format="text", selector=None, attribute=None):
    if format not in ("text", "markdown", "html", "ids", "attribute"):
        raise ValueError("unsupported format")
    for key, value, limit in (("url", url, 8192), ("selector", selector, 1024),
                              ("attribute", attribute, 256)):
        if value is None and key != "url":
            continue
        check_string(key, value, limit)
    if format == "html" and selector is not None:
        raise ValueError("raw HTML cannot be combined with a selector")
    if format in ("ids", "attribute") and not selector:
        raise ValueError("this format requires a selector")
    if (format == "attribute") != (attribute is not None):
        raise ValueError("attribute names require the attribute format and vice versa")


def extract(body, format, selector, attribute):
    if format == "html":
        return body
    if format == "attribute":
        args = ["matches-attr", selector, attribute]
    elif format == "ids":
        args = ["query-all", selector]
    elif selector is not None:
        args = ["matches-" + format, selector]
    else:
        args = [format]
    return child([HTML, *args], body, 10, "extract")


def download(url, cookies=None, previous="", secure=False):
    if not GATE.is_file() or not HTML.is_file():
        raise CertusError("missing Certus binaries, run ./build.sh first")
    command = [sys.executable, "-I", WORKER]
    data = url.encode()
    if cookies is not None:
        command.append("session")
        data = json.dumps(dict(url=url, cookies=cookies, previous=previous, secure=secure)).encode()
    return unpack(child(command, data, 20, "fetch", in_memory=cookies is not None))


class ResourceWorker:
    """Reuse the interpreter for one page, never a connection or DNS decision."""
    def __init__(self):
        self.proc = None
        self.sock = None

    def close(self):
        if self.proc is not None:
            self.sock.close()
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait()
            self.sock = self.proc = None

    def start(self):
        sock, child_sock = socket.socketpair()
        try:
            with child_sock:
                self.proc = subprocess.Popen([sys.executable, "-I", WORKER, "resource"],
                                             stdin=child_sock, stdout=child_sock,
                                             stderr=subprocess.DEVNULL, preexec_fn=limits)
        except Exception:
            sock.close()
            raise
        self.sock = sock

    def get(self, document, url, kind, timeout):
        deadline = time.monotonic() + timeout

        def remaining():
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError()
            return left

        def receive(n):
            raw = bytearray()
            while len(raw) < n:
                self.sock.settimeout(remaining())
                part = self.sock.recv(n - len(raw))
                if not part:
                    raise EOFError()
                raw.extend(part)
            return bytes(raw)

        data = json.dumps(dict(document=document, url=url, kind=kind)).encode() + b"\n"
        if len(data) > 262144:
            raise CertusError("resource request too large")
        try:
            if self.proc is None:
                self.start()
            self.sock.settimeout(remaining())
            self.sock.sendall(data)
            size = int.from_bytes(receive(4), "big")
            if size > 512 * 1024:
                raise ValueError()
            meta, body = unpack(receive(size))
        except (OSError, EOFError, ValueError, CertusError, subprocess.SubprocessError) as exc:
            self.close()
            msg = "resource timed out" if isinstance(exc, TimeoutError) else "resource worker unavailable"
            raise CertusError(msg) from exc
        if "error" in meta:
            raise CertusError(meta["error"])
        return meta, body


def unpack(payload):
    header, sep, body = payload.partition(b"\n")
    if not sep:
        raise CertusError("invalid worker response")
    return json.loads(header), body


def fetch(url, format="text", selector=None, attribute=None):
    validate(url, format, selector, attribute)
    metadata, body = download(url)
    data = extract(body, format, selector, attribute)
    return {**metadata, "format": format, "content": data.decode("utf-8", "replace")}
