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
from transport import batch, bytecode
from cache_worker import counters


class SampleWorker(batch.Worker):
    hold = False

    def start(self):
        self.collect = "--local-cache" in self.command or "--hybrid-cache" in self.command
        if self.hold or self.collect:
            self.command[2] = Path(__file__).with_name("cache_worker.py").resolve()
        super().start()

    def close(self):
        try:
            if self.child and self.collect:
                self.child.stdin.close()
                self.summary = json.loads(self.child.stdout.readline(4096))
        finally:
            super().close()


class HeldWorker(SampleWorker):
    hold = True

    def start(self):
        # The optional descriptor follows the original worker arguments.
        self.command.append("--hold")
        super().start()


def pss(pid):
    lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    return next(int(line.split()[1]) for line in lines if line.startswith("Pss:"))


def sealed_files(pid):
    files = {}
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            if os.readlink(fd) != "/memfd:certus-bytecode (deleted)":
                continue
            info = fd.stat()
        except FileNotFoundError:
            continue  # The dispatcher's directory iterator has already closed.
        key = info.st_dev, info.st_ino
        if key in files:
            raise ValueError("duplicate retained descriptor within one process")
        files[key] = info.st_size
    return files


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
        # Count backing files while all Python caches still own their descriptors.
        shared = sealed_files(os.getpid())
        private = [sealed_files(w.child.pid) for w in workers]
        if getattr(cache, "transport", None) == "hybrid" and any(f != shared for f in private):
            raise ValueError("worker and dispatcher retained different objects")
        unique = dict(shared)
        for files in private:
            unique.update(files)
        descriptors = len(shared) + sum(len(files) for files in private)
    row = {"pssKiB": sizes, "processes": 1 + 3 * width, "descriptors": descriptors,
           "objectSizes": sorted(unique.values())}
    if workers[0].collect:
        row["lanes"] = [w.summary for w in workers]
    return row


def timed(width, cache, stream, timeline=False):
    workers = []

    class TimedWorker(SampleWorker):
        def __init__(self, *args):
            super().__init__(*args)
            self.samples = []
            self.finished = []
            workers.append(self)

        def request(self, line):
            start = perf_counter_ns()
            reply = super().request(line)
            end = perf_counter_ns()
            self.samples.append(end - start)
            if timeline:
                self.finished.append(end)
            return reply

    row = run_batch(width, cache, stream, TimedWorker, timeline)
    if timeline:
        start = row.pop("start")
        row["finished"] = [end - start for w in workers for end in w.finished]
    row["durations"] = [ns for w in workers for ns in w.samples]
    row["laneJobs"] = [len(w.samples) for w in workers]
    if workers[0].collect:
        row["lanes"] = [w.summary for w in workers]
    return row


def run_batch(width, cache, stream, worker, timeline=False):
    with patch.object(batch, "Worker", worker):
        cpu = process_time_ns()
        start = perf_counter_ns()
        status = batch.serve(stream, sys.stdout.buffer, width, True, cache)
        elapsed = perf_counter_ns() - start
        cpu = process_time_ns() - cpu
    if status:
        raise ValueError("one or more batch jobs failed")
    usage = getrusage(RUSAGE_CHILDREN)
    row = dict(elapsed=elapsed, dispatcherCpu=cpu,
               childrenCpu=round(1e9 * (usage.ru_utime + usage.ru_stime)))
    if timeline:
        row["start"] = start
    return row


def main():
    mode, kind, count, width = sys.argv[1:]
    transport = {"source": None, "cached": "pipe", "memfd": "memfd", "local": "local",
                 "hybrid": "hybrid"}[mode]
    if mode == "local":
        cache = "local"
    elif kind == "profile":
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
    elif kind == "sustained":
        row = timed(int(width), cache, Stream(), timeline=True)
    else:
        row = {"timed": timed, "memory": memory}[kind](int(width), cache, Stream())
    if isinstance(cache, bytecode.Cache):
        row["cache"] = counters(cache)
    print(json.dumps(row))


if __name__ == "__main__":
    main()
