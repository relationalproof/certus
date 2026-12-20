"""Replay byte-limited LRU policies on captured script inputs and measured CPU."""
from collections import Counter, OrderedDict
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from random import Random
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench.script_capture import MODES, SITES, digest, sites
from bench.script_cost import FILES, keys

KIB = 1024
MIB = KIB * KIB
CAPS = (64 * KIB, 256 * KIB, MIB, 4 * MIB, 8 * MIB, 10 * MIB, 11 * MIB, 12 * MIB, 16 * MIB)
SHA = re.compile("[0-9a-f]{64}")


@dataclass(frozen=True)
class Cost:
    source: int
    bytecode: int
    compile: float
    write: float
    load: float
    hash: float
    check: float

    @property
    def size(self):
        # Source for exact comparison plus object and two 32-byte digests.
        return self.source + self.bytecode + 64


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def validate(data):
    require(data["sites"] == digest(SITES.read_bytes()), "different URL list")
    require(len(data["passes"]) == 2, "expected two visits")
    require(type(data["cpu"]) is int and data["cpu"] >= 0, "invalid CPU")
    for f in FILES:
        require(SHA.fullmatch(data["runtime"][f]), "missing fingerprint")
    costs = data["costs"]
    require(set(costs) == set(keys(data)), "incomplete script costs")
    measured = {}
    for key, row in costs.items():
        require(SHA.fullmatch(key), "bad script digest")
        require(type(row["source"]) is int and 0 < row["source"] <= 256 * KIB, "bad source size")
        if "error" in row:
            require(row["error"] in {"compile", "serialize", "load", "process", "timeout"}, "probe error")
            continue
        require(type(row["bytecode"]) is int and row["bytecode"] > 0, "bad object size")
        require(len(row["samples"]) == 10, "missing timing")
        for sample in row["samples"]:
            require(len(sample) == 5 and all(type(n) is int and n >= 0 for n in sample), "invalid timing")
        timings = list(map(median, zip(*row["samples"])))
        require(min(timings) > 0, "unresolved clock")
        measured[key] = Cost(row["source"], row["bytecode"], *timings)
    end = None
    for run in data["passes"]:
        start = datetime.fromisoformat(run["start"])
        require(end is None or end <= start, "overlapping passes")
        end = datetime.fromisoformat(run["end"])
        require(start < end, "invalid visit time")
        require(list(run["pages"]) == [k for k, _ in sites()], "incorrect page sequence")
        for page in run["pages"].values():
            if "error" in page:
                require(set(page) == {"error"} and page["error"].startswith("document-"), "document error")
                continue
            require(SHA.fullmatch(page["origin"]) and SHA.fullmatch(page["html"]), "missing page identity")
            for mode in MODES:
                track = page[mode]
                require(type(track["blank"]) is int and track["blank"] >= 0, "bad blank count")
                stop = track["stop"]
                if stop is not None:
                    require(stop == "source-limit" or stop.startswith("collection-") or
                            (mode == "network" and stop.startswith("resource-")), "invalid stop")
                    require(not stop.startswith("collection-") or not track["scripts"], "collection leaked input")
                size = external = 0
                for kind, key in track["scripts"]:
                    require(kind == "inline" or (mode == "network" and kind == "external"), "invalid kind")
                    external += kind == "external"
                    size += costs[key]["source"]
                require(external <= 8 and size <= 256 * KIB, "resource limit")
    return measured


def records(run, mode, names=None):
    for name, page in run["pages"].items():
        if "error" in page or (names is not None and name not in names):
            continue
        for kind, key in page[mode]["scripts"]:
            yield page["origin"], kind, key


