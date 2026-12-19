"""Measure adapter CPU and the two single-threaded children reaped per job."""
from pathlib import Path
from resource import RUSAGE_CHILDREN, getrusage
import sys
from time import process_time_ns

from pool_worker import Slot, serve
from transport import javascript


def child_ns():
    usage = getrusage(RUSAGE_CHILDREN)
    return round((usage.ru_utime + usage.ru_stime) * 1e9)


class CpuSlot(Slot):
    def run(self, command):
        if command["action"] == "open":
            self.adapter = process_time_ns()
            self.children = child_ns()
        result = super().run(command)
        if command["action"] == "finish":
            # The previous Rattle process and QuickJS worker have exited.
            # The replacement page is still alive and counts on its own job.
            return dict(adapter=process_time_ns() - self.adapter, children=child_ns() - self.children)
        return result


if __name__ == "__main__":
    javascript.BOOT = Path(sys.argv[1]).resolve(strict=True)
    serve(CpuSlot("pool"))
