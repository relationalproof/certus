"""Local benchmark adapter for Session.run, including bundles over 64 KiB."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import client, javascript
from transport.client import CertusError
from transport.session import Session


def main():
    if len(sys.argv) == 2:
        if sys.argv[1].startswith('--dom='):
            javascript.BOOT = Path(sys.argv[1][6:]).resolve(strict=True)
        else:
            client.HTML = Path(sys.argv[1]).resolve(strict=True)
    with Session(js=True) as session:
        for line in sys.stdin.buffer:
            try:
                result = session.run(json.loads(line))
                if result.get("promisePending"):
                    raise CertusError("pending promise")
                response = {"value": result.get("value")}
            except CertusError as error:
                response = {"error": str(error)}
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
