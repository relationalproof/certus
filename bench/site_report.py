"""Validate paired trials and render the public site-cache measurements offline."""
from collections import Counter, OrderedDict
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench.script_reuse import SHA, require
from bench.site_cache import MODES, ROOT, WORKLOADS, digest, encode, inputs, schedule, trials
from bench.site_worker import bucket
from transport import bytecode

SIZES = ("small", "medium", "large")
KINDS = ("boot", *SIZES)
LABELS = dict(pages="HTML execution", network="Mixed scripts", adjacent="Mixed, paired", inline="Inline scripts")


def count(row, tier, event, kinds=KINDS):
    return sum(row[tier].get(event + "." + kind, 0) for kind in kinds)


def hits(row, kinds=SIZES):
    return sum(count(row, tier, "hit", kinds) for tier in ("worker", "shared"))


def lookups(row, tier, kind):
    return sum(row[tier].get(event + "." + kind, 0) for event in ("hit", "miss"))


def check_counts(row, mode, jobs, costs):
    fields = {"failures", "fallbacks", "evictions"} | {s + "." + k for s in ("hit", "miss") for k in KINDS}
    for tier, enabled in (("worker", mode in ("hybrid", "local")), ("shared", mode in ("hybrid", "memfd"))):
        counts = row[tier]
        require(bool(counts) == enabled and counts.keys() <= fields, "wrong cache tier")
        require(all(type(v) is int and v >= 0 for v in counts.values()), "bad cache counters")
        require(counts.get("failures", 0) <= count(row, tier, "miss"), "too many failures")
    if mode == "source":
        return
    outer = "shared" if mode == "memfd" else "worker"
    if mode == "hybrid":
        for kind in KINDS:
            require(row["worker"].get("miss." + kind, 0) == lookups(row, "shared", kind),
                    "unaccounted worker miss")
    if jobs is not None:
        sizes = [costs[k] for job in jobs.values() for k in job["scripts"]]
        eligible = [s for s in sizes if bytecode.eligible(b"S", s["source"])]
        expected = Counter(bucket(b"S", s["source"]) for s in eligible)
        expected["boot"] = len(jobs)
        for kind in KINDS:
            require(lookups(row, outer, kind) == expected[kind], "incorrect frame count")
        failures = sum(s["bytecode"] > bytecode.javascript.MAX_FRAME for s in eligible)
        require(row[outer]["failures"] == failures, "unexpected source retry")
    return [lookups(row, outer, kind) for kind in KINDS]


def validate(data):
    plans, costs = inputs()
    for filename in ("bench/holdout.json", "bench/holdout-results.json", "bench/script-reuse.json"):
        require(data["hashes"][filename] == digest((ROOT / filename).read_bytes()), "capture changed")
    large = data["host"]["oversized"]
    require(len(set(large)) == len(large) and set(large) <= plans["pages"][0].keys(), "invalid exclusions")
    require([(r["workload"], r["mode"]) for r in data["trials"]] == list(trials()), "wrong trial schedule")
    frames, baselines = {}, {}
    groups = {w: {m: [] for m in MODES} for w in WORKLOADS}
    for trial in data["trials"]:
        w, m = trial["workload"], trial["mode"]
        require(len(trial["passes"]) == 2, "incomplete trial")
        require(all(type(trial[k]) is int and trial[k] > 0 for k in ("wall", "cpu")), "invalid duration")
        for i, row in enumerate(trial["passes"]):
            jobs = plans[w][i]
            require(len(row["ns"]) == len(jobs) and all(type(n) is int and n > 0 for n in row["ns"]),
                    "missing job times")
            replies = row["replies"]
            require(list(replies) == list(jobs), "incorrect reply order")
            for name, reply in replies.items():
                require(SHA.fullmatch(reply[1]), "invalid reply digest")
                if reply[0] == "ok":
                    require(len(reply) == 4 and all(type(v) is int and v >= 0 for v in reply[2:]), "invalid result")
                else:
                    require(len(reply) == 2 and reply[0] in ("reference", "type", "exception", "bridge-limit",
                            "range", "source-limit", "syntax", "cpu-limit", "timeout", "page-error"), "bad error")
                if w != "pages":
                    require(reply[0] == "ok" and reply[2:] == [len(jobs[name]["scripts"]), 0],
                            "incomplete script preparation")
            key = ("network" if w == "adjacent" else w, 0 if w == "pages" else i)
            require(baselines.setdefault(key, replies) == replies, "replay differs from source")
            observed = check_counts(row, m, None if w == "pages" else jobs, costs)
            if observed:
                require(frames.setdefault(key, observed) == observed, "inconsistent frame totals")
        require(sum(sum(r["ns"]) for r in trial["passes"]) <= trial["wall"], "impossible wall time")
        groups[w][m].append(trial)
    pages = baselines["pages", 0]
    baseline = dict(expected=pages, oversized=large)
    cli = data["public"]
    require(SHA.fullmatch(cli["cli"]) and cli["baseline"] == digest(encode(baseline)), "wrong CLI baseline")
    ok = sum(v[0] == "ok" and name not in large for name, v in pages.items())
    counts = {"ok": 2 * ok, "failed": 2 * (len(pages) - len(large) - ok), "oversized": 2 * len(large)}
    require(cli["counts"] == dict.fromkeys(MODES, counts), "unverified public CLI results")
    return groups


