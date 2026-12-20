"""Run one isolated offline lane across the frozen holdout and script captures."""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench import script_reuse, site_worker
from bench.script_capture import SITES, digest, sites
from bench.script_reuse import require
from bench.site_worker import encode
from transport import batch, bytecode

MODES = ("source", "memfd", "local", "hybrid")
ORDERS = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
WORKLOADS = ("pages", "network", "adjacent", "inline")
FILES = ("bench/holdout.json", "bench/holdout-results.json", "bench/script-reuse.json",
         "bench/site_cache.py", "bench/site_worker.py", "bench/script_capture.py",
         "bench/script_reuse.py", "bench/script_cost.py", "js/dom.js",
         "bazel-bin/parse/certus_html", "bazel-bin/js/certus_js",
         "bazel-bin/js/certus_batch", "bazel-bin/js/prepare/certus_batch")


def inputs():
    holdout = json.loads((ROOT / "bench/holdout-results.json").read_bytes())
    require(holdout["sites_sha256"] == digest(SITES.read_bytes()), "different holdout")
    require(list(holdout["pages"]) == [name for name, _ in sites()], "incorrect holdout order")
    pages = {}
    for name, page in holdout["pages"].items():
        if "error" not in page:
            pages[name] = dict(site=name, sha256=page["sha256"], origin="https://" + page["final_host"])
    capture = json.loads((ROOT / "bench/script-reuse.json").read_bytes())
    script_reuse.validate(capture)
    plans = {"pages": [pages, pages]}
    for track in ("inline", "network"):
        visits = []
        for run in capture["passes"]:
            jobs = {}
            for name, page in run["pages"].items():
                if "error" in page or not page[track]["scripts"]:
                    continue
                key = page["origin"]
                jobs[name] = dict(origin=f"https://{key[:32]}.{key[32:]}",
                                  scripts=[key for _, key in page[track]["scripts"]])
            visits.append(jobs)
        plans[track] = visits
    plans["adjacent"] = plans["network"]
    return plans, capture["costs"]


def check_bodies(plans, costs):
    oversized = []
    for name, job in plans["pages"][0].items():
        html = site_worker.document(name, job["sha256"])
        line = encode(dict(html=html, steps=site_worker.STEPS, origin=job["origin"])) + b"\n"
        if len(line) > batch.LIMIT:
            oversized.append(name)
    for key, row in costs.items():
        require(len(site_worker.script(key)) == row["source"], "script length mismatch")
    return oversized


def schedule(visits, adjacent):
    if adjacent:
        for name, _ in sites():
            for i, jobs in enumerate(visits):
                if name in jobs:
                    yield i, name, jobs[name]
    else:
        for i, jobs in enumerate(visits):
            for name, job in jobs.items():
                yield i, name, job


class Lane(batch.Worker):
    def start(self):
        self.command[2] = ROOT / "bench/site_worker.py"
        super().start()


def cpu_ns():
    t = os.times()
    return round((t.user + t.system + t.children_user + t.children_system) * 1e9)


def measure(workload, mode, visits):
    requests = [(i, name, encode({k: v for k, v in job.items() if mode != "source" or k != "origin"}) + b"\n")
                for i, name, job in schedule(visits, workload == "adjacent")]
    passes = [dict(worker=Counter(), shared=Counter(), ns=[], replies={}) for _ in visits]
    stats = Counter()
    cpu = cpu_ns()
    start = perf_counter_ns()
    cache = None
    if mode == "local":
        cache = "local"
    elif mode != "source":
        cache = bytecode.Cache(transport=mode)
        site_worker.observe(cache, stats)
    lane = Lane(True, cache)
    try:
        for i, name, line in requests:
            row = passes[i]
            stats.clear()
            t = perf_counter_ns()
            reply = lane.request(line)
            row["ns"].append(perf_counter_ns() - t)
            if "error" in reply:
                result = json.loads(reply["error"])
                require(result[0] != "ok", "unexpected worker failure")
            else:
                result = reply["results"]
                require(result[0] == "ok", "unexpected worker success")
            row["worker"].update(result.pop(2))
            row["shared"].update(stats)
            row["replies"][name] = result
    finally:
        lane.close()
    return dict(workload=workload, mode=mode, wall=perf_counter_ns() - start, cpu=cpu_ns() - cpu,
                passes=passes)


def sandbox():
    cmd = ["bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--new-session",
           "--die-with-parent", "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr",
           "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
           "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--clearenv", "--setenv", "PATH", "/usr/bin"]
    for name in (*FILES, "transport", ".work/holdout", ".work/script-reuse/sources"):
        cmd.extend(["--ro-bind", (ROOT / name).resolve(strict=True), "/app/" + name])
    return cmd + ["--chdir", "/app", "/usr/bin/python3", "-I", "/app/bench/site_cache.py", "--inside"]


def trials():
    for order in ORDERS:
        for workload in WORKLOADS:
            for index in order:
                yield workload, MODES[index]


def inside(offset):
    require(ROOT == Path("/app") and socket.if_nameindex() == [(1, "lo")], "sandbox required")
    plans, costs = inputs()
    print(json.dumps(dict(oversized=check_bodies(plans, costs), python=platform.python_version(),
                          cpus=sorted(os.sched_getaffinity(0)))), flush=True)
    for workload, mode in list(trials())[offset:]:
        print(json.dumps(measure(workload, mode, plans[workload])), flush=True)


def run(path):
    files = (*FILES, *(str(f.relative_to(ROOT)) for f in sorted((ROOT / "transport").glob("*.py"))))
    hashes = {name: digest((ROOT / name).read_bytes()) for name in files}
    data = (json.loads(path.read_bytes()) if path.exists() else
            dict(start=datetime.now(timezone.utc).isoformat(), hashes=hashes, trials=[]))
    require(hashes == data["hashes"], "cannot resume with different inputs or binaries")
    done = len(data["trials"])
    with subprocess.Popen([*sandbox(), str(done)], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL) as proc:
        info = json.loads(proc.stdout.readline())
        require(data.setdefault("host", info) == info, "different replay environment")
        for line in proc.stdout:
            row = json.loads(line)
            data["trials"].append(row)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(encode(data) + b"\n")
            tmp.replace(path)
            print(len(data["trials"]), row["workload"], row["mode"], round(row["wall"] / 1e9, 2),
                  [dict(Counter(r[0] for r in p["replies"].values())) for p in row["passes"]], flush=True)
        require(proc.wait() == 0 and len(data["trials"]) == len(list(trials())), "incomplete replay")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        inside(int(sys.argv[2]))
    elif len(sys.argv) == 1:
        run(ROOT / ".work/site-cache.json")
    else:
        raise SystemExit("usage: python3 bench/site_cache.py")
