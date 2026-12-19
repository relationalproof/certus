"""Live CLI walkthrough. Follow the first About link and check the old snapshot."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    with subprocess.Popen([ROOT / "certus", "session", "--budget", "2"], text=True,
                          encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def invoke(action, **fields):
            print(json.dumps({"action": action, **fields}), file=proc.stdin, flush=True)
            reply = json.loads(proc.stdout.readline())
            print(action, {k: v for k, v in reply.items() if k != "markdown"})
            return reply

        invoke("navigate", url="https://www.python.org/")
        snapshot = invoke("snapshot")
        links = invoke("query", selector='a[href="/about/"]')
        if not links.get("ids") or links["epoch"] != snapshot["epoch"]:
            raise RuntimeError("No current About link on the homepage")
        target = {"epoch": links["epoch"], "id": links["ids"][0]}
        page = invoke("click", **target)
        if page.get("url") != "https://www.python.org/about/" or page["budget"] != 1:
            raise RuntimeError("Unexpected navigation")
        invoke("snapshot")
        if invoke("click", **target).get("error") != "stale-snapshot":
            raise RuntimeError("Old reference was not rejected")


if __name__ == "__main__":
    main()
