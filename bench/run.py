"""Compare the same in-memory trace loop under Rattle and Rust."""
import argparse
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from model import oracle


def rust_baseline():
    # The two files deliberately use the common syntax subset for executable code.
    def strip(path):
        return "\n".join(line for line in Path(path).read_text().splitlines()
                         if not line.strip().startswith(("#![", "#[unconfined]", "ensures ")))

    source = "mod engine {\n" + strip("engine/src/lib.rt") + "\n}\n"
    source += strip("cli/src/main.rt").replace("fn main() -> u8", "fn run() -> u8")
    source += "\nfn main() { std::process::exit(run() as i32); }\n"
    Path(".work").mkdir(exist_ok=True)
    Path(".work/baseline.rs").write_text(source)
    rustc = os.environ.get("RUSTC", "rustc")
    flags = ["--edition=2021", "-Copt-level=3", "-Ctarget-cpu=x86-64-v3",
             "-Cpanic=abort", "-Clto=fat", "-Ccodegen-units=1"]
    subprocess.run([rustc, *flags, ".work/baseline.rs", "-o", ".work/rust"], check=True)
    return subprocess.check_output([rustc, "-V"], text=True).strip(), flags


def workload(name, n, slots):
    rng = random.Random(723)
    if name == "refresh":
        # Change the source and consume each snapshot through an observable decision.
        actions = []
        for epoch in range(1, n // 3 + 1):
            slot = rng.randrange(slots)
            actions.extend((f"replace {slot}", "snapshot", f"click {epoch} {slot}"))
        return actions
    actions = ["snapshot"]
    epoch = 1
    for i in range(1, n):
        slot = rng.randrange(slots)
        if name == "fresh":
            actions.append(f"click 1 {slot}")
        elif i % 2048 == 0:
            actions.append("snapshot")
            epoch += 1
        else:
            event = rng.randrange(10)
            if event < 3:
                actions.append(f"replace {slot}")
            else:
                actions.append(f"click {epoch - int(event == 3)} {slot}")
    return actions


def measure(binary, data, expected):
    result = subprocess.run([binary], input=data, capture_output=True, check=True)
    if result.stdout != expected:
        raise RuntimeError(f"{binary} differs from oracle")
    return int(re.fullmatch(rb"replay_ns=(\d+)\n", result.stderr)[1])


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=21)
    parser.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument("--out", default=".work/results.json")
    args = parser.parse_args()
    if args.rounds < 2:
        parser.error("use at least two rounds")
    subprocess.run(["./bazelw", "build", "//cli:certus"], check=True)
    version, flags = rust_baseline()
    os.sched_setaffinity(0, {args.cpu})
    binaries = {"Rattle": "bazel-bin/cli/certus", "Rust": ".work/rust"}
    report = {
        "cpu": next(x.split(":")[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines()
                    if x.startswith("model name")),
        "logical_cpu": args.cpu, "rust": version, "flags": flags, "rounds": args.rounds,
        "rattle": subprocess.check_output(["git", "-C", "../rattle", "rev-parse", "HEAD"],
                                          text=True).strip(),
        "workloads": [],
    }
    for name, n, slots in [("fresh", 1000000, 4096), ("mixed", 1000000, 4096),
                           ("mixed", 1000000, 65536), ("refresh", 3 * 32768, 4096)]:
        actions = workload(name, n, slots)
        assert len(actions) == n
        data = (f"{slots} {n}\n" + "\n".join(actions)).encode()
        expected = oracle(slots, n, actions)
        del actions
        samples = {key: [] for key in binaries}
        for pair in range(-1, args.rounds):
            for key in (reversed(binaries) if pair % 2 else binaries):
                ns = measure(binaries[key], data, expected)
                if pair >= 0:
                    samples[key].append(ns)
        medians = {k: statistics.median(v) / n for k, v in samples.items()}
        print(name, slots, medians, "ns/op", flush=True)
        report["workloads"].append(dict(name=name, slots=slots, operations=n,
                                        rejected=expected.count(b"-"), samples_ns=samples,
                                        median_ns_per_op=medians))
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
