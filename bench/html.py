"""Time parsing and two separate operations on a prebuilt static tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "example": "https://example.com/",
    "rust": "https://rust-lang.org/",
    "python": "https://www.python.org/",
    "docs": "https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html",
    "hn": "https://news.ycombinator.com/",
}
CERTUS = "bazel-bin/parse/certus_html"
BASELINE = ".work/html-target/release/certus-compare"
FLAGS = "-Ctarget-cpu=x86-64-v3"


def build():
    subprocess.run(["./bazelw", "build", "//parse:certus_html"], check=True)
    env = dict(os.environ, CARGO_TARGET_DIR=str(ROOT / ".work/html-target"), RUSTFLAGS=FLAGS)
    subprocess.run(["cargo", "build", "--locked", "--release", "--manifest-path",
                    "bench/parser/Cargo.toml"], env=env, check=True)


def page(name, url, offline):
    path = Path(".work/pages") / f"{name}.html"
    if not path.is_file():
        if offline:
            raise FileNotFoundError(path)
        path.parent.mkdir(exist_ok=True, parents=True)
        data = subprocess.check_output(["curl", "--proto", "=https", "-fsSL", "--retry", "2",
                                        "--max-time", "25", "--max-filesize", "4194304", url])
        if b"<html" not in data.lower():
            raise ValueError(f"Expected HTML from {url}")
        path.write_bytes(data)
    return path.read_bytes()


def compare(data):
    dump = subprocess.check_output([CERTUS, "dump"], input=data)
    if dump != subprocess.check_output([BASELINE, "dump"], input=data):
        raise ValueError("Rattle and Rust disagree on node spans or parents")
    # Map arena IDs to element-only preorder IDs before comparing with RcDom.
    ids, elements = {0: 0}, []
    for index, row in enumerate(dump.splitlines(), 1):
        parent, kind, lo, hi = row.split()
        p, lo, hi = int(parent), int(lo), int(hi)
        if p not in ids or not 0 <= lo < hi <= len(data):
            raise ValueError(f"Invalid arena record {row!r}")
        if kind in (b"E", b"B", b"D", b"H"):
            tag = {b"B": b"tbody", b"D": b"body", b"H": b"head"}.get(kind, data[lo:hi].lower())
            elements.append((ids[p], tag))
            ids[index] = len(elements)
    output = subprocess.check_output([BASELINE, "reference"], input=data)
    reference = [(int(p), tag.lower()) for p, tag in
                 (row.split(b" ", 1) for row in output.splitlines())]
    if len(reference) < 3:
        raise ValueError("Reference DOM missing document elements")
    links = subprocess.check_output([CERTUS, "query-all", "a[href]"], input=data)
    markdown = subprocess.check_output([CERTUS, "markdown"], input=data)
    return dict(links=len(links.splitlines()), markdown_bytes=len(markdown), nodes=dump.count(b"\n"), elements=len(elements),
                reference_elements=len(reference), same_element_tree=elements == reference)


def time_batch(key, data, count):
    modes = {"rattle": "bench", "query": "bench-query", "markdown": "bench-markdown"}
    cmd = [CERTUS, modes[key]] if key in modes else [BASELINE, key]
    return int(subprocess.check_output([*cmd, str(count)], input=data))


def measure(data, rounds):
    keys = ["rattle", "rust", "html5ever", "query", "markdown"]
    counts, samples = {}, {key: [] for key in keys}
    for key in keys:
        probe = max(1, 262144 // len(data))
        ns = time_batch(key, data, probe)
        counts[key] = min(100000, max(1, round(20_000_000 * probe / max(ns, 1))))
    for i in range(rounds):
        offset = i % len(keys)
        for key in keys[offset:] + keys[:offset]:
            samples[key].append(time_batch(key, data, counts[key]))
    medians = {k: statistics.median(samples[k]) / counts[k] for k in keys}
    return dict(iterations=counts, batches_ns=samples, median_ns_per_page=medians,
                mib_per_s={k: len(data) * 1e9 / 2**20 / ns for k, ns in medians.items()
                           if k in ("rattle", "rust", "html5ever")})


def main():
    os.chdir(ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=15)
    ap.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    ap.add_argument("--offline", action="store_true", help="only read cached pages")
    ap.add_argument("--out", default=".work/html-results.json")
    args = ap.parse_args()
    if args.rounds < 3:
        ap.error("use at least 3 rounds")
    build()
    inputs = {k: page(k, url, args.offline) for k, url in PAGES.items()}
    os.sched_setaffinity(0, {args.cpu})
    report = dict(cpu=next(x.split(":")[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines()
                           if x.startswith("model name")), logical_cpu=args.cpu, rounds=args.rounds,
                  rust=subprocess.check_output(["rustc", "-V"], text=True).strip(), rustflags=FLAGS,
                  rattle=subprocess.check_output(["git", "-C", "../rattle", "rev-parse", "HEAD"],
                                                 text=True).strip(), pages={})
    for name, data in inputs.items():
        item = dict(url=PAGES[name], sha256=hashlib.sha256(data).hexdigest(), bytes=len(data),
                    **compare(data), **measure(data, args.rounds))
        report["pages"][name] = item
        print(name, item["elements"], item["reference_elements"], item["same_element_tree"],
              {k: round(v, 1) for k, v in item["mib_per_s"].items()}, "MiB/s", flush=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
