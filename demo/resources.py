"""Offline resource demo. Run the production worker with deterministic DNS and socket fixtures."""
import gzip
import io
from ipaddress import ip_address
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import worker

SITE = "https://demo.example/"
PAGE = b"""<main><p id="out">Waiting</p></main>
<script src="/assets/app.js"></script>"""
APP = b"""(async () => {
  const response = await fetch('/api/item');
  if (!response.ok) throw Error('unexpected status');
  const item = await response.json();
  document.querySelector('#out').textContent = item.name + ' ' + item.count;
})();"""
ROUTES = {
    b"/": ("text/html", PAGE),
    b"/assets/app.js": ("text/javascript", APP),
    b"/api/item": ("application/json", b'{"name":"Certus","count":42}'),
}


class FixtureSocket:
    def sendall(self, request):
        method, path, _ = request.split(b" ", 2)
        if method != b"GET" or path not in ROUTES:
            raise worker.FetchError("unexpected fixture request")
        media, raw = ROUTES[path]
        body = gzip.compress(raw)
        headers = (f"HTTP/1.1 200 OK\r\nContent-Type: {media}\r\nContent-Encoding: gzip\r\n"
                   f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n")
        self.response = headers.encode("ascii") + body

    def makefile(self, *_):
        return io.BytesIO(self.response)

    def close(self):
        pass


def fixture_worker():
    def resolve(host, port):
        if host != "demo.example" or port != 443:
            raise worker.FetchError("unexpected fixture origin")
        return [ip_address("93.184.216.34")]

    # Reuse the real policy, HTTP parser, limits and resource loader. No TCP.
    worker.resolve = resolve
    worker.connect = lambda *_: FixtureSocket()
    return worker.main()


def offline():
    from unittest.mock import patch
    from transport import client
    return patch.object(client, "WORKER", Path(__file__).resolve())


def demo():
    from transport.session import Session
    with offline(), Session(js=True, network=True) as session:
        for op in [dict(action="navigate", url=SITE), dict(action="snapshot"),
                   dict(action="runScripts"), dict(action="snapshot")]:
            reply = session.run(op)
            print(json.dumps(reply))
        if reply["markdown"] != "Certus 42\n":
            raise RuntimeError("resource demo output mismatch")


if __name__ == "__main__":
    if sys.argv[1:] in (["session"], ["resource"]):
        sys.exit(fixture_worker())
    demo()
