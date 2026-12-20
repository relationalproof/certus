"""Offline startup experiment. All jobs use a new QuickJS process and Rattle page."""
from pathlib import Path
import sys
from time import clock_gettime_ns, perf_counter_ns, process_time_ns

from bridge_cpu import CpuSlot
from bridge_worker import Trace
from engine_worker import process_clock
from pool_worker import serve
from transport import javascript


class BenchmarkContext(javascript.Context):
    def start(self):
        super().start()
        self.sock.settimeout(2)
        self.sock.sendall(self.mode + bytes(4))

    def report(self):
        return self.exchange(javascript.Bridge(self.page), [(b"i", b"")])["value"]


class StartupSlot(CpuSlot):
    def run(self, command):
        action = command["action"]
        if action == "open":
            self.turns = []
            self.page_clock = process_clock(self.session.page.proc.pid)
        if action == "evaluate" and len(self.turns) < 5:
            cold = not self.turns
            js = 0 if cold else clock_gettime_ns(self.js_clock)
            page = clock_gettime_ns(self.page_clock)
            adapter = process_time_ns()
            start = perf_counter_ns()
            result = super().run(command)
            elapsed = perf_counter_ns() - start
            adapter = process_time_ns() - adapter
            page = clock_gettime_ns(self.page_clock) - page
            if cold:
                self.js_clock = process_clock(self.session.runtime.proc.pid)
            js = clock_gettime_ns(self.js_clock) - js
            self.turns.append([elapsed, adapter, js, page])
            if len(self.turns) == 4:
                pid = self.session.runtime.proc.pid
                lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
                self.pss = next(int(line.split()[1]) for line in lines if line.startswith("Pss:"))
            return result
        if action == "finish":
            frames = self.session.runtime.report()
            return dict(super().run(command), turns=self.turns, frames=frames, pssKiB=self.pss)
        return super().run(command)


if __name__ == "__main__":
    mode = sys.argv[1]
    selectors = {"profile-source": b"p", "profile-cached": b"w", "dom": b"b", "bundles": b"r"}
    if mode not in ("source", "cached") and mode not in selectors:
        raise ValueError("invalid startup mode")
    if mode != "source":
        javascript.ENGINE = javascript.ENGINE.with_name("certus_startup")
    if mode in selectors:
        BenchmarkContext.mode = selectors[mode]
        javascript.Context = BenchmarkContext
    if mode.startswith("profile-"):
        slot = StartupSlot
    else:
        slot = Trace if sys.argv[2:] == ["--trace"] else CpuSlot
    serve(slot("pool"))
