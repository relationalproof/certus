"""Bounded JSON Lines dispatcher. Only single-threaded children start sessions."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Lock

from .batch_worker import LIMIT


def jobs(stdin):
    number = 0
    while line := stdin.readline(LIMIT + 1):
        number += 1
        if len(line) > LIMIT or (len(line) == LIMIT and not line.endswith(b"\n")):
            while line and not line.endswith(b"\n"):
                line = stdin.readline(LIMIT + 1)
            yield number, None
        else:
            yield number, line if line.endswith(b"\n") else line + b"\n"


class Worker:
    def __init__(self, js, cache=None):
        self.command = [sys.executable, "-I", Path(__file__).with_name("batch_worker.py")]
        if js:
            self.command.append("--js")
        # Only shared modes speak the dispatcher's cache protocol.
        self.cache = None if cache == "local" else cache
        if cache == "local":
            self.command.append("--local-cache")
        elif cache is not None:
            self.command.append("--hybrid-cache" if cache.transport == "hybrid" else "--bytecode-cache")
        self.start()

    def start(self):
        self.sender = None
        if self.cache is None or self.cache.transport == "pipe":
            self.child = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            return
        # One descriptor queue per sequential lane. A failed job retires
        # both the process and the queue, including any unclaimed object.
        sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
        try:
            with receiver:
                fd = receiver.fileno()
                self.child = subprocess.Popen([*self.command, str(fd)], stdin=subprocess.PIPE,
                                              stdout=subprocess.PIPE, pass_fds=(fd,))
        except BaseException:
            sender.close()
            raise
        self.sender = sender

    def close(self):
        if self.child is not None:
            child, self.child = self.child, None
            if self.sender is not None:
                self.sender.close()
                self.sender = None
            try:
                child.stdin.close()
            except BrokenPipeError:
                pass
            child.stdout.close()
            child.wait()

    def request(self, line):
        if self.child is None:
            self.start()
        try:
            self.child.stdin.write(line)
            self.child.stdin.flush()
            # A private, length-delimited cache query begins with NUL. A job
            # reply always begins with a JSON array or string.
            if self.cache is not None:
                from .bytecode import REQUEST
                while self.child.stdout.peek(1)[:1] == REQUEST:
                    self.child.stdout.read(1)
                    self.cache.respond(self.child.stdout, self.child.stdin, self.sender)
            raw = self.child.stdout.readline(LIMIT + 2)
            if not raw.endswith(b"\n"):
                raise ValueError("incomplete reply")
            value = json.loads(raw)
            if isinstance(value, list):
                return {"results": value}
            if not isinstance(value, str):
                raise ValueError("invalid reply")
        except (OSError, ValueError, RecursionError):
            value = "batch worker stopped before replying"
        self.close()  # Never retry a failed job or reuse its worker.
        return {"error": value}


def serve(stdin, stdout, workers, js, cache=None):
    if cache is not None and not js:
        raise ValueError("--bytecode-cache requires --js")
    if cache == "local" and not hasattr(os, "memfd_create"):
        raise ValueError("local cache requires Linux with memfd support")
    if not 1 <= workers <= 32:
        raise ValueError("workers must be between 1 and 32")
    writing = Lock()

    def run(worker, number, line):
        reply = worker.request(line) if line is not None else {"error": "job exceeds 1 MiB"}
        with writing:
            stdout.write(json.dumps({"line": number, **reply}, separators=(",", ":")).encode() + b"\n")
            stdout.flush()
        return "error" in reply

    # Read on the main thread so a blocked input stream remains interruptible.
    # Each admitted job owns its worker until the complete reply has been flushed.
    with ExitStack() as stack:
        idle, active = [], {}
        for _ in range(workers):
            worker = Worker(js, cache)
            stack.callback(worker.close)
            idle.append(worker)
        failed = False
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for number, line in jobs(stdin):
                if not idle:
                    done, _ = wait(active, return_when=FIRST_COMPLETED)
                    for future in done:
                        failed |= future.result()
                        idle.append(active.pop(future))
                worker = idle.pop()
                active[pool.submit(run, worker, number, line)] = worker
            for future in active:
                failed |= future.result()
        return int(failed)
