"""Per-job clocks for the trusted offline inbox. One sequential slot per process."""
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

from pool_worker import Slot, serve
from transport import javascript
from transport.session import Page


def scheduler(pid):
    cpu, wait, _ = map(int, Path(f"/proc/{pid}/schedstat").read_text().split())
    return cpu, wait


class ProfileSlot(Slot):
    def __init__(self):
        super().__init__("pool")
        self.recording = False

    def timed(self, method, name):
        def call(obj, *args, **kwargs):
            if not self.recording:
                return method(obj, *args, **kwargs)
            # Page commands inside exchange are nested in Bridge.call.
            key = "page" if name == "host" and self.exchanging else name
            if name == "exchange":
                self.exchanging = True
            if name == "service":
                self.sample["calls"] += 1
            start = perf_counter_ns()
            try:
                return method(obj, *args, **kwargs)
            finally:
                self.sample[key] += perf_counter_ns() - start
                if name == "exchange":
                    self.exchanging = False
        return call

    def replace(self):
        # finish has verified the job token. Read counters while both child
        # processes are still alive. Keep this extra evaluation in finish.
        self.recording = False
        cpu, wait = scheduler(self.session.page.proc.pid)
        js_cpu, js_wait = scheduler(self.session.runtime.proc.pid)
        bridge = self.session.run(dict(action="evaluate", source="__readBridge()"))["value"]
        if bridge["calls"] != self.sample["calls"]:
            raise ValueError("bridge count mismatch")
        self.sample.update(pageCpu=cpu - self.page_start[0], pageWait=wait - self.page_start[1],
                           jsCpu=js_cpu, jsWait=js_wait, bridge=bridge["wall"], bridgeCpu=bridge["cpu"])
        super().replace()

    def run(self, command):
        action = command["action"]
        if action == "ready":
            return super().run(command)
        start = perf_counter_ns()
        if action == "open" and self.active is None:
            self.sample = dict(open=0, evaluate=0, finish=0, calls=0, exchange=0,
                               service=0, page=0, host=0)
            self.cpu_start = process_time_ns()
            self.wait_start = scheduler("self")[1]
            self.page_start = scheduler(self.session.page.proc.pid)
            self.exchanging = False
        result = super().run(command)
        if action == "open":
            self.recording = True
        if action == "finish":
            self.sample.update(pythonCpu=process_time_ns() - self.cpu_start,
                               pythonWait=scheduler("self")[1] - self.wait_start)
        self.sample[action] += perf_counter_ns() - start
        return self.sample if action == "finish" else result


if __name__ == "__main__":
    javascript.ENGINE = javascript.ENGINE.with_name("certus_profile")
    slot = ProfileSlot()
    with (patch.object(Page, "command", slot.timed(Page.command, "host")),
          patch.object(javascript.Context, "exchange", slot.timed(javascript.Context.exchange, "exchange")),
          patch.object(javascript.Bridge, "call", slot.timed(javascript.Bridge.call, "service"))):
        serve(slot)