class Cache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.items = OrderedDict()
        self.used = 0

    def replay(self, records, costs):
        stats = Counter()
        # Charge a retained hit only on the first access to an entry
        # surviving from the previous pass.
        retained = set(self.items)
        for origin, kind, key in records:
            if key not in costs:
                stats["excluded"] += 1
                continue
            c = costs[key]
            entry = origin, key
            stats["requests"] += 1
            stats["baseline"] += c.compile
            if c.source + 64 > self.capacity:
                stats["bypass"] += 1
                continue
            stats["overhead"] += c.hash
            if entry in self.items:
                self.items.move_to_end(entry)
                stats["hits"] += 1
                if entry in retained:
                    retained.remove(entry)
                    stats["retained"] += 1
                stats["avoided"] += c.compile
                stats["overhead"] += c.check + c.load
                continue
            # The serialized size becomes known only after paying for the write.
            stats["overhead"] += c.write
            if c.size > self.capacity:
                stats["oversized"] += 1
                continue
            while self.used + c.size > self.capacity:
                victim, size = self.items.popitem(last=False)
                retained.discard(victim)
                self.used -= size
                stats["evictions"] += 1
            self.items[entry] = c.size
            self.used += c.size
        return stats


def saving(stats):
    return stats["avoided"] - stats["overhead"]


def reuse(first, second, costs):
    seen, prior, repeated = set(), set(), Counter()
    for origin, _, key in first:
        if (origin, key) in prior:
            repeated["same"] += 1
        elif key in seen:
            repeated["cross"] += 1
            repeated["crossCPU"] += costs[key].compile if key in costs else 0
        prior.add((origin, key))
        seen.add(key)
    for origin, kind, key in second:
        if (origin, key) in prior:
            repeated["return"] += 1
            repeated[kind] += 1
    return repeated


def permutations(run, mode, count=100):
    # Shuffle whole documents, keeping each page's ordered script frames.
    rng = Random(1739)
    pages = list(run["pages"].items())
    for _ in range(count):
        rng.shuffle(pages)
        yield list(records({"pages": dict(pages)}, mode))


def immediate(passes, mode, capacity, costs):
    cache = Cache(capacity)
    stats = Counter()
    for name in passes[0]["pages"]:
        for run in passes:
            page = run["pages"][name]
            stats.update(cache.replay(records({"pages": {name: page}}, mode), costs))
    return stats


