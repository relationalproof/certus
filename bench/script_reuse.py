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
                if stop:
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


def records(run, mode, complete=False):
    for page in run["pages"].values():
        if "error" in page or (complete and page[mode]["stop"]):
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
