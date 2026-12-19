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
    # A probe can follow an unmeasured setup or a worker reset. Keep the
    # clock on the live process so the previous worker's ID cannot leak.
    if not cold and not hasattr(context.proc, "cpu_clock"):
        context.proc.cpu_clock = process_clock(context.proc.pid)
    start_cpu = 0 if cold else clock_gettime_ns(context.proc.cpu_clock)
    start = perf_counter_ns()
    result = session.run(command)
    elapsed = perf_counter_ns() - start
    if cold:
        context.proc.cpu_clock = process_clock(context.proc.pid)
    cpu = clock_gettime_ns(context.proc.cpu_clock) - start_cpu
    if result["value"] is not None or result.get("promisePending"):
        raise ValueError("unexpected measured result")
    sample = dict(ns=elapsed, cpu=cpu, calls=context.calls, writes=result["writes"])
    if request["memory"]:
        lines = Path(f"/proc/{context.proc.pid}/smaps_rollup").read_text().splitlines()
        for field in ("Pss", "Rss"):
            sample[field.lower() + "KiB"] = next(int(line.split()[1]) for line in lines if line.startswith(field + ":"))
    return sample


def sequence(session, steps):
    """Cumulative time from a cold worker without observer turns between edits."""
    context = session.runtime
    if context.proc is not None:
        raise ValueError("sequence requires a fresh worker")
    commands = [(name, {"action": "evaluate", "source": source}) for name, source in steps.items()]
    samples = {}
    start = perf_counter_ns()
    for name, command in commands:
        result = session.run(command)
        elapsed = perf_counter_ns() - start
        if not samples:
            clock = process_clock(context.proc.pid)
        cpu = clock_gettime_ns(clock)
        if result["value"] is not None or result.get("promisePending"):
            raise ValueError("unexpected sequence result")
        samples[name] = dict(ns=elapsed, cpu=cpu, calls=context.calls, writes=result["writes"])
    return samples


def evaluate(session, command):
    if command["action"] not in ("load", "evaluate"):
        raise ValueError("only offline loads and evaluations are supported")
    source = command.get("source")
    if isinstance(source, dict):
        if "sequence" in source:
            return sequence(session, source["sequence"])
        return measure(session, source)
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
