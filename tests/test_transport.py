"""Offline tests. Use the real Rattle gate and a deterministic HTTP peer."""
import gzip
import io
from ipaddress import ip_address, ip_network
from pathlib import Path
import socket
import ssl
import subprocess
import unittest
from unittest.mock import Mock, patch

from transport import client, worker

PUBLIC = ip_address("93.184.216.34")
PRIVATE = ip_address("10.0.0.1")
ROOT = Path(__file__).resolve().parents[1]
V4 = """0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16
172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.31.196.0/24 192.52.193.0/24
192.88.99.0/24 192.168.0.0/16 192.175.48.0/24 198.18.0.0/15 198.51.100.0/24
203.0.113.0/24 224.0.0.0/4 240.0.0.0/4 168.63.129.16/32"""
V6 = """2001::/23 2001:db8::/32 2002::/16 2620:4f::/32 3fff::/20"""


class Policy(unittest.TestCase):
    def test_boundaries(self):
        count = 0
        for group in (V4, V6):
            excluded = list(map(ip_network, group.split()))
            ranges = excluded + ([ip_network("2000::/3")] if group == V6 else [])
            for net in ranges:
                for addr in (net.network_address, net.broadcast_address):
                    for delta in (-1, 0, 1):
                        try:
                            ip = addr + delta
                        except ValueError:
                            continue
                        ok = (ip.version == 4 or ip in ip_network("2000::/3")) and not any(
                            ip in block for block in excluded)
                        with self.subTest(ip=ip):
                            if ok:
                                worker.authorize(True, 443, False, 0, [ip])
                            else:
                                with self.assertRaises(worker.FetchError):
                                    worker.authorize(True, 443, False, 0, [ip])
                        count += 1
        self.assertGreater(count, 130)

    def test_chain(self):
        worker.authorize(False, 80, False, 0, [PUBLIC])
        worker.authorize(True, 443, True, 5, [PUBLIC, ip_address("2606:4700:4700::1111")])
        for args in [(False, 80, True, 1, [PUBLIC]), (True, 80, False, 0, [PUBLIC]),
                     (True, 443, False, 6, [PUBLIC]), (True, 443, True, 4, []),
                     (False, 80, False, 0, [PUBLIC, PRIVATE]),
                     (True, 443, False, 0, [ip_address("::ffff:127.0.0.1")])]:
            with self.assertRaises(worker.FetchError):
                worker.authorize(*args)

    def test_gate_failure_is_closed(self):
        for data in [b"allow", b"allow\nmore", b"", b"deny\n"]:
            with patch.object(worker.subprocess, "run", return_value=Mock(stdout=data, returncode=0)):
                with self.assertRaises(worker.FetchError):
                    worker.authorize(True, 443, False, 0, [PUBLIC])
        for fields in [b"2 443 0 0 4", b"bad", b"1 80 2 0 4 1", b"9 443 0 0 4 1234567890"]:
            result = subprocess.run([worker.GATE], input=fields, capture_output=True)
            self.assertNotEqual(result.stdout, b"allow\n")


def peer(body=b"", status=200, headers=b""):
    wire = (f"HTTP/1.1 {status} status\r\nContent-Length: {len(body)}\r\n".encode() +
            headers + b"Connection: close\r\n\r\n" + body)
    sock = Mock()
    sock.makefile.return_value = io.BytesIO(wire)
    return sock


def redirect(location):
    return peer(status=302, headers=b"Location: " + location + b"\r\n")


