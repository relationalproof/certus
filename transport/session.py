"""One sequential, in-memory static browsing context per stdio connection."""
import json
import os
import select
import struct
import subprocess
import time
from urllib.parse import urljoin

from . import client

MAX_CHARS = 32000
LINE_LIMIT = 64 * 1024
FIELDS = {"navigate": {"url"}, "snapshot": set(), "query": {"selector"}, "click": {"epoch", "id"}}
JS_FIELDS = {"load": {"html"}, "evaluate": {"source"}, "runScripts": set()}


class Page:
    """Own the framed pipe to the Rattle arena. Any framing failure ends the session."""
    def __init__(self, budget):
        if type(budget) is not int or not 0 <= budget < 2**53:
            raise ValueError("invalid click budget")
        try:
            self.proc = subprocess.Popen([client.HTML, "session", str(budget)],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         bufsize=0, preexec_fn=client.limits)
        except (OSError, subprocess.SubprocessError) as exc:
            raise client.CertusError("could not start session, run ./build.sh first") from exc

    def close(self):
        self.proc.stdin.close()
        self.proc.stdout.close()
        try:
            self.proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def command(self, op, data=b""):
        deadline = time.monotonic() + 10

        def remaining():
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError()
            return left

        try:
            src, dst = self.proc.stdout, self.proc.stdin
            pending = memoryview(op.encode("ascii") + b"\n" + data)
            while pending:
                if not select.select([], [dst], [], remaining())[1]:
                    raise TimeoutError()
                pending = pending[os.write(dst.fileno(), pending[:select.PIPE_BUF]):]
            buf = bytearray()
            size = None
            while size is None or len(buf) < size:
                if not select.select([src], [], [], remaining())[0]:
                    raise TimeoutError()
                chunk = os.read(src.fileno(), 65536)
                if not chunk:
                    raise EOFError()
                buf.extend(chunk)
                if size is None and b"\n" in buf:
                    header, _, buf = buf.partition(b"\n")
                    status, *values = header.decode("ascii").split()
                    epoch, budget, nodes, total, size = map(int, values)
                    if not 0 <= size < client.MAX_RESULT:
                        raise ValueError()
                elif size is None and len(buf) > 256:
                    raise ValueError()
            if len(buf) != size:
                raise ValueError()
        except (OSError, EOFError, ValueError) as exc:
            self.close()
            raise client.CertusError("DOM process unavailable or resource limit reached") from exc
        if status != "ok":
            raise client.CertusError(status)
        return dict(epoch=epoch, budget=budget, nodes=nodes), total, bytes(buf)


class Session:
    def __init__(self, budget=32, js=False, network=False):
        if network and not js:
            raise ValueError("--js-network requires --js")
        self.network = network
        self.js = js
        self.fields = FIELDS | JS_FIELDS if js else FIELDS
        self.page = Page(budget)
        self.runtime = None
        if js:
            from .javascript import Context
            self.runtime = Context(self.page, fresh=js == "fresh", network=network)
            if not self.runtime.fresh:
                self.fields["tick"] = {"ms"}
        self.cookies = []
        self.url = ""
        self.base = ""

    def close(self):
        if self.runtime:
            self.runtime.close()
        self.page.close()
        self.cookies.clear()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def load(self, url, body):
        state, _, base = self.page.command(f"load {len(body)}", body)
        if self.runtime:
            self.runtime.close()
        self.url = url
        self.base = base.decode("utf-8", "replace").strip()
        return {**state, "url": url}

    def navigate(self, url, *, click=False):
        client.validate(url)
        meta, body = client.download(url, self.cookies, self.url,
                                     secure=click and self.url.startswith("https://"))
        cookies = meta.pop("cookies")
        state = self.load(meta["url"], body)
        self.cookies = cookies
        return {**state, **meta}

    def script(self, action, arg):
        result, base = self.runtime.run(action, arg, document=self.url, base=self.base)
        if result["writes"]:
            self.base = base.decode("utf-8", "replace").strip()
        return result

    def run(self, args):
        if not isinstance(args, dict):
            raise ValueError("expected a JSON object")
        op = args.get("action")
        if not isinstance(op, str) or op not in self.fields or set(args) != self.fields[op] | {"action"}:
            raise ValueError("invalid action or arguments, enabled actions are " + ", ".join(self.fields))
        if op == "load":
            if not isinstance(args["html"], str):
                raise ValueError("expected HTML string")
            body = args["html"].encode()
            if len(body) > 4 * 1024 * 1024:
                raise ValueError("HTML exceeds 4 MiB")
            return self.load("about:blank", body)
        if op == "tick":
            ms = args["ms"]
            if type(ms) is not int or not 0 <= ms <= 86400000:
                raise ValueError("expected integer ms between 0 and 86400000")
            return self.script(op, ms)
        if op in ("evaluate", "runScripts"):
            if op == "evaluate" and not isinstance(args["source"], str):
                raise ValueError("expected JavaScript source string")
            return self.script(op, args.get("source"))
        if op == "navigate":
            return self.navigate(args["url"])
        if op == "snapshot":
            state, _, raw = self.page.command("snapshot")
            text = raw.decode("utf-8", "replace")
            return {**state, "url": self.url, "markdown": text[:MAX_CHARS],
                    "truncated": len(text) > MAX_CHARS}
        if op == "query":
            client.check_string("selector", args["selector"], 1024)
            css = args["selector"].encode()
            state, total, raw = self.page.command(f"query {len(css)}", css)
            ids = [i for (i,) in struct.iter_unpack("<Q", raw)]
            return {**state, "ids": ids, "total": total, "truncated": total > len(ids)}
        epoch, node = args["epoch"], args["id"]
        if any(type(n) is not int or not 1 <= n < 2**53 for n in (epoch, node)):
            raise ValueError("expected positive integer epoch and id")
        events = self.runtime is not None and self.runtime.proc is not None
        mode = "event" if events else "click"
        state, handle, raw = self.page.command(f"{mode} {epoch} {node}")
        # Authorization consumes a click even if the external request later fails.
        try:
            if events:
                event = self.script("click", handle)
                # Never navigate using a reference invalidated by a listener.
                if event["defaultPrevented"] or event["writes"] or not raw:
                    return {**event, "url": self.url, "navigated": False}
                raw = raw[1:]
            href = raw.decode("utf-8").strip()
            if any(ord(c) < 32 for c in self.base + href):
                raise ValueError()
            target = urljoin(urljoin(self.url, self.base), href)
            return self.navigate(target, click=True)
        except (ValueError, client.CertusError) as exc:
            detail = str(exc) if isinstance(exc, client.CertusError) else "invalid link"
            raise client.CertusError(f"{detail} (budget={state['budget']})") from exc


def serve(stdin, stdout, budget, js=False, network=False):
    with Session(budget, js=js, network=network) as session:
        while line := stdin.readline(LINE_LIMIT + 1):
            try:
                if len(line) > LINE_LIMIT:
                    while line and not line.endswith(b"\n"):
                        line = stdin.readline(LINE_LIMIT + 1)
                    raise ValueError("request exceeds 64 KiB")
                result = session.run(json.loads(line.decode("utf-8")))
            except (ValueError, RecursionError, client.CertusError) as exc:
                result = {"error": str(exc)}
            stdout.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
            stdout.flush()
