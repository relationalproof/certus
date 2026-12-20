"""Collect classic script inputs through Certus without executing page code."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from multiprocessing import get_context
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import client, javascript
from transport.session import Session

SITES = ROOT / "bench/holdout.json"
CACHE = ROOT / ".work/script-reuse"
MODES = ("inline", "network")


def stamp():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sites():
    return [(name, url) for group in json.loads(SITES.read_bytes()).values() for name, url in group.items()]


def failure(error):
    message = str(error)
    for marker, label in (("HTTP status", "http"), ("cross-origin", "origin"),
                          ("MIME", "mime"), ("size limit", "size"), ("budget", "budget"),
                          ("timed out", "timeout"), ("integrity", "integrity-or-src"),
                          ("DOM call limit", "bridge-limit")):
        if marker in message:
            return label
    return "other"


def collect(page, resources, store):
    record = {"scripts": [], "blank": 0}
    try:
        frames = javascript.Bridge(page, resources).scripts()
    except client.CertusError as error:
        return dict(record, stop="collection-" + failure(error))
    total = 0
    for action, payload in frames:
        if action == b"U":
            try:
                _, source = resources.get(payload, "script")
            except client.CertusError as error:
                return dict(record, stop="resource-" + failure(error))
        else:
            source = payload
        total += len(source)
        if total > javascript.MAX_SOURCE:
            return dict(record, stop="source-limit")
        if not source.strip():
            record["blank"] += 1
            continue
        key = digest(source)
        store(key, source)
        record["scripts"].append(["external" if action == b"U" else "inline", key])
    return dict(record, stop=None)


def visit(item):
    name, url = item
    try:
        meta, body = client.download(url)
    except client.CertusError as error:
        return name, {"error": "document-" + failure(error)}
    parts = urlsplit(meta["url"])
    origin = [parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)]
    record = {"html": digest(body), "origin": digest(json.dumps(origin).encode())}

    def store(key, data):
        # Only locally generated digests become filenames. Never publish bodies.
        path = CACHE / "sources" / key
        try:
            with path.open("xb") as out:
                out.write(data)
        except FileExistsError:
            pass

    with Session() as session:
        try:
            session.load(meta["url"], body)
        except client.CertusError:
            return name, {"error": "document-load"}
        worker = client.ResourceWorker()
        try:
            resources = javascript.Resources(session.url, session.base, worker)
            for mode in MODES:
                session.page.command("begin")
                try:
                    record[mode] = collect(session.page, resources if mode == "network" else None, store)
                finally:
                    session.page.command("abort")
        finally:
            worker.close()
    return name, record


def capture():
    (CACHE / "sources").mkdir(mode=0o700, parents=True, exist_ok=True)
    result = {"sites": digest(SITES.read_bytes()), "passes": []}
    with ProcessPoolExecutor(max_workers=4, mp_context=get_context("spawn")) as pool:
        for index in range(2):
            pages = {}
            run = {"start": stamp(), "pages": pages}
            for name, page in pool.map(visit, sites()):
                pages[name] = page
                if len(pages) % 10 == 0:
                    print("Pass", index + 1, len(pages), "pages", flush=True)
            run["end"] = stamp()
            result["passes"].append(run)
    out = CACHE / "capture.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    print("Saved", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="visit the 100 public sites twice")
    parser.parse_args()
    capture()
