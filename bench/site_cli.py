"""Cross-check the timed adapter against the real batch CLI, including line limits."""
from collections import Counter
import json
from pathlib import Path
import socket
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench.site_cache import MODES, ROOT, batch, digest, encode, inputs, require, sandbox, site_worker


def check(raw, expected, oversized, names):
    lines = raw.splitlines()
    require(len(lines) == len(names), "missing CLI replies")
    counts = Counter()
    for i, (name, line) in enumerate(zip(names, lines), 1):
        reply = json.loads(line)
        require(reply.pop("line") == i, "incorrect line number")
        kind, key = expected[name][:2]
        if name in oversized:
            require(reply == {"error": "job exceeds 1 MiB"}, "unexpected size rejection")
            counts["oversized"] += 1
        elif kind == "ok":
            results = json.dumps(reply["results"], separators=(",", ":"), allow_nan=False).encode()
            require(set(reply) == {"results"} and digest(results) == key, "different CLI results")
            counts["ok"] += 1
        else:
            require(set(reply) == {"error"} and digest(reply["error"].encode()) == key, "different CLI error")
            counts["failed"] += 1
    return counts


def cross_check():
    require(ROOT == Path("/app") and socket.if_nameindex() == [(1, "lo")], "sandbox required")
    data = json.load(sys.stdin)
    jobs = inputs()[0]["pages"][0]
    names = list(jobs) * 2
    summary = {}
    for mode in MODES:
        args = ["/usr/bin/python3", "/app/certus", "batch", "--js", "--workers", "1"]
        if mode != "source":
            args.extend(["--bytecode-cache", mode])
        lines = []
        for name, item in jobs.items():
            job = dict(html=site_worker.document(name, item["sha256"]), steps=site_worker.STEPS)
            if mode != "source":
                job["origin"] = item["origin"]
            line = encode(job) + b"\n"
            require((len(line) > batch.LIMIT) == (name in data["oversized"]), "line limit mismatch")
            lines.append(line)
        run = subprocess.run(args, input=b"".join(lines) * 2, stdout=subprocess.PIPE, timeout=180)
        require(run.returncode == 1, "expected partial failure")
        summary[mode] = check(run.stdout, data["expected"], data["oversized"], names)
    print(json.dumps(summary))


def run():
    data = json.loads((ROOT / ".work/site-cache.json").read_bytes())
    require(data["trials"][0]["mode"] == "source", "missing baseline")
    baseline = dict(expected=data["trials"][0]["passes"][0]["replies"], oversized=data["host"]["oversized"])
    for name, key in data["hashes"].items():
        require(digest((ROOT / name).read_bytes()) == key, "build or input changed")
    command = sandbox()
    command = command[:command.index("--chdir")]
    for name in ("certus", "bench/site_cli.py"):
        command.extend(["--ro-bind", ROOT / name, "/app/" + name])
    command.extend(["--chdir", "/app", "/usr/bin/python3", "-I", "/app/bench/site_cli.py", "--inside"])
    result = subprocess.check_output(command, input=encode(baseline))
    print(json.dumps(dict(cli=digest((ROOT / "certus").read_bytes()), baseline=digest(encode(baseline)),
                          counts=json.loads(result))))


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        cross_check()
    else:
        run()
