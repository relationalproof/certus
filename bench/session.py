"""Compare the same static HTML results with a fresh parser and a resident DOM."""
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
from transport import client
from transport.session import Session

CSS = "main a[href]"
COUNT = 101


def fixture(rows):
    blocks = []
    for i in range(rows):
        link = f'<a href="/{i}">Docs</a>' if i % (rows // 16) == 0 else ""
        blocks.append(f'<p class="story" data-row="{i}"><span>Item {i}</span>{link}</p>')
    return ("<main>" + "".join(blocks) + "</main>").encode()


def measure(fresh, resident):
    samples = {"fresh": [], "resident": []}
    operations = [("fresh", fresh), ("resident", resident)]
    expected = fresh()
    if not expected or resident() != expected:
        raise RuntimeError("warm-up output mismatch")
    for _ in range(COUNT):
        operations.reverse()
        for name, operation in operations:
            start = perf_counter_ns()
            result = operation()
            samples[name].append(perf_counter_ns() - start)
            if result != expected:
                raise RuntimeError("output mismatch")
    report = {k: dict(median_us=median(v) / 1000, p95_us=sorted(v)[95] / 1000, samples_ns=v)
              for k, v in samples.items()}
    report["speedup"] = median(samples["fresh"]) / median(samples["resident"])
    return report


def run(rows):
    body = fixture(rows)
    with Session() as context:
        state, _, _ = context.page.command(f"load {len(body)}", body)

        def fresh_snapshot():
            return subprocess.check_output([client.HTML, "markdown"], input=body).decode()

        def snapshot():
            return context.run({"action": "snapshot"})["markdown"]

        def fresh_query():
            ids = subprocess.check_output([client.HTML, "query-all", CSS], input=body)
            return list(map(int, ids.splitlines()))

        def query():
            return context.run({"action": "query", "selector": CSS})["ids"]

        result = dict(rows=rows, bytes=len(body), nodes=state["nodes"])
        for name, cold, warm in [("snapshot", fresh_snapshot, snapshot), ("query", fresh_query, query)]:
            metrics = result[name] = measure(cold, warm)
            print(state["nodes"], name, "median us", metrics["fresh"]["median_us"],
                  metrics["resident"]["median_us"], "speedup", round(metrics["speedup"], 2))
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".work/session-results.json")
    args = parser.parse_args()
    subprocess.run([ROOT / "build.sh"], check=True)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  count=COUNT, css=CSS, pages=[run(n) for n in [16, 256, 1024]])
    path = ROOT / args.out
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
