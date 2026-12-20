"""Collect one local LRU summary at shutdown, outside individual job timers."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import batch_worker, bytecode


def counters(cache):
    row = {k: getattr(cache, k) for k in (
        "hits", "waits", "misses", "failures", "evictions", "peak", "fallbacks")}
    page = os.sysconf("SC_PAGE_SIZE")
    row["sealedBytes"] = sum(
        ((len(obj) + page - 1) // page) * page for obj in cache.entries.values()
        if isinstance(obj, bytecode.SharedObject))
    row["pageSize"] = page
    return row


def main():
    if "--hold" in sys.argv:
        sys.argv.remove("--hold")
        execute = batch_worker.execute

        def paused(session, job):
            reply = execute(session, job)
            sys.stdout.buffer.write(reply + b"\n")
            sys.stdout.buffer.flush()
            # All pages stay alive until the dispatcher finishes sampling PSS.
            sys.stdin.buffer.read(1)
            raise SystemExit(0)

        batch_worker.execute = paused

    if sys.argv[2:3] in (["--local-cache"], ["--hybrid-cache"]):
        with batch_worker.worker_cache(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer) as cache:
            try:
                batch_worker.serve(sys.stdin.buffer, sys.stdout.buffer, True, local=cache)
            finally:
                print(json.dumps(counters(cache)), flush=True)
    else:
        batch_worker.main(sys.argv[1:])


if __name__ == "__main__":
    main()
