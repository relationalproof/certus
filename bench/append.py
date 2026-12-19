"""Pair the two verified arena implementations on the same CPU."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SIZES = (64, 128, 256, 512, 1024)
ROUNDS = 21


def sample(binary, size, operation):
    ns = int(subprocess.check_output([binary, "bench-" + operation, str(size)], timeout=10))
    if ns <= 0:
        raise ValueError("invalid duration")
    return ns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument("--operation", choices=["append", "reorder"], default="append")
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    binaries = {"before": args.before.resolve(), "after": ROOT / "bazel-bin/parse/certus_html"}
    hashes = {name: sha256(path.read_bytes()).hexdigest() for name, path in binaries.items()}
    if hashes["before"] == hashes["after"]:
        parser.error("supply two distinct builds")
    report = dict(utc=datetime.now(timezone.utc).isoformat(), cpu=args.cpu, linux=platform.release(),
                  model=next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                             if line.startswith("model name")),
                  operation=args.operation, sha256=hashes, rounds=ROUNDS, warmups=1, cases=[])
    for size in SIZES:
        samples = []
        for i in range(ROUNDS + 1):
            order = ["before", "after"] if i % 2 else ["after", "before"]
            pair = {name: sample(binaries[name], size, args.operation) for name in order}
            if i:
                samples.append(pair)
        report["cases"].append(dict(rows=size, samples_ns=samples))
        a, b = (median(pair[name] for pair in samples) for name in binaries)
        print(f"{size:4} rows   {a / 1000:9.2f} -> {b / 1000:8.2f} us   {a/b:6.2f}x")
    dest = ROOT / ".work" / (args.operation + ".json")
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
