"""Trusted local fixtures only. Both workers use the regular Session and Rattle page."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import javascript
from transport.client import CertusError
from transport.session import Session


@contextmanager
def engine(name, node):
    if name == "quickjs":
        yield
        return
    if name != "v8" or not Path(node).is_absolute() or any(c.isspace() for c in node):
        raise ValueError("invalid benchmark engine or Node path")
    # Keep the empty environment, working directory, socketpair and worker
    # lifecycle from Context.start. Use the driver's exact Node executable.
    with TemporaryDirectory() as folder:
        worker = Path(folder, "worker.cjs")
        worker.write_bytes(f"#!{node}\n".encode() + Path(__file__).with_name("v8-worker.cjs").read_bytes())
        worker.chmod(0o700)
        with patch.object(javascript, "ENGINE", worker):
            yield


def evaluate(session, command):
    if command["action"] not in ("load", "evaluate"):
        raise ValueError("only offline loads and evaluations are supported")
    result = session.run(command)
    if result.get("promisePending"):
        raise ValueError("pending result")
    return result.get("value")


if __name__ == "__main__":
    with engine(*sys.argv[1:]), Session(js=True) as page:
        for line in sys.stdin.buffer:
            try:
                reply = {"value": evaluate(page, json.loads(line))}
            except CertusError as error:
                reply = {"error": str(error)}
            print(json.dumps(reply), flush=True)
