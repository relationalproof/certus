"""Time list edits separately from detached construction in the offline pool."""
from pathlib import Path
import sys
from time import clock_gettime_ns, perf_counter_ns
from unittest.mock import patch

from engine_worker import process_clock
from pool_profile import ProfileSlot
from pool_worker import serve
from transport import javascript
from transport.session import Page


class EditSlot(ProfileSlot):
    def __init__(self, parent):
        super().__init__()
        self.parent = str(parent)

    def run(self, command):
        if command["action"] == "open":
            self.clock = process_clock(self.session.page.proc.pid)
            self.edits = {}
        result = super().run(command)
        if command["action"] == "finish":
            result["edits"] = self.edits
        return result

    def commands(self, original):
        def call(page, op, *args):
            if not self.recording or not op.startswith(("append ", "remove ", "append-many ", "edit-many ")):
                return original(page, op, *args)
            kind, target, *fields = op.split()
            if target != self.parent:
                return original(page, op, *args)
            size = len(fields) - int(kind == "edit-many")
            stats = self.edits.setdefault(size, [0, 0, 0, 0])
            start = perf_counter_ns()
            cpu = clock_gettime_ns(self.clock)
            result = original(page, op, *args)
            cpu = clock_gettime_ns(self.clock) - cpu
            elapsed = perf_counter_ns() - start
            stats[0] += 1
            stats[1] += elapsed
            stats[2] += cpu
            stats[3] = max(stats[3], elapsed)
            return result
        return call


if __name__ == "__main__":
    javascript.BOOT = Path(sys.argv[1]).resolve(strict=True)
    javascript.ENGINE = javascript.ENGINE.with_name("certus_profile")
    slot = EditSlot(int(sys.argv[2]))
    with (patch.object(Page, "command", slot.timed(slot.commands(Page.command), "host")),
          patch.object(javascript.Context, "exchange", slot.timed(javascript.Context.exchange, "exchange")),
          patch.object(javascript.Bridge, "call", slot.timed(javascript.Bridge.call, "service"))):
        serve(slot)
