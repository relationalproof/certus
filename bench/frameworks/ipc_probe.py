"""Trace the four cached scripts in the offline React fixture on Linux."""
from concurrent.futures import Future
import json
from pathlib import Path
import subprocess
import sys
from threading import local
from time import monotonic_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import batch_worker, bytecode


def worker():
    execute = batch_worker.execute
    spawn = subprocess.Popen

    def redirect(command, **kwargs):
        if command[0] == bytecode.ENGINE:
            command = [bytecode.ENGINE.with_name("certus_batch_trace"), *command[1:]]
            kwargs["stderr"] = subprocess.PIPE
        return spawn(command, **kwargs)

    def traced(session, job):
        channel = session.runtime.batch_cache
        calls = []

        def lookup(action, source):
            start = monotonic_ns()
            result = channel(action, source)
            if result:
                calls.append((len(source), start, monotonic_ns()))
            return result

        lookup.socket_fd = channel.socket_fd
        session.runtime.batch_cache = lookup
        reply = execute(session, job)
        # Only four short records per process, well below pipe capacity.
        proc = session.runtime.proc
        session.runtime.close()
        with proc.stderr as stream:
            records = [list(map(int, line.split())) for line in stream]
        if len(records) != 4 or len(calls) != 4:
            raise ValueError("incomplete QuickJS trace")
        frames = [[*call, *record] for call, record in zip(calls, records)]
        return reply[:-1] + b"," + json.dumps(frames).encode() + b"]"

    fd = int(sys.argv[3]) if len(sys.argv) == 4 else None
    with patch.object(batch_worker, "execute", traced), patch.object(subprocess, "Popen", redirect):
        batch_worker.serve(sys.stdin.buffer, sys.stdout.buffer, True, True, fd)


# Cache.respond runs synchronously on the thread dispatching this job.
lane = local()


def measure(kind, func, *args):
    start = monotonic_ns()
    value = func(*args)
    lane.event = kind, monotonic_ns() - start
    return value


class Pending(Future):
    def result(self):
        return measure("wait", super().result)


compile_source = bytecode.compile_source


class Cache(bytecode.Cache):
    def lookup(self, *args):
        lane.event = "hit", 0
        start = monotonic_ns()
        blob = super().lookup(*args)
        lane.lookups.append((start, monotonic_ns(), *lane.event))
        return blob


def profile(run, width, cache, stream):
    from transport import batch

    class Worker(batch.Worker):
        def start(self):
            self.command[2] = Path(__file__).resolve()
            super().start()

        def request(self, line):
            lane.lookups = []
            start = monotonic_ns()
            reply = super().request(line)
            duration = monotonic_ns() - start
            if "error" in reply:
                raise ValueError(reply["error"])
            frames = []
            for call, event in zip(reply["results"].pop(), lane.lookups, strict=True):
                size, begin, returned, obj, received, mapping, decode, cpu, release = call
                enter, leave, kind, nested = event
                frames.append([size, obj, kind, enter - begin, leave - enter, nested,
                               returned - leave, received - returned, mapping, decode, cpu, release])
            samples.append([duration, frames])
            return reply

    samples = []
    with patch.object(bytecode, "Future", Pending), patch.object(
            bytecode, "compile_source", lambda src: measure("compile", compile_source, src)):
        row = run(width, cache, stream, Worker)
    row["profile"] = samples
    return row


if __name__ == "__main__":
    worker()
