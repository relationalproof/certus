"""Run one trusted local application in a fresh, network-disabled session."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from transport.client import CertusError
from transport.session import Session


def run(case):
    observations = {}
    with Session(js=True) as session:
        session.run({"action": "load", "html": case["html"]})
        for step in case["steps"]:
            try:
                result = session.run({"action": "evaluate", "source": step["source"]})
                if result.get("promisePending"):
                    raise CertusError("pending promise")
                if "expected" in step:
                    observations[step["name"]] = result["value"]
                    if result["value"] != step["expected"]:
                        return dict(observations=observations, failed_at=step["name"], error="mismatch")
                else:
                    # Advance the virtual scheduler after an action or library load.
                    session.run({"action": "tick", "ms": 0})
            except CertusError as exc:
                return dict(observations=observations, failed_at=step["name"], error=str(exc))
    return dict(observations=observations)


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin))))
