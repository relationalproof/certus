"""Run the real batch dispatcher. Hold live pages only in separate memory runs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
from resource import getrusage, RUSAGE_CHILDREN
import sys
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import batch, batch_worker, bytecode


def hold():
    execute = batch_worker.execute

    def paused(session, job):
        reply = execute(session, job)
        sys.stdout.buffer.write(reply + b"\n")
        sys.stdout.buffer.flush()
        # The dispatcher closes stdin after reading all live process sizes.
        sys.stdin.buffer.read(1)
        raise SystemExit(0)

    with patch.object(batch_worker, "execute", paused):
        fd = int(sys.argv[3]) if len(sys.argv) == 4 else None
        batch_worker.serve(sys.stdin.buffer, sys.stdout.buffer, True, "--bytecode-cache" in sys.argv, fd)


class HeldWorker(batch.Worker):
    def start(self):
        self.command[2] = Path(__file__).resolve()
        super().start()


def pss(pid):
    lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    return next(int(line.split()[1]) for line in lines if line.startswith("Pss:"))


def memory(width, cache, stream):
    with ExitStack() as stack:
        workers = []
        for _ in range(width):
            worker = HeldWorker(True, cache)
            stack.callback(worker.close)
            workers.append(worker)
        with ThreadPoolExecutor(width) as pool:
            replies = [pool.submit(w.request, stream.readline()) for w in workers]
            for i, reply in enumerate(replies, 1):
                result = reply.result()
                if "error" in result:
                    raise ValueError(result["error"])
                print(json.dumps({"line": i, **result}), flush=True)
        sizes = {"dispatcher": pss(os.getpid()), "python": 0, "children": 0}
        for worker in workers:
            pid = worker.child.pid
            children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
            if len(children) != 2:
                raise ValueError("expected one page and one JavaScript worker")
            sizes["python"] += pss(pid)
            sizes["children"] += sum(pss(child) for child in children)
        return {"pssKiB": sizes, "processes": 1 + 3 * width}


def timed(width, cache, stream):
    durations = []

    class TimedWorker(batch.Worker):
        def request(self, line):
            start = perf_counter_ns()
            reply = super().request(line)
            durations.append(perf_counter_ns() - start)
            return reply

    return dict(run_batch(width, cache, stream, TimedWorker), durations=durations)


def run_batch(width, cache, stream, worker):
    with patch.object(batch, "Worker", worker):
        cpu = process_time_ns()
        start = perf_counter_ns()
        status = batch.serve(stream, sys.stdout.buffer, width, True, cache)
        elapsed = perf_counter_ns() - start
        cpu = process_time_ns() - cpu
    if status:
        raise ValueError("one or more batch jobs failed")
    usage = getrusage(RUSAGE_CHILDREN)
    return dict(elapsed=elapsed, dispatcherCpu=cpu,
                childrenCpu=round(1e9 * (usage.ru_utime + usage.ru_stime)))


def main():
    mode, kind, count, width = sys.argv[1:]
    transport = {"source": None, "cached": "pipe", "memfd": "memfd"}[mode]
    if kind == "profile":
        import ipc_probe
        cache = ipc_probe.Cache(transport=transport)
    else:
        cache = bytecode.Cache(transport=transport) if transport else None
    # Expand a fixed template lazily. Do not preload 96 copies into the
    # dispatcher for the memory checkpoint.
    line = sys.stdin.buffer.readline()
    if cache:
        line = b'{"origin":"https://inbox.test",' + line[1:]
    marker = b"globalThis.jobNumber = 1)"
    if line.count(marker) != 1:
        raise ValueError("unexpected isolation marker")

    class Stream:
        next_job = 0

        def readline(self, *args):
            self.next_job += 1
            if self.next_job > int(count):
                return b""
            return line.replace(marker, b"globalThis.jobNumber = %d)" % self.next_job)

    if kind == "profile":
        row = ipc_probe.profile(run_batch, int(width), cache, Stream())
    else:
        row = {"timed": timed, "memory": memory}[kind](int(width), cache, Stream())
    if cache:
        row["cache"] = {k: getattr(cache, k) for k in (
            "hits", "waits", "misses", "failures", "evictions", "peak", "fallbacks")}
        page = os.sysconf("SC_PAGE_SIZE")
        row["cache"]["sealedBytes"] = sum(
            ((len(obj) + page - 1) // page) * page for obj in cache.entries.values()
            if isinstance(obj, bytecode.SharedObject))
        row["cache"]["pageSize"] = page
    print(json.dumps(row))


if __name__ == "__main__":
    if sys.argv[1] == "--js":
        hold()
    else:
        main()
