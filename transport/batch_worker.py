"""Single-threaded offline batch worker. Each input owns one fresh Session."""
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from transport.client import CertusError
from transport.session import Session

LIMIT = 1024 * 1024
MAX_STEPS = 64


def execute(session, job):
    if not isinstance(job, dict) or set(job) != {"html", "steps"} or not isinstance(job["html"], str):
        raise ValueError("expected html string and steps array")
    steps = job["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError("expected 1 to 64 steps")
    allowed = ["snapshot", "query"]
    if session.js:
        allowed.extend(["evaluate", "runScripts", "tick"])
    for step in steps:
        if not isinstance(step, dict) or step.get("action") not in allowed:
            raise ValueError("allowed batch actions are " + ", ".join(allowed))
    session.load("about:blank", job["html"].encode())
    results = []
    size = 2
    for step in steps:
        result = json.dumps(session.run(step), separators=(",", ":"), allow_nan=False).encode()
        size += len(result) + bool(results)
        if size > LIMIT:
            raise ValueError("results exceed 1 MiB")
        results.append(result)
    return b"[" + b",".join(results) + b"]"


def serve(stdin, stdout, js, cache=False, socket_fd=None):
    while True:
        try:
            with Session(budget=0, js=js) as session:
                line = stdin.readline(LIMIT + 1)
                if not line:
                    return
                if len(line) > LIMIT:
                    raise ValueError("job exceeds 1 MiB")
                job = json.loads(line.decode("utf-8"))
                if cache and isinstance(job, dict) and "origin" in job:
                    from transport.bytecode import channel
                    session.runtime.batch_cache = channel(job.pop("origin"), stdin, stdout, socket_fd)
                reply = execute(session, job)
        except (ValueError, RecursionError, CertusError, OSError) as error:
            # A failed worker never accepts another job. Return no partial results.
            stdout.write(json.dumps(str(error)[:1024]).encode() + b"\n")
            stdout.flush()
            return
        stdout.write(reply + b"\n")
        stdout.flush()


if __name__ == "__main__":
    cached = sys.argv[1:3] == ["--js", "--bytecode-cache"]
    fd = int(sys.argv[3]) if cached and len(sys.argv) == 4 else None
    serve(sys.stdin.buffer, sys.stdout.buffer, cached or sys.argv[1:] == ["--js"], cached, fd)
