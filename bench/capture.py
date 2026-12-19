"""Fetch each public benchmark URL once through Certus, retaining failures."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import client

CACHE = ROOT / ".work/compatibility"


def main():
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Use python3 bench/capture.py --live to fetch the public site list.")
    if not client.HTML.is_file() or not client.GATE.is_file():
        raise SystemExit("Run ./build.sh first.")
    sites = json.loads((ROOT / "bench/sites.json").read_text())
    CACHE.mkdir(parents=True, exist_ok=True)
    manifest = CACHE / "manifest.json"
    manifest.unlink(missing_ok=True)
    capture = {"utc": datetime.now(timezone.utc).isoformat(), "pages": {}}
    for group, entries in sites.items():
        for name, url in entries.items():
            record = {"group": group, "url": url}
            capture["pages"][name] = record
            start = perf_counter_ns()
            try:
                meta, body = client.download(url)
            except client.CertusError as exc:
                record.update(fetch_ns=perf_counter_ns() - start, error=str(exc))
            else:
                record.update(fetch_ns=perf_counter_ns() - start, status=meta["status"],
                              redirects=meta["redirects"], bytes=len(body),
                              sha256=hashlib.sha256(body).hexdigest())
                (CACHE / f"{name}.html").write_bytes(body)
            print(name, record.get("error", record.get("bytes")), flush=True)
    manifest.write_text(json.dumps(capture, indent=2) + "\n")


if __name__ == "__main__":
    main()
