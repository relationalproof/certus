"""Offline session lifecycle experiment. No network or production entry point."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport.client import CertusError
from transport.session import Session


class Slot:
    """One sequential Python worker. A reusable Session has exactly one owner."""

    def __init__(self, mode):
        if mode not in ("fresh", "pool", "reuse"):
            raise ValueError("unknown mode")
        self.mode = mode
        self.owner = self.active = None
        self.session = Session(js=True)

    def close(self):
        if self.session is not None:
            self.session.close()
            self.session = None

    def replace(self):
        self.close()
        self.owner = self.active = None
        if self.mode != "fresh":
            self.session = Session(js=True)

    def run(self, command):
        action = command["action"]
        if action == "ready":
            return self.session is not None and self.active is None
        owner = command["owner"]
        if not isinstance(owner, str) or not owner or self.session is None:
            raise ValueError("invalid owner or closed slot")
        if self.owner is not None and owner != self.owner:
            raise ValueError("owner mismatch")
        token = command["token"]
        if not isinstance(token, str) or not token:
            raise ValueError("missing job token")
        if action == "open":
            if self.active is not None:
                raise ValueError("slot busy")
            self.owner, self.active = owner, token
            state = self.session.run(dict(action="load", html=command["html"]))
            return state["budget"]
        if token != self.active:
            raise ValueError("inactive job")
        if action == "evaluate":
            result = self.session.run(dict(action="evaluate", source=command["source"]))
            if result.get("promisePending"):
                raise CertusError("pending promise")
            return result["value"]
        if action == "finish":
            self.active = None
            if self.mode != "reuse":
                self.replace()
            return True
        raise ValueError("unsupported offline command")


def main(mode):
    slot = Slot(mode)
    try:
        for line in sys.stdin.buffer:
            try:
                value = slot.run(json.loads(line))
                reply = {"value": value}
            except (CertusError, ValueError, KeyError) as error:
                reply = {"error": str(error)}
            print(json.dumps(reply), flush=True)
    finally:
        slot.close()


if __name__ == "__main__":
    main(sys.argv[1])
