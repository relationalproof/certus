"""Local benchmark adapter for Session.run, including bundles over 64 KiB."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transport import client, javascript
from transport.client import CertusError
from transport.session import Session


def cpu_ns(session):
    # The QuickJS worker is single-threaded. Linux reports running time in
    # nanoseconds separately from time spent waiting for the CPU or for IPC.
    pid = session.runtime.proc.pid
    return int(Path(f"/proc/{pid}/schedstat").read_text().split()[0])


def main():
    if len(sys.argv) == 2:
        if sys.argv[1].startswith('--dom='):
            javascript.BOOT = Path(sys.argv[1][6:]).resolve(strict=True)
        else:
            client.HTML = Path(sys.argv[1]).resolve(strict=True)
    profile = os.getenv("CERTUS_BENCH_CPU_LOG")
    samples = {}
    with Session(js=True) as session:
        for line in sys.stdin.buffer:
            try:
                command = json.loads(line)
                source = command.get("source")
                measure = profile and source in ("listBench.mount()", "listBench.insert()", "listBench.remove()")
                if measure:
                    start = cpu_ns(session)
                result = session.run(command)
                if measure:
                    samples[source] = cpu_ns(session) - start
                if result.get("promisePending"):
                    raise CertusError("pending promise")
                response = {"value": result.get("value")}
            except CertusError as error:
                response = {"error": str(error)}
            print(json.dumps(response), flush=True)
    if profile:
        Path(profile).write_text(json.dumps(samples))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ('--profile', '--control', '--pure'):
        import execution_worker
        execution_worker.main(cpu_ns)
    else:
        main()
