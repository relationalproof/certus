"""One public HTTP(S) GET chain per process. No automatic redirects or proxies."""
import http.client
from http.cookiejar import Cookie, CookieJar, DefaultCookiePolicy
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import Request
import zlib

GATE = Path(__file__).resolve().parents[1] / "bazel-bin/gate/certus_policy"
LIMIT = 4 * 1024 * 1024
SCRIPT_LIMIT = 256 * 1024
FETCH_LIMIT = 128 * 1024
JS_TYPES = {"text/javascript", "application/javascript", "application/ecmascript", "text/ecmascript"}
ACCEPT = {"document": "text/html, application/xhtml+xml",
          "script": "text/javascript, application/javascript",
          "fetch": "application/json, text/plain, text/html"}
REDIRECTS = {301, 302, 303, 307, 308}
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class FetchError(Exception):
    pass


class HostOnly(DefaultCookiePolicy):
    def set_ok(self, cookie, request):
        if (cookie.domain_specified or cookie.port_specified or cookie.version != 0
                or cookie.value is None or not cookie.name.isascii() or not cookie.value.isascii()
                or not cookie.name.isprintable() or not cookie.value.isprintable()
                or len(cookie.name) + len(cookie.value) + len(cookie.path) > 4096):
            return False
        if cookie.name.startswith(("__Secure-", "__Host-")) and not cookie.secure:
            return False
        if cookie.name.startswith("__Host-") and (not cookie.path_specified or cookie.path != "/"):
            return False
        return super().set_ok(cookie, request)


class Cookies:
    """Host-only HTTPS cookies. Serialize only plain fields across the worker boundary."""
    def __init__(self, rows, previous_url):
        self.origin = urlsplit(previous_url).netloc if previous_url.startswith("https://") else ""
        self.jars = {}
        for host, name, value, path, expires in rows:
            self.jar(host).set_cookie(Cookie(0, name, value, None, False, host, False, False,
                                             path, True, True, expires, True, None, None, {}))

    def jar(self, host):
        if host not in self.jars:
            self.jars[host] = CookieJar(HostOnly())
        return self.jars[host]

    def prepare(self, url, headers):
        request = Request(url)
        if request.type == "https" and request.host == self.origin:
            self.jar(request.host).add_cookie_header(request)
            value = request.get_header("Cookie")
            if value and len(value) > 8192:
                raise FetchError("session Cookie header exceeds 8 KiB")
            if value:
                headers["Cookie"] = value
        return request

    def receive(self, request, response):
        # A redirect can reuse cookies set on that origin, never another host's.
        self.origin = request.host if request.type == "https" and not request.host.startswith("[") else ""
        if self.origin:
            self.jar(self.origin).extract_cookies(response, request)
            if sum(len(jar) for jar in self.jars.values()) > 64:
                raise FetchError("session cookie limit exceeded")

    def export(self):
        return [[host, c.name, c.value, c.path, c.expires]
                for host, jar in self.jars.items() for c in jar if not c.is_expired()]


def validate_chars(url):
    if not url or len(url) > 8192 or "\\" in url or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise FetchError("invalid URL characters or length")


def normalize(url):
    validate_chars(url)
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise FetchError("expected an absolute HTTP or HTTPS URL")
        if "@" in parsed.netloc or "%" in parsed.netloc or parsed.netloc.endswith(":"):
            raise FetchError("credentials, scoped or malformed hosts are not allowed")
        tls = parsed.scheme == "https"
        port = parsed.port if parsed.port is not None else (443 if tls else 80)
        if port != (443 if tls else 80):
            raise FetchError("only HTTP 80 and HTTPS 443 are allowed")
        host = parsed.hostname.encode("idna").decode("ascii").lower().removesuffix(".")
        if ":" in host:
            host = str(ipaddress.IPv6Address(host))
            authority = f"[{host}]"
        else:
            if (len(host) > 253 or "." not in host or host.endswith((".localhost", ".local", ".internal"))
                    or not all(LABEL.fullmatch(part) for part in host.split("."))):
                raise FetchError("invalid or local hostname")
            authority = host
        # Use the same authority for name resolution, TLS and Host. Reject any
        # extra characters a permissive URL splitter might otherwise discard.
        if "[" in parsed.netloc or "]" in parsed.netloc:
            if not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", parsed.netloc):
                raise FetchError("invalid IPv6 authority")
        safe = "/%:@!$&'()*+,;=-._~"
        path = quote(parsed.path or "/", safe=safe)
        query = quote(parsed.query, safe=safe + "?")
        normalized = urlunsplit((parsed.scheme, authority, path, query, ""))
        return normalized, host, port, tls, authority, path + ("?" + query if query else "")
    except (ValueError, UnicodeError) as exc:
        raise FetchError("malformed URL") from exc