class Transport(unittest.TestCase):
    def test_malformed_urls(self):
        for url in ["file:///etc/passwd", "ftp://site.example", "http://user:pass@site.example/",
                    "https://site.example:80", "http://localhost", "http://[::1]x/",
                    "https://test.example/%00\n", "https://host.example\\x", "http://site.example:0",
                    "https://[fe80::1%25eth0]/"]:
            with self.subTest(url=url), self.assertRaises(worker.FetchError):
                worker.normalize(url)

    def test_mixed_answers_and_redirect_recheck(self):
        with patch.object(worker, "resolve", side_effect=[[PUBLIC], [PUBLIC, PRIVATE]]) as dns, \
             patch.object(worker, "connect", return_value=redirect(b"//other.example/new")) as connect:
            with self.assertRaisesRegex(worker.FetchError, "denied"):
                worker.fetch("https://site.example/")
            self.assertEqual(dns.call_count, 2)
            connect.assert_called_once_with("site.example", 443, True, [PUBLIC])

    def test_downgrade_and_loop(self):
        for location, message in [(b"http://site.example/", "denied"), (b"/#x", "loop"),
                                  (b"file:///tmp/a", "HTTP"), (b"https://x:y@other.example", "credentials")]:
            with patch.object(worker, "resolve", return_value=[PUBLIC]), \
                 patch.object(worker, "connect", return_value=redirect(location)) as connect:
                with self.assertRaisesRegex(worker.FetchError, message):
                    worker.fetch("https://site.example/")
                self.assertEqual(connect.call_count, 1)

    def test_max_redirects(self):
        chain = [redirect(f"/{i}".encode()) for i in range(1, 7)]
        with patch.object(worker, "resolve", return_value=[PUBLIC]) as dns, \
             patch.object(worker, "connect", side_effect=chain) as connect:
            with self.assertRaisesRegex(worker.FetchError, "denied"):
                worker.fetch("https://site.example/")
            self.assertEqual(connect.call_count, 6)
            self.assertEqual(dns.call_count, 6)

    def test_pinned_tls(self):
        ctx = Mock()
        with patch.object(socket, "socket") as socket_cls, \
             patch.object(socket, "getaddrinfo", side_effect=AssertionError("second DNS lookup")), \
             patch.object(ssl, "create_default_context", return_value=ctx):
            worker.connect("site.example", 443, True, [PUBLIC])
            sock = socket_cls.return_value
            sock.connect.assert_called_once_with((str(PUBLIC), 443))
            ctx.wrap_socket.assert_called_once_with(sock, server_hostname="site.example")
            ctx.wrap_socket.side_effect = ssl.SSLCertVerificationError()
            with self.assertRaisesRegex(worker.FetchError, "TLS"):
                worker.connect("site.example", 443, True, [PUBLIC])

    def test_body_limits_and_type(self):
        for wire in [peer(b"{}", headers=b"Content-Type: application/json\r\n"),
                     peer(b"z"*260, headers=b"Content-Type: text/html\r\n"),
                     peer(gzip.compress(b"z"*260), headers=b"Content-Type: text/html\r\nContent-Encoding: gzip\r\n"),
                     peer(status=404), peer(status=302)]:
            with patch.object(worker, "LIMIT", 128), patch.object(worker, "connect", return_value=wire), \
                 patch.object(worker, "resolve", return_value=[PUBLIC]), self.assertRaises(worker.FetchError):
                worker.fetch("https://site.example/")

    def test_relative_redirect_and_compressed_html(self):
        html = b'<main><a href="/x">One</a> <a href="/y">Two</a></main>'
        final = peer(gzip.compress(html), headers=b"Content-Type: text/html; charset=UTF-8\r\nContent-Encoding: gzip\r\n")
        with patch.object(worker, "resolve", return_value=[PUBLIC]), \
             patch.object(worker, "connect", side_effect=[redirect(b"../doc?q=1#x"), final]):
            meta, body = worker.fetch("https://site.example/start/here")
        self.assertEqual(meta, dict(url="https://site.example/doc?q=1", status=200, redirects=1))
        self.assertEqual(body, html)
        request = final.sendall.call_args.args[0]
        self.assertIn(b"GET /doc?q=1 HTTP/1.1\r\n", request)
        self.assertIn(b"Host: site.example\r\n", request)
        self.assertEqual(client.extract(body, "text", "a", None), b"One\nTwo\n")
        self.assertEqual(client.extract(body, "markdown", "main a", None), b"[One](/x)\n[Two](/y)\n")
        self.assertEqual(client.extract(body, "attribute", "a", "href"), b"/x\n/y\n")
        self.assertEqual(client.extract(body, "ids", "a", None), b"2\n5\n")
        self.assertEqual(client.extract(body, "text", "main *", None), b"One\nTwo\n")
        self.assertEqual(client.extract(body, "text", "nav", None), b"")

    def test_cli(self):
        for url in ["http://127.0.0.1", "https://[::1]", "file:///etc/passwd"]:
            result = subprocess.run([ROOT / "certus", "fetch", url], capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (1, b""))
        result = subprocess.check_output([ROOT / "certus", "html", "text"], input=b"<p>Hi</p>")
        self.assertEqual(result, b"Hi\n")
        self.assertEqual(subprocess.check_output([ROOT / "certus", "replay"], input=b"1 1 snapshot click 1 0",
                                                 stderr=subprocess.PIPE), b"++\nepoch=1 budget=0\n")
