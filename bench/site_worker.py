"""Private adapter for the isolated site replay. Never emit document content."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport import batch_worker, bytecode, javascript
from transport.client import CertusError

STEPS = [{"action": "runScripts"}, {"action": "snapshot"}, {"action": "query", "selector": "a"}]
ENGINE = javascript.ENGINE
EXECUTE = batch_worker.execute
SCRIPTS = javascript.Bridge.scripts


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def verified(path, key):
    body = path.read_bytes()
    if sha256(body).hexdigest() != key:
        raise ValueError("capture mismatch")
    return body


def document(name, key):
    if not re.fullmatch("[a-z0-9-]+", name):
        raise ValueError("invalid site ID")
    return verified(ROOT / ".work/holdout" / (name + ".html"), key).decode()


def script(key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("invalid source key")
    return verified(ROOT / ".work/script-reuse/sources" / key, key)


def bucket(action, size):
    if action == b"B":
        return "boot"
    return "small" if size < 16384 else "medium" if size < 65536 else "large"


def observe(cache, stats):
    """Count lookups in one sequential lane, including jobs that retire it."""
    lookup = cache.lookup

    def tracked(origin, action, source):
        before = cache.hits, cache.evictions, cache.failures, cache.fallbacks
        obj = lookup(origin, action, source)
        hit = "hit" if cache.hits > before[0] else "miss"
        stats[hit + "." + bucket(action, len(source))] += 1
        for field, old in zip(("evictions", "failures", "fallbacks"), before[1:]):
            stats[field] += getattr(cache, field) - old
        return obj

    cache.lookup = tracked


def category(message):
    for prefix, tag in (("DOM call limit", "bridge-limit"), ("JavaScript source exceeds", "source-limit"),
                        ("JavaScript CPU limit", "cpu-limit"), ("JavaScript timed out", "timeout"),
                        ("ReferenceError:", "reference"), ("TypeError:", "type"),
                        ("SyntaxError:", "syntax"), ("RangeError:", "range")):
        if message.startswith(prefix):
            return tag
    return "exception" if message.endswith("(JS context reset)") else "page-error"


def bypass(action, source):
    return b""


bypass.socket_fd = None


def adapter(local):
    stats = Counter()
    if local is not None:
        observe(local, stats)

    def run(session, job):
        stats.clear()
        if "scripts" in job:
            frames = [(b"S", script(key)) for key in job["scripts"]]
            # Context selects a sibling certus_batch when a channel is present.
            # Force the prepare-only executable even for the uncached control.
            javascript.ENGINE = ENGINE.parent / "prepare/certus_js"
            if session.runtime.batch_cache is None:
                session.runtime.batch_cache = bypass
            javascript.Bridge.scripts = lambda bridge: frames
            html = "<main></main>"
        else:
            javascript.ENGINE = ENGINE
            javascript.Bridge.scripts = SCRIPTS
            html = document(job["site"], job["sha256"])
        try:
            raw = EXECUTE(session, {"html": html, "steps": STEPS})
        except (ValueError, CertusError) as error:
            message = str(error)
            # Keep the normal batch error path so worker-local state is lost.
            summary = [category(message), sha256(message.encode()).hexdigest(), stats]
            raise ValueError(encode(summary).decode()) from None
        result = json.loads(raw)[0]
        return encode(["ok", sha256(raw).hexdigest(), stats, result["scripts"], result["writes"]])

    return run


def main(args):
    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    if args[1:2] in (["--local-cache"], ["--hybrid-cache"]):
        with batch_worker.worker_cache(args, reader, writer) as local:
            batch_worker.execute = adapter(local)
            batch_worker.serve(reader, writer, True, local=local)
    else:
        batch_worker.execute = adapter(None)
        batch_worker.main(args)


if __name__ == "__main__":
    main(sys.argv[1:])
