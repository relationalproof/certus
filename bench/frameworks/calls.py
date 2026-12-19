"""Count attempted DOM operations in an untimed local run."""
from collections import Counter
import json
import sys
from unittest.mock import patch

from run import CertusError, Session
from transport.javascript import Bridge


def profile(case):
    original = Bridge.call
    counts = Counter()

    def counted(self, request):
        counts[request[0]] += 1
        return original(self, request)

    rows = []
    with Session(js=True) as session, patch.object(Bridge, "call", counted):
        session.run({"action": "load", "html": case["html"]})
        for step in case["steps"]:
            counts.clear()
            row = {"operation": step["name"]}
            if "size" in step:
                row["size"] = step["size"]
            try:
                result = session.run({"action": "evaluate", "source": step["source"]})
            except CertusError as error:
                if "size" not in step or str(error) != "DOM call limit exceeded (JS context reset)":
                    raise
                row["blocked"] = True
            else:
                if result.get("promisePending") or ("expected" in step and result["value"] != step["expected"]):
                    raise ValueError(f"Unexpected result at {row}")
            if "size" in step or step["name"] in ("click", "mount"):
                rows.append({**row, "attempts": sum(counts.values()), "calls": dict(counts)})
            if row.get("blocked"):
                break
    return rows


if __name__ == "__main__":
    print(json.dumps(profile(json.load(sys.stdin))))
