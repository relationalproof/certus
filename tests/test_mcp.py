import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from transport import client, mcp

COMMAND = [Path(__file__).resolve().parents[1] / "certus", "mcp"]


def rpc(method, identifier=None, **params):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if identifier is not None:
        msg["id"] = identifier
    return json.dumps(msg).encode() + b"\n"


INIT = rpc("initialize", 1, protocolVersion="2025-11-25", capabilities={},
           clientInfo={"name": "certus-test", "version": "1"})
READY = rpc("notifications/initialized")


class Protocol(unittest.TestCase):
    def test_process(self):
        data = (INIT + READY + rpc("tools/list", "list")
                + rpc("tools/call", 2, name="certus_fetch", arguments={"url": "http://127.0.0.1"})
                + rpc("ping", 3))
        result = subprocess.run(COMMAND, input=data, capture_output=True, check=True, timeout=10)
        self.assertEqual(result.stderr, b"")
        responses = list(map(json.loads, result.stdout.splitlines()))
        self.assertEqual([r["id"] for r in responses], [1, "list", 2, 3])
        self.assertEqual(responses[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(responses[1]["result"]["tools"][0]["name"], "certus_fetch")
        self.assertTrue(responses[2]["result"]["isError"])
        self.assertEqual(responses[3]["result"], {})

    def test_framing_and_lifecycle(self):
        stream = (b"not JSON\n" + b"!" * 150000 + b"\n" + rpc("tools/list", 0)
                  + rpc("initialize", 1, protocolVersion="unknown")
                  + rpc("tools/list", 2) + READY + rpc("unknown", 3)
                  + rpc("tools/call", 4, name="other", arguments={}) + rpc("ping", 5))
        output = io.BytesIO()
        mcp.serve(io.BytesIO(stream), output)
        results = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([r["error"]["code"] for r in results if "error" in r],
                         [-32700, -32600, -32002, -32002, -32601, -32602])
        self.assertEqual(results[3]["result"]["protocolVersion"], mcp.VERSIONS[0])
        self.assertEqual(results[-1]["result"], {})

    def test_tool_output(self):
        meta = dict(url="https://example.com/", redirects=0, status=200)
        with patch.object(client, "child", return_value=json.dumps(meta).encode() + b"\nabcde"):
            result = mcp.call({"name": "certus_fetch", "arguments": {
                "url": meta["url"], "format": "html", "maxChars": 3}})
        self.assertTrue(result["structuredContent"]["truncated"])
        self.assertEqual(result["structuredContent"]["content"], "abc")
        self.assertIn("truncated", result["content"][0]["text"])

    def test_invalid_arguments(self):
        for extra in [{"format": "ids"}, {"format": "html", "selector": "a"}, {"selector": []},
                      {"attribute": "href"}, {"maxChars": False}, {"headers": {}}, {"url": None}]:
            with self.subTest(extra=extra), self.assertRaises(mcp.RpcError) as error:
                mcp.call({"name": "certus_fetch", "arguments": {"url": "https://example.com", **extra}})
            self.assertEqual(error.exception.code, -32602)


class Limits(unittest.TestCase):
    def test_child_timeout(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("worker", 20)):
            with self.assertRaisesRegex(client.CertusError, "fetch timed out"):
                client.child(["worker"], b"", 20, "fetch")
