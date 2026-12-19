"""Run one trusted benchmark program in an isolated, fixture-backed Certus session."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.resources import SITE, offline
from transport.client import CertusError
from transport.session import Session


def run(case):
    values = []
    resources = 0
    with offline(), Session(js=True, network=case["network"]) as session:
        session.load(SITE, case["html"].encode())
        # Only evaluate local probes. Never collect scripts from captured HTML.
        for source in case["steps"]:
            try:
                reply = session.run({"action": "evaluate", "source": source})
            except CertusError as exc:
                return {"error": str(exc), "step": len(values) + 1}
            if reply.get("promisePending"):
                return {"error": "pending promise", "step": len(values) + 1}
            values.append(reply["value"])
            resources += reply.get("resources", 0)
    return {"values": values, "requests": resources}


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin))))
