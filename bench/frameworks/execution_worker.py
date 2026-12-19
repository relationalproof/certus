"""Trusted offline adapter for the execution profiler. No runtime entry point uses it."""
from collections import Counter
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

from transport import javascript
from transport.session import Session

OPERATIONS = {f'listBench.{name}()' for name in ('mount', 'insert', 'remove')}


class Probes:
    def read_bytes(self):
        source = Path(__file__).with_name('dom-probes.js').read_text()
        dom = ORIGINAL.read_text()
        for marker, block in [('Object.freeze(HTMLElement.prototype);', source),
                              ('Object.defineProperties(document,', 'probes.install(document);')]:
            if dom.count(marker) != 1:
                raise ValueError('DOM instrumentation point changed')
            dom = dom.replace(marker, block + '\n' + marker)
        return dom.encode()


ORIGINAL = javascript.BOOT


def measure(session, command, profile, cpu_ns):
    def evaluate(source):
        return session.run({'action': 'evaluate', 'source': source})['value']

    # The render and DOM timers cover synchronous work. Read the native
    # counters in the next evaluation to include the worker's final flush.
    calls = Counter()
    service = page = 0
    original = javascript.Bridge.call
    send = session.page.command

    def counted(bridge, request):
        nonlocal service
        start = perf_counter_ns()
        calls[request[0]] += 1
        result = original(bridge, request)
        service += perf_counter_ns() - start
        return result

    def timed_page(op, *args):
        nonlocal page
        if op in ('begin', 'commit', 'abort'):
            return send(op, *args)
        start = perf_counter_ns()
        result = send(op, *args)
        page += perf_counter_ns() - start
        return result

    if profile:
        evaluate('__readBridge()')
        command = dict(command, source='__stages.begin(); ' + command['source'] + '; __stages.end()')
    def run():
        start_cpu = cpu_ns(session)
        start = perf_counter_ns()
        result = session.run(command)
        elapsed = perf_counter_ns() - start
        return result, elapsed, cpu_ns(session) - start_cpu

    if profile:
        with patch.object(javascript.Bridge, 'call', counted), patch.object(session.page, 'command', timed_page):
            result, elapsed, cpu = run()
    else:
        result, elapsed, cpu = run()
    if result.get('promisePending'):
        raise ValueError('pending render')
    sample = dict(elapsed=elapsed, cpu=cpu, writes=result['writes'])
    if profile:
        sample.update(result['value'])
        sample.update(bridge=evaluate('__readBridge()'), calls=dict(calls), service=service, page=page)
    return sample


def main(cpu_ns):
    mode = sys.argv[1]
    if mode not in ('--profile', '--control', '--pure'):
        raise ValueError('invalid benchmark mode')
    if mode != '--control':
        javascript.ENGINE = javascript.ENGINE.with_name('certus_profile')
    if mode == '--profile':
        javascript.BOOT = Probes()
    with Session(js=True) as session:
        for line in sys.stdin.buffer:
            command = json.loads(line)
            source = command.get('source')
            if source in OPERATIONS:
                value = measure(session, command, mode == '--profile', cpu_ns)
            else:
                result = session.run(command)
                if result.get('promisePending'):
                    raise ValueError('pending result')
                value = result.get('value')
            print(json.dumps({'value': value}), flush=True)