def percentile(values):
    return sorted(values)[ceil(len(values) * .95) - 1] / 1e6


def model(visits, costs, boot, capacity, adjacent=False):
    """Independent size-only LRU using the recorded QuickJS object lengths."""
    entries = OrderedDict()
    used = 0
    stats = [Counter(), Counter()]
    for i, _, job in schedule(visits, adjacent):
        origin = bytecode.origin_key(job["origin"])
        keys = ([None] if boot else []) + job["scripts"]
        for key in keys:
            action = b"B" if key is None else b"S"
            body = boot if key is None else costs[key]
            if not bytecode.eligible(action, body["source"]):
                continue
            entry = origin, action, key
            size = len(origin) + 1 + body["source"] + body["bytecode"]
            kind = bucket(action, body["source"])
            if entry in entries:
                stats[i]["hit." + kind] += 1
                entries.move_to_end(entry)
                continue
            stats[i]["miss." + kind] += 1
            if body["bytecode"] > bytecode.javascript.MAX_FRAME:
                stats[i]["failures"] += 1
                continue
            if size > capacity:
                continue
            while used + size > capacity:
                used -= entries.popitem(last=False)[1]
                stats[i]["evictions"] += 1
            entries[entry] = size
            used += size
    return stats


def pressure(groups, boot):
    plans, costs = inputs()
    lines = ["", "## Script hits under alternative cache budgets", "",
             "The size-only model checks both observed LRUs before changing the shared budget "
             "or omitting the bootstrap. Each cell counts second-visit script hits. "
             "The last two columns are projections without timing measurements.", "",
             "| Workload | 1 MiB | 12 MiB | 16 MiB | 12 MiB without bootstrap |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for w in ("network", "adjacent", "inline"):
        cells = []
        for mb, include in ((1, True), (12, True), (16, True), (12, False)):
            expected = model(plans[w], costs, boot if include else None, mb * 1024**2, w == "adjacent")
            if include and mb != 16:
                mode, tier = ("local", "worker") if mb == 1 else ("memfd", "shared")
                for trial in groups[w][mode]:
                    for row, counts in zip(trial["passes"], expected):
                        require(+Counter(row[tier]) == counts, "LRU model disagrees with measurements")
            cells.append(str(sum(expected[1]["hit." + k] for k in SIZES)))
        lines.append(f"| {LABELS[w]} | " + " | ".join(cells) + " |")
    return lines


def report(data):
    groups = validate(data)
    out = ["# Offline site replay results", "", "See [method and limits](SITE-CACHE.md).",
           "", "## HTML outcomes", ""]
    replies = groups["pages"]["source"][0]["passes"][0]["replies"]
    large = data["host"]["oversized"]
    out.extend(["| Outcome | All downloads | Within the input limit |", "| --- | ---: | ---: |"])
    for kind in ("ok", "no scripts", *sorted({r[0] for r in replies.values()} - {"ok"})):
        matches = [k for k, r in replies.items() if (r[0] == "ok" and not r[2] if kind == "no scripts"
                                                    else r[0] == kind)]
        label = "Of which, zero scripts" if kind == "no scripts" else kind
        out.append(f"| {label} | {len(matches)} | {len(set(matches) - set(large))} |")
    cli = data["public"]["counts"]["source"]
    out.extend(["", f"Each CLI mode returned {cli['ok']} successes, {cli['failed']} page errors "
                f"and {cli['oversized']} oversized line errors over two visits.",
                "", "## Whole trials", "",
                "Each row summarizes four rounds. Throughput counts attempts, including failures. "
                "Change is the median of within-round throughput changes from source. Wins count faster rounds. "
                "The p95 uses nearest rank per round. Other columns show medians of round statistics.",
                "", "| Workload | Mode | Jobs/s | Change | Wins | CPU ms/job | p95 ms | Visit 1 ms | Visit 2 ms |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for w, modes in groups.items():
        for m, rounds in modes.items():
            n = sum(len(p["ns"]) for p in rounds[0]["passes"])
            change = [s["wall"] / r["wall"] - 1 for s, r in zip(modes["source"], rounds)]
            delta = f"{median(change):+.1%} | {sum(x > 0 for x in change)}/4" if m != "source" else "— | —"
            cpu = median(r["cpu"] / n / 1e6 for r in rounds)
            speed = median(n * 1e9 / r["wall"] for r in rounds)
            p95 = median(percentile([v for p in r["passes"] for v in p["ns"]]) for r in rounds)
            a, b = [median(sum(r["passes"][i]["ns"]) / 1e6 for r in rounds) for i in (0, 1)]
            out.append(f"| {LABELS[w]} | {m} | {speed:.2f} | {delta} | {cpu:.2f} | {p95:.2f} | {a:.1f} | {b:.1f} |")
    out.extend(["", "## Reuse by size on the second visit", "",
                "Counts below are per round. The script columns show hits over eligible lookups. "
                "Worker and shared hits are disjoint. Evictions cover both visits, including bootstrap entries.",
                "", "| Workload | Mode | Bootstrap | 1–<16 KiB | 16–<64 KiB | 64–256 KiB | "
                "Worker hits | Shared hits | Worker evictions | Shared evictions |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for w, modes in groups.items():
        for m in MODES[1:]:
            samples = []
            for trial in modes[m]:
                p = trial["passes"][1]
                outer = "shared" if m == "memfd" else "worker"
                cells = [f"{hits(p, [k])}/{lookups(p, outer, k)}" for k in KINDS]
                cells.extend(str(count(p, t, "hit", SIZES)) for t in ("worker", "shared"))
                cells.extend(str(sum(v[t].get("evictions", 0) for v in trial["passes"])) for t in ("worker", "shared"))
                samples.append(" | ".join(cells))
            require(len(set(samples)) == 1, "reuse varied across rounds")
            out.append(f"| {LABELS[w]} | {m} | {samples[0]} |")
    out.extend(pressure(groups, data["bootstrap"]))
    return "\n".join(out) + "\n"


def pack(data):
    """Deduplicate identical ordered reply maps without dropping any trial."""
    pool = []
    for trial in data["trials"]:
        for row in trial["passes"]:
            replies = row.pop("replies")
            if replies not in pool:
                pool.append(replies)
            row["index"] = pool.index(replies)
    data["responses"] = pool
    return data


def unpack(data):
    pool = data.pop("responses")
    for trial in data["trials"]:
        for row in trial["passes"]:
            index = row.pop("index")
            require(type(index) is int and 0 <= index < len(pool), "bad response index")
            row["replies"] = pool[index]
    return data


if __name__ == "__main__":
    if sys.argv[1:] == ["--pack"]:
        data = json.loads((ROOT / ".work/site-cache.json").read_bytes())
        data["public"] = json.loads((ROOT / ".work/site-cli.json").read_bytes())
        for name in ("js/dom.js", "bazel-bin/js/certus_batch"):
            require(data["hashes"][name] == digest((ROOT / name).read_bytes()), "bootstrap build changed")
        boot = bytecode.javascript.BOOT.read_bytes()
        data["bootstrap"] = dict(source=len(boot), bytecode=len(bytecode.compile_source(boot)))
        require(data["bootstrap"]["bytecode"] > 0, "could not measure bootstrap")
        report(data)
        print(json.dumps(pack(data), indent=2))
    elif len(sys.argv) == 1:
        print(report(unpack(json.loads(Path(__file__).with_name("site-cache.json").read_bytes()))), end="")
    else:
        raise SystemExit("usage: python3 bench/site_report.py [--pack]")
