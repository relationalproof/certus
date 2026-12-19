"""Compare identical QuickJS calls with per-call and per-page workers."""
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
from transport.session import Session

COUNT = 101
OPS = {
    "constant": "6 * 7",
    "query": 'document.querySelectorAll("main a[href]").length',
    "promise": "Promise.resolve(41).then(x => x+1)",
    "edit": """{ const p = document.getElementById("out");
        p.textContent = p.textContent === "old" ? "new" : "old"; p.textContent }""",
}


def summary(times):
    return dict(median_us=median(times)/1000, p95_us=sorted(times)[95]/1000, samples_ns=times)


def run(rows):
    body = '<main><p id="out">old</p>' + '<p><span>some text</span></p>' * rows
    body += '<a href="/doc">Docs</a>' * 16 + '</main>'
    with Session(js="fresh") as fresh, Session(js=True) as page:
        for ctx in (fresh, page):
            info = ctx.run({"action": "load", "html": body})
        result = dict(rows=rows, nodes=info["nodes"], bytes=len(body))
        modes = [("fresh", fresh), ("page", page)]
        samples = {op: {k: [] for k, _ in modes} for op in OPS}
        for i in range(COUNT + 1):
            modes.reverse()
            expected = dict(constant=42, query=16, promise=42, edit="new" if i % 2 == 0 else "old")
            for name, source in OPS.items():
                action = {"action": "evaluate", "source": source}
                for mode, ctx in modes:
                    start = perf_counter_ns()
                    reply = ctx.run(action)
                    elapsed = perf_counter_ns() - start
                    if reply["value"] != expected[name] or reply["writes"] != int(name == "edit"):
                        raise RuntimeError(f"incorrect {name} result in {mode}")
                    if i:
                        samples[name][mode].append(elapsed)
            if not i:
                worker = page.runtime.proc
            if worker is None or page.runtime.proc is not worker or fresh.runtime.proc is not None:
                raise RuntimeError("unexpected worker lifecycle")
        if fresh.run({"action": "snapshot"}) != page.run({"action": "snapshot"}):
            raise RuntimeError("final DOM mismatch")
        for name, measurements in samples.items():
            stats = result[name] = {k: summary(v) for k, v in measurements.items()}
            stats["speedup"] = stats["fresh"]["median_us"] / stats["page"]["median_us"]
            print(info["nodes"], name, "median us", stats["fresh"]["median_us"],
                  stats["page"]["median_us"], "p95 us", stats["page"]["p95_us"],
                  "speedup", round(stats["speedup"], 2))
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".work/event-results.json")
    args = ap.parse_args()
    subprocess.run([ROOT / "build.sh", "--js"], check=True)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  quickjs="2026-06-04", count=COUNT, pages=[run(n) for n in (16, 1024)])
    path = ROOT / args.out
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
