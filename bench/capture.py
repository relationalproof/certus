"""Fetch each public benchmark URL once through Certus, retaining failures."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import client


def capture(holdout):
    source = ROOT / "bench" / ("holdout.json" if holdout else "sites.json")
    cache = ROOT / ".work" / ("holdout" if holdout else "compatibility")
    raw = source.read_bytes()
    sites = json.loads(raw)
    cache.mkdir(parents=True, exist_ok=True)
    manifest = cache / "manifest.json"
    manifest.unlink(missing_ok=True)
    result = {"utc": datetime.now(timezone.utc).isoformat(),
              "sites_sha256": hashlib.sha256(raw).hexdigest(), "pages": {}}
    for group, entries in sites.items():
        for name, url in entries.items():
            record = {"group": group, "url": url}
            result["pages"][name] = record
            start = perf_counter_ns()
            try:
                meta, body = client.download(url)
            except client.CertusError as exc:
                record.update(fetch_ns=perf_counter_ns() - start, error=str(exc))
            else:
                record.update(fetch_ns=perf_counter_ns() - start, status=meta["status"],
                              redirects=meta["redirects"], bytes=len(body),
                              final_host=urlsplit(meta["url"]).hostname,
                              sha256=hashlib.sha256(body).hexdigest())
                (cache / f"{name}.html").write_bytes(body)
            print(name, record.get("error", record.get("bytes")), flush=True)
    manifest.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True,
                        help="fetch all sites and replace the local capture")
    parser.add_argument("--holdout", action="store_true", help="use the separate 100-site sample")
    args = parser.parse_args()
    if not client.HTML.is_file() or not client.GATE.is_file():
        raise SystemExit("Run ./build.sh first.")
    capture(args.holdout)
