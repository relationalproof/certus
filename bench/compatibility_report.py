"""Summarize a live-site capture without downloading pages or launching Chromium."""
import argparse
from collections import defaultdict
import json
from math import ceil
from pathlib import Path
from statistics import median


def ratio(hits, total):
    return f"{hits:,}/{total:,} ({hits / total:.1%})" if total else "n/a"


def distribution(values):
    ordered = sorted(values)
    return f"{median(ordered):,.2f} | {ordered[ceil(0.95 * len(ordered)) - 1]:,.2f}"


def combined(score):
    return not score["all_mismatch"] and score["same_hrefs"] and score["same_text"]


def group_table(pages):
    groups = defaultdict(list)
    for page in pages.values():
        groups[page["group"]].append(page)
    print("| Group | Downloaded | Combined per download | Combined per attempt | Element tree |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for name, entries in groups.items():
        scores = [p["comparison"] for p in entries if "error" not in p]
        attempts, n = len(entries), len(scores)
        passing = sum(map(combined, scores))
        trees = sum(c["same_tree"] for c in scores)
        print(f"| {name} | {n}/{attempts} | {ratio(passing, n)} | {ratio(passing, attempts)} |",
              ratio(trees, n), "|")


def report(data):
    pages = data["pages"]
    available = [p for p in pages.values() if "error" not in p]
    scores = [p["comparison"] for p in available]
    if not scores:
        raise ValueError("No successful downloads")
    n = len(scores)
    width = len(data["selectors"])
    total = width * n
    empty = sum(len(c["both_empty"]) for c in scores)
    nonempty = total - empty
    for score in scores:
        if len(score["certus_counts"]) != width or len(score["chromium_counts"]) != width:
            raise ValueError("Selector count mismatch")

    def cases(key):
        return total - sum(len(c[key]) for c in scores)

    def page_ratio(check):
        return ratio(sum(check(c) for c in scores), n)

    print("| Check | Agreement or success |")
    print("| --- | ---: |")
    print("| Download |", ratio(n, len(pages)), "|")
    for key, label in [("count_mismatch", "Match count"), ("first_mismatch", "First result"),
                       ("all_mismatch", "Ordered results")]:
        print(f"| {label} | {ratio(cases(key), total)} |")
    print("| Ordered results, excluding shared empty sets |", ratio(cases("all_mismatch") - empty, nonempty), "|")
    print("| All selectors on a page |", page_ratio(lambda c: not c["all_mismatch"]), "|")
    print("| Element tree |", page_ratio(lambda c: c["same_tree"]), "|")
    print("| Ordered href output |", page_ratio(lambda c: c["same_hrefs"]), "|")
    print("| Normalized text |", page_ratio(lambda c: c["same_text"]), "|")
    print("| All selectors, href output, and text |", page_ratio(combined), "|")
    print("| Download and combined agreement |", ratio(sum(map(combined, scores)), len(pages)), "|")
    print()
    group_table(pages)
    print()
    print("| Operation | Median | p95 |")
    print("| --- | ---: | ---: |")
    print("| Download (ms) |", distribution(p["fetch_ns"] / 1e6 for p in available), "|")
    modes = [("bench", "Parse"), ("bench-query", "Query"), ("bench-markdown", "Markdown")]
    for mode, label in modes:
        print(f"| {label} (µs) |", distribution(p["timing"][mode]["median_ns"] / 1000 for p in available), "|")

    if "baseline_sha256" in data:
        print()
        print("| Operation | Baseline median | Current median | Median per-page change |")
        print("| --- | ---: | ---: | ---: |")
        for mode, label in modes:
            timings = [p["timing"][mode] for p in available]
            old = [t["baseline_median_ns"] for t in timings]
            new = [t["median_ns"] for t in timings]
            delta = median(b / a - 1 for a, b in zip(old, new))
            print(f"| {label} | {median(old)/1000:.2f} µs | {median(new)/1000:.2f} µs | {delta:+.1%} |")

    def mark(same):
        return "Yes" if same else "No"

    print()
    print("| Page | Fetch (ms) | Parse (µs) | Ordered queries | Tree | Hrefs | Text |")
    print("| --- | ---: | ---: | ---: | --- | --- | --- |")
    for name, p in pages.items():
        label = f"[{name}]({p['url']})"
        if "error" in p:
            print(f"| {label} | Failed | — | — | — | — | — |")
            continue
        c = p["comparison"]
        parse = p["timing"]["bench"]["median_ns"] / 1000
        print(f"| {label} | {p['fetch_ns'] / 1e6:.1f} | {parse:.1f} | {width - len(c['all_mismatch'])}/{width} |",
              mark(c["same_tree"]), "|", mark(c["same_hrefs"]), "|", mark(c["same_text"]), "|")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path, nargs="?", default=Path(".work/compatibility-results.json"))
    report(json.loads(parser.parse_args().results.read_text()))