def resolve(host, port):
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        # Do not expand unqualified search suffixes.
        entries = socket.getaddrinfo(host + ".", port, type=socket.SOCK_STREAM,
                                     proto=socket.IPPROTO_TCP)
        ips = list(dict.fromkeys(ipaddress.ip_address(row[4][0]) for row in entries))
    else:
        ips = [literal]
    if len(ips) > 64 or any(getattr(ip, "scope_id", None) for ip in ips):
        raise FetchError("unsupported DNS response")
    return ips


def authorize(tls, port, secure, hops, ips):
    fields = [2 if tls else 1, port, int(secure), hops]
    for ip in ips:
        fields.extend((ip.version, int(ip) if ip.version == 4 else int(ip) >> 96))
    try:
        gate = subprocess.run([GATE], input=" ".join(map(str, fields)).encode("ascii"),
                              capture_output=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FetchError("network policy unavailable") from exc
    if gate.returncode or gate.stdout != b"allow\n":
        raise FetchError("network policy denied destination or redirect")


def connect(host, port, tls, ips):
    # Numeric socket addresses only. No HTTP-library DNS lookup after approval.
    context = ssl.create_default_context() if tls else None
    for ip in sorted(ips, key=lambda x: x.version):
        sock = socket.socket(socket.AF_INET if ip.version == 4 else socket.AF_INET6)
        try:
            sock.settimeout(4)
            sock.connect((str(ip), port))
            sock.settimeout(8)
            if context:
                sock = context.wrap_socket(sock, server_hostname=host)
            return sock
        except ssl.SSLError:
            sock.close()
            raise FetchError("TLS validation or handshake failed") from None
        except OSError:
            sock.close()
    raise FetchError("could not connect to an approved address")


def read_body(response, kind):
    media = response.headers.get_content_type()
    if kind == "document" and media not in {"text/html", "application/xhtml+xml"}:
        raise FetchError("expected HTML or XHTML")
    if kind == "script" and (media not in JS_TYPES or len(response.headers.get_all("Content-Type", [])) != 1):
        raise FetchError("expected JavaScript MIME type")
    if kind == "fetch" and response.status not in (204, 205) and not (
            media in {"application/json", "text/plain", "text/html"} or media.endswith("+json")):
        raise FetchError("unsupported fetch MIME type")
    limit = {"document": LIMIT, "script": SCRIPT_LIMIT, "fetch": FETCH_LIMIT}[kind]
    if response.length is not None and response.length > limit:
        raise FetchError("response exceeds size limit")
    data = response.read(limit + 1)
    if len(data) > limit:
        raise FetchError("response exceeds size limit")
    if response.length:
        raise FetchError("incomplete body")
    encoding = response.getheader("Content-Encoding", "identity").lower().strip()
    if encoding == "gzip":
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        data = decoder.decompress(data, limit + 1)
        if len(data) > limit or not decoder.eof or decoder.unused_data:
            raise FetchError("invalid or oversized gzip body")
    elif encoding != "identity":
        raise FetchError("unsupported content encoding")
    charset = response.headers.get_content_charset("utf-8")
    if charset.lower() not in ("utf8", "utf-8", "us-ascii"):
        raise FetchError("expected UTF-8 content")
    data.decode("utf-8-sig")
    return data.removeprefix(b"\xef\xbb\xbf")


def request(host, port, tls, ips, authority, path, cookies=None, kind="document"):
    conn = http.client.HTTPConnection(host, port)
    conn.auto_open = False
    conn.sock = connect(host, port, tls, ips)
    try:
        headers = {
            "Host": authority, "Connection": "close", "User-Agent": "Certus/0.1",
            "Accept": ACCEPT[kind], "Accept-Encoding": "gzip",
        }
        if cookies is not None:
            req = cookies.prepare(("https://" if tls else "http://") + authority + path, headers)
        conn.request("GET", path, headers=headers)
        with conn.getresponse() as response:
            if cookies is not None:
                cookies.receive(req, response)
            if response.status in REDIRECTS:
                locations = response.headers.get_all("Location", [])
                if len(locations) != 1:
                    raise FetchError("expected exactly one redirect location")
                return response.status, locations[0], None, None
            if kind != "fetch" and not 200 <= response.status < 300:
                raise FetchError(f"HTTP status {response.status}")
            return response.status, None, read_body(response, kind), response.headers.get_content_type()
    finally:
        conn.close()


def fetch(url, cookies=None, secure=False, *, kind="document", document=None):
    # Only the session supplies the document URL. Check normalized origins on
    # every hop before DNS, and never attach the navigation cookie jar.
    if kind != "document":
        if kind not in ("script", "fetch") or not document or cookies is not None:
            raise FetchError("invalid resource request")
        origin = normalize(document)[1:4]
    seen = set()
    while True:
        current, host, port, tls, authority, path = normalize(url)
        if kind != "document" and (host, port, tls) != origin:
            raise FetchError("cross-origin resource denied")
        if current in seen:
            raise FetchError("redirect loop")
        # These two conditions can be rejected before asking the resolver.
        # The gate independently enforces both on every actual connection.
        if len(seen) > 5 or (secure and not tls):
            raise FetchError("network policy denied redirect")
        ips = resolve(host, port)
        authorize(tls, port, secure, len(seen), ips)
        status, location, data, media = request(host, port, tls, ips, authority, path, cookies, kind)
        if location is None:
            meta = {"url": current, "status": status, "redirects": len(seen)}
            if kind != "document":
                meta["media"] = media
            return meta, data
        validate_chars(location)
        seen.add(current)
        secure = secure or tls
        url = urljoin(current, location)


def serve_resources():
    document = None
    while line := sys.stdin.buffer.readline(262145):
        if len(line) > 262144 or not line.endswith(b"\n"):
            return 2
        message = json.loads(line)
        if document is None:
            document = message["document"]
        if message["document"] != document or message["kind"] not in ("script", "fetch"):
            return 2
        try:
            meta, body = fetch(message["url"], kind=message["kind"], document=document)
        except FetchError as exc:
            meta, body = {"error": str(exc)}, b""
        except (OSError, http.client.HTTPException, ValueError, zlib.error):
            meta, body = {"error": "resource request or decoding failed"}, b""
        payload = json.dumps(meta).encode() + b"\n" + body
        sys.stdout.buffer.write(len(payload).to_bytes(4, "big") + payload)
        sys.stdout.buffer.flush()
    return 0


def main():
    try:
        if sys.argv[1:] == ["resource"]:
            return serve_resources()
        elif sys.argv[1:] == ["session"]:
            message = json.loads(sys.stdin.buffer.read(1048577))
            cookies = Cookies(message["cookies"], message["previous"])
            metadata, body = fetch(message["url"], cookies, message["secure"])
            metadata["cookies"] = cookies.export()
        else:
            raw = sys.stdin.buffer.read(32769)
            metadata, body = fetch(raw.decode("utf-8"))
        sys.stdout.buffer.write(json.dumps(metadata).encode() + b"\n" + body)
    except FetchError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, http.client.HTTPException, ValueError, zlib.error):
        print("invalid URL, DNS failure, timeout or malformed HTTP response", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
