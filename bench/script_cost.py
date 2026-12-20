"""Measure script preparation CPU from a local capture. No network or execution."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import thread_time_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench.script_capture import CACHE, MODES, SITES, digest
from transport import javascript

BINARY = ROOT / "bazel-bin/js/script_cost"
FILES = ("js/script_cost.c", "js/quickjs.BUILD", "MODULE.bazel", "bench/script_capture.py",
         "bench/script_cost.py", "transport/javascript.py", "transport/worker.py",
         "bazel-bin/js/script_cost", "bazel-bin/parse/certus_html", "bazel-bin/gate/certus_policy")


def keys(capture):
    return sorted({key for run in capture["passes"] for page in run["pages"].values()
                   if "error" not in page for mode in MODES for _, key in page[mode]["scripts"]})


def measure(key):
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("invalid script digest")
    source = (CACHE / "sources" / key).read_bytes()
    if not 0 < len(source) <= javascript.MAX_SOURCE or digest(source) != key:
        raise ValueError("invalid script body")
    record = {"source": len(source)}
    try:
        run = subprocess.run([BINARY], input=source, capture_output=True, env={}, cwd="/", timeout=5)
    except subprocess.TimeoutExpired:
        return dict(record, error="timeout")
    if run.returncode:
        error = {3: "compile", 4: "serialize", 5: "load"}.get(run.returncode, "process")
        return dict(record, error=error)
    rows = [list(map(int, line.split())) for line in run.stdout.splitlines()]
    if len(rows) != 10 or len({r[0] for r in rows}) != 1:
        raise ValueError("invalid QuickJS measurements")
    # Avoid the identity shortcut on a hit. Include the cost of hashing the
    # input and checking the full source against a separate stored copy.
    copy = memoryview(source).tobytes()
    repetitions = min(512, max(10, 262144 // len(source)))
    for row in rows:
        start = thread_time_ns()
        for _ in range(repetitions):
            digest(source)
        hashed = thread_time_ns()
        for _ in range(repetitions):
            if copy != source:
                raise ValueError("source changed")
        checked = thread_time_ns()
        row.extend([round((hashed - start) / repetitions), round((checked - hashed) / repetitions)])
    return dict(record, bytecode=rows[0][0], samples=[r[1:] for r in rows])


def main():
    affinity = os.sched_getaffinity(0)
    if len(affinity) != 1:
        raise SystemExit("Pin the measurement to one logical CPU with taskset.")
    capture = json.loads((CACHE / "capture.json").read_bytes())
    if capture["sites"] != digest(SITES.read_bytes()):
        raise ValueError("unexpected site list")
    result = dict(capture, cpu=next(iter(affinity)), linux=platform.release(), python=platform.python_version(),
                  model=next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                             if s.startswith("model name")),
                  revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  runtime={f: digest((ROOT / f).read_bytes()) for f in FILES},
                  costs={key: measure(key) for key in keys(capture)})
    target = CACHE / "samples.json"
    text = json.dumps(result, separators=(",", ":")).replace('},"', '},\n"')
    target.write_text(text + "\n")
    print(len(result["costs"]), "unique scripts measured in", target)


if __name__ == "__main__":
    main()
