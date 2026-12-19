"""Compare JS-only, fixture-backed HTTP and optional live HTTPS separately."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.resources import APP, SITE, offline
from transport.session import Session


def measure(session, op, count, requests, verify):
    times = []
    for _ in range(count):
        start = perf_counter_ns()
        result = session.run(op)
        elapsed = perf_counter_ns() - start
        if result["writes"] != 1 or result["resources"] != requests or not verify(result):
            raise RuntimeError("unexpected DOM update or resource count")
        times.append(elapsed)
    return {"median_ms": median(times) / 1e6, "samples_ns": times}


def local():
    with offline(), Session(js=True, network=True) as session:
        session.navigate(SITE)
        session.run({"action": "evaluate", "source": "void 0"})
        scenarios = [
            ("local", 0, {"action": "evaluate", "source": "document.querySelector('#out').textContent='Certus 42'"}),
            ("fetch", 1, {"action": "evaluate", "source": APP.decode()}),
            ("script_and_fetch", 2, {"action": "runScripts"}),
        ]
        report = {}
        for name, requests, op in scenarios:
            def verify(result):
                return session.run({"action": "snapshot"})["markdown"] == "Certus 42\n"
            report[name] = measure(session, op, 21, requests, verify)
        return report


def live():
    ops = [json.loads(line) for line in (ROOT/"demo/fetch.jsonl").read_text().splitlines()]
    with Session(js=True, network=True) as session:
        session.run(ops[0])
        session.run({"action": "evaluate", "source": "void 0"})

        def verify(result):
            value = result["value"]
            return (value["status"] == 200 and value["heading"].startswith("six ")
                    and session.run(ops[2])["value"] == value["heading"])

        return measure(session, ops[1], 3, 1, verify)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".work/resource-results.json")
    parser.add_argument("--live", action="store_true", help="also visit PyPI and fetch the six JSON three times")
    args = parser.parse_args()
    subprocess.run([ROOT/"build.sh", "--js"], check=True)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(), offline=local())
    if args.live:
        report["pypi"] = live()
    path = ROOT / args.out
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    for key, stats in report["offline"].items():
        print(key, stats["median_ms"], "ms")
    if args.live:
        print("PyPI", report["pypi"]["median_ms"], "ms")


if __name__ == "__main__":
    main()
