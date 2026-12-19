"""Measure QuickJS child list operations and paired live DOM edits."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from transport import javascript
from transport.session import Session

SIZES = [64, 128, 256, 512, 1024]
SETUP = """
const list = document.querySelector('ul'), refs = list.childNodes;
const items = refs.slice(), parents = new WeakMap();
let connected = new WeakMap();
for (const item of refs) parents.set(item, list);
function rotated(nodes) {
  return nodes.length === refs.length &&
    nodes.every((node, i) => node === refs[(i + refs.length - 1) % refs.length]);
}
refs.length
"""
# These isolated loops model the cache work. Only the live edit cases call
# appendChild, cross the bridge, and change the Rattle tree.
LOOPS = {
    "splice": """for (let i = 0; i < refs.length - 1; i++) {
        const child = refs[i];
        items.splice(items.indexOf(child), 1);
        items.push(child);
    }""",
    "maps": """for (let i = 0; i < refs.length - 1; i++) {
        const child = refs[i];
        parents.set(child, list);
        connected = new WeakMap();
    }""",
    "chunks": """for (let i = 0; i < refs.length - 1; i += 32) {
        const count = Math.min(32, refs.length - 1 - i);
        items.push(...items.splice(items.indexOf(refs[i]), count));
    }""",
}
EDIT = "for (let i = 0; i < refs.length - 1; i++) list.appendChild(refs[i]); void 0"


def sample(boot, size, case):
    with patch.object(javascript, 'BOOT', boot), Session(js=True) as session:
        session.load('about:blank', b'<ul>' + b'<li>x</li>' * size + b'</ul>')

        def evaluate(source):
            return session.run({'action': 'evaluate', 'source': source})

        if evaluate(SETUP)['value'] != size:
            raise ValueError('unexpected initial length')
        source = LOOPS.get(case, EDIT)
        start = perf_counter_ns()
        result = evaluate(source)
        elapsed = perf_counter_ns() - start
        if case in LOOPS:
            check = ('refs.every(item => parents.get(item) === list) && connected instanceof WeakMap'
                     if case == 'maps' else 'rotated(items)')
            writes = 0
        else:
            check = "rotated(list.childNodes) && rotated(document.querySelectorAll('ul > li'))"
            writes = size - 1
        if elapsed <= 0 or result['writes'] != writes or evaluate(check)['value'] is not True:
            raise ValueError(f'invalid {case} observation at {size} rows')
        return elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    boots = {'before': args.before.resolve(), 'after': javascript.BOOT}
    hashes = {key: sha256(path.read_bytes()).hexdigest() for key, path in boots.items()}
    if hashes['before'] == hashes['after'] and not args.smoke:
        parser.error('supply two distinct DOM scripts')
    rounds = 1 if args.smoke else 21
    data = dict(utc=datetime.now(timezone.utc).isoformat(), cpu=args.cpu, sha256=hashes,
                operation='cache', rounds=rounds, warmups=1, cases=[])
    for size in SIZES:
        samples = []
        for i in range(rounds + 1):
            keys = list(LOOPS)
            keys = keys[i % len(keys):] + keys[:i % len(keys)]
            keys += ['before', 'after'] if i % 2 else ['after', 'before']
            row = {k: sample(boots.get(k, javascript.BOOT), size, k) for k in keys}
            if i:
                samples.append(row)
        data['cases'].append(dict(rows=size, samples_ns=samples))
        print(size, 'rows (ms)', {k: round(median(r[k] for r in samples) / 1e6, 3)
                                 for k in [*LOOPS, *boots]}, flush=True)
    output = ROOT / '.work' / ('cache-smoke.json' if args.smoke else 'cache.json')
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    main()