def report(data):
    costs = validate(data)
    passes = data["passes"]
    out = ["# Script reuse results", "", "See [protocol and interpretation](SCRIPT-REUSE.md). "
           "Positive savings mean lower modeled preparation CPU than compiling each input from source.", ""]

    def row(*cells):
        out.append("| " + " | ".join(map(str, cells)) + " |")

    def ms(n):
        return f"{n / 1e6:.3f}"

    def ratio(a, b):
        return f"{100 * a / b:.1f}%" if b else "n/a"

    def volume(scripts):
        return sum(costs[k].size for _, k in {(o, k) for o, _, k in scripts if k in costs})

    out.extend([f"Measured {len(costs)} of {len(data['costs'])} distinct source bodies across both modes. "
                "An input in both modes counts once in the timing set.", ""])
    row("Pass", "UTC start", "UTC end", "Documents", "Origins")
    row("---", "---", "---", "---:", "---:")
    for i, run in enumerate(passes, 1):
        docs = [p for p in run["pages"].values() if "error" not in p]
        row(i, run["start"], run["end"], len(docs), len({p["origin"] for p in docs}))
    both = [(p, passes[1]["pages"][name]) for name, p in passes[0]["pages"].items()
            if "html" in p and "html" in passes[1]["pages"][name]]
    out.extend(["", f"Both passes obtained {len(both)} of the same documents. "
                f"Of these, {sum(a['html'] == b['html'] for a, b in both)} had identical HTML bytes.", ""])
    for mode in ("network", "inline"):
        out.extend(["## " + ("Classic scripts with same-origin downloads" if mode == "network"
                              else "Inline classic scripts only"), ""])
        a, b = [list(records(run, mode)) for run in passes]
        shared = reuse(a, b, costs)
        row("Pass", "Pages with inputs", "Complete with inputs", "Blank", "Inline", "External",
            "Unique bodies", "Uncached CPU (ms)", "Unique entries (MiB)")
        row("---", *(["---:"] * 8))
        stops = []
        for i, (run, scripts) in enumerate(zip(passes, (a, b)), 1):
            docs = run["pages"].values()
            tracks = [p[mode] for p in docs if mode in p]
            stops.append(Counter(p["error"] if "error" in p else p[mode]["stop"] or "complete" for p in docs))
            kinds = Counter(k for _, k, _ in scripts)
            row(i, sum(bool(t["scripts"]) for t in tracks),
                sum(bool(t["scripts"]) and not t["stop"] for t in tracks),
                sum(t["blank"] for t in tracks), kinds["inline"], kinds["external"],
                len({k for _, _, k in scripts}), ms(Cache(0).replay(scripts, costs)["baseline"]),
                f"{volume(scripts) / MIB:.2f}")
        out.extend(["", f"First pass duplicates included {shared['same']} same-origin and {shared['cross']} "
                    f"cross-origin occurrences. The latter accounted for {ms(shared['crossCPU'])} ms of compilation. "
                    f"On return, {shared['return']} of {len(b)} inputs ({ratio(shared['return'], len(b))}) "
                    f"matched a first-pass body at the same origin ({shared['inline']} inline, {shared['external']} external). "
                    f"Storing both passes' unique entries takes {volume(a + b) / MIB:.2f} MiB.", ""])
        row("Collection outcome", "First pass", "Return")
        row("---", "---:", "---:")
        for reason in sorted(set(stops[0]) | set(stops[1])):
            row(reason, stops[0][reason], stops[1][reason])
        out.extend(["", "### Original order", "",
                    "Retained hits count the first use of each surviving first-pass entry. Return hits include "
                    "subsequent uses. Savings include measured lookup preparation, writes, and loads.", ""])
        row("Budget", "First hits", "Return hits", "Return rate", "Retained hits", "Evictions",
            "First saving (ms)", "Return saving (ms)", "Net saving (ms)", "Net saving")
        row("---", *(["---:"] * 9))
        mixed = list(permutations(passes[1], mode))
        sensitivity = []
        for cap in CAPS:
            label = f"{cap // MIB} MiB" if cap >= MIB else f"{cap // KIB} KiB"

            def replay(second):
                cache = Cache(cap)
                first_stats = cache.replay(a, costs)
                return first_stats, cache.replay(second, costs)

            p, q = replay(b)
            total = p + q
            row(label, p["hits"], q["hits"], ratio(q["hits"], q["requests"]), q["retained"], total["evictions"],
                ms(saving(p)), ms(saving(q)), ms(saving(total)), ratio(saving(total), total["baseline"]))
            runs = [replay(s) for s in mixed]
            savings = sorted(saving(x + y) for x, y in runs)
            near = immediate(passes, mode, cap, costs)
            sensitivity.append([label, median(y["hits"] for _, y in runs), ms(savings[4]), ms(median(savings)),
                                ms(savings[94]), sum(v > 0 for v in savings), ms(saving(near))])
        out.extend(["", "### Return order sensitivity", "",
                    "The first pass stays fixed for 100 shuffled second passes. The last column pairs each first visit "
                    "immediately with its second capture. Savings cover both passes in milliseconds of CPU.", ""])
        row("Budget", "Median return hits", "p05 saving", "Median saving", "p95 saving", "Positive runs", "Immediate saving")
        row("---", *(["---:"] * 6))
        for values in sensitivity:
            row(*values)
        complete = {name for name, _ in sites()
                    if all(mode in run["pages"][name] and run["pages"][name][mode]["stop"] is None
                           for run in passes)}
        filtered = [records(run, mode, complete) for run in passes]
        cache = Cache(16 * MIB)
        first, second = [cache.replay(s, costs) for s in filtered]
        out.extend(["", f"Restricting both passes to the {len(complete)} pages with complete collection on both visits "
                    f"leaves {first['requests']} and {second['requests']} measured inputs. With 16 MiB, "
                    f"{second['hits']} return inputs hit and both passes together save {ms(saving(first + second))} ms "
                    f"({ratio(saving(first + second), (first + second)['baseline'])}).", ""])
    return "\n".join(out)


if __name__ == "__main__":
    sys.stdout.write(report(json.loads(Path(sys.argv[1]).read_bytes())))
