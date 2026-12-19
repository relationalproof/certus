"""Select the DOM bootstrap for a paired replay. Trace separate untimed jobs."""
from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

from pool_worker import Slot, serve
from transport import javascript


class Trace(Slot):
    def run(self, command):
        action = command["action"]
        if action == "open":
            self.counts = {}
        if action != "evaluate":
            result = super().run(command)
            return self.counts if action == "finish" else result

        source = command["source"]
        group = "checks" if source == "inspectInbox()" else "application"
        if "poolJob" in source:
            group = "isolation"
        calls = self.counts.setdefault(group, Counter())
        original = javascript.Bridge.call

        def counted(bridge, request):
            calls[request[0]] += 1
            return original(bridge, request)

        with patch.object(javascript.Bridge, "call", counted):
            return super().run(command)


if __name__ == "__main__":
    javascript.BOOT = Path(sys.argv[1]).resolve(strict=True)
    serve(Trace("pool") if sys.argv[2:] == ["--trace"] else Slot("pool"))
