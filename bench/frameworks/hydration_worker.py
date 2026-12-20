"""Sample one hydrate() evaluation and the enclosing verified pool job."""
from pathlib import Path
import sys
from time import clock_gettime_ns, perf_counter_ns, process_time_ns

from bridge_cpu import CpuSlot
from engine_worker import process_clock
from pool_worker import serve
from transport import javascript


class HydrationSlot(CpuSlot):
    def run(self, command):
        action = command["action"]
        if action == "open":
            self.hydration = None
        if action == "evaluate" and command["source"] == "hydrate()":
            if self.hydration is not None:
                raise ValueError("duplicate hydration")
            js = process_clock(self.session.runtime.proc.pid)
            page = process_clock(self.session.page.proc.pid)
            start = perf_counter_ns()
            cpu = process_time_ns()
            js_start = clock_gettime_ns(js)
            page_start = clock_gettime_ns(page)
            result = super().run(command)
            rattle = clock_gettime_ns(page) - page_start
            quickjs = clock_gettime_ns(js) - js_start
            adapter = process_time_ns() - cpu
            self.hydration = dict(wall=perf_counter_ns() - start, adapter=adapter,
                                  quickjs=quickjs, rattle=rattle)
            return result
        result = super().run(command)
        if action == "finish":
            result["hydrate"] = self.hydration
        return result


if __name__ == "__main__":
    javascript.BOOT = Path(sys.argv[1]).resolve(strict=True)
    serve(HydrationSlot("pool"))
