"""Trusted local fixtures only. Both workers use the regular Session and Rattle page."""
from contextlib import contextmanager
import ctypes
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import clock_gettime_ns, perf_counter_ns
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


class ObservedContext(javascript.Context):
    def exchange(self, bridge, frames):
        result = super().exchange(bridge, frames)
        self.calls = bridge.calls
        return result


def process_clock(pid):
    # Include background compiler and GC threads, not just the main thread.
    clock = ctypes.c_int()
    error = ctypes.CDLL(None).clock_getcpuclockid(pid, ctypes.byref(clock))
    if error:
        raise OSError(error, "missing worker process clock")
    return clock.value


def measure(session, request):
    context = session.runtime
    cold = context.proc is None
    command = {"action": "evaluate", "source": request["measure"]}
    start_cpu = 0 if cold else clock_gettime_ns(context.clock)
    start = perf_counter_ns()
    result = session.run(command)
    elapsed = perf_counter_ns() - start
    if cold:
        context.clock = process_clock(context.proc.pid)
    cpu = clock_gettime_ns(context.clock) - start_cpu
    if result["value"] is not None or result.get("promisePending"):
        raise ValueError("unexpected measured result")
    sample = dict(ns=elapsed, cpu=cpu, calls=context.calls, writes=result["writes"])
    if request["memory"]:
        lines = Path(f"/proc/{context.proc.pid}/smaps_rollup").read_text().splitlines()
        for field in ("Pss", "Rss"):
            sample[field.lower() + "KiB"] = next(int(line.split()[1]) for line in lines if line.startswith(field + ":"))
    return sample


def evaluate(session, command):
    if isinstance(command.get("source"), dict):
        return measure(session, command["source"])
    if command["action"] not in ("load", "evaluate"):
        raise ValueError("only offline loads and evaluations are supported")
    result = session.run(command)
    if result.get("promisePending"):
        raise ValueError("pending result")
    return result.get("value")


if __name__ == "__main__":
    with engine(*sys.argv[1:]), patch.object(javascript, "Context", ObservedContext), Session(js=True) as page:
        for line in sys.stdin.buffer:
            try:
                reply = {"value": evaluate(page, json.loads(line))}
            except CertusError as error:
                reply = {"error": str(error)}
            print(json.dumps(reply), flush=True)
