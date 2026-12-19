"""Measure process overhead separately from a complete, uncached CLI invocation."""
import argparse
from datetime import datetime, timezone
from ipaddress import ip_address
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport.worker import authorize


def sample(count, operation):
    samples = []
    for _ in range(count):
        start = perf_counter_ns()
        operation()
        samples.append(perf_counter_ns() - start)
    return {"samples_ns": samples, "median_ms": median(samples) / 1e6}


def download(url):
    result = subprocess.check_output([ROOT / "certus", "fetch", url, "--markdown", "--json"],
                                     timeout=35)
    data = json.loads(result)
    if data["status"] != 200 or not data["content"]:
        raise ValueError("expected a nonempty HTML page")
    return (len(data["content"].encode()), data["redirects"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="make three public GETs per sample site")
    ap.add_argument("--out", default=".work/network-results.json")
    args = ap.parse_args()
    subprocess.run([ROOT / "build.sh"], check=True)
    addresses = [ip_address(s) for s in ("93.184.216.34", "2606:4700:4700::1111")]
    report = {"utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
              "gate": sample(51, lambda: authorize(True, 443, True, 2, addresses))}
    print("Gate including process and IPC", report["gate"]["median_ms"], "ms")
    if args.live:
        report["live"] = {}
        for url in ("https://example.com/", "https://www.python.org/", "https://rust-lang.org/"):
            observations = []
            timing = sample(3, lambda: observations.append(download(url)))
            timing["bytes_and_redirects"] = observations
            report["live"][url] = timing
            print(url, timing["median_ms"], "ms", observations)
    path = ROOT / args.out
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
