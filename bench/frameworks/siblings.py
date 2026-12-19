"""Measure complete sibling walks with the same QuickJS thread CPU clock."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from transport import javascript
from transport.session import Session

SIZES = [64, 128, 256, 512, 1024]
PROFILE = javascript.ENGINE.with_name('certus_profile')
SETUP = """
const box = document.querySelector('main'), rows = box.childNodes;
function walk(reverse) {
  const start = __cpuNs();
  let node = reverse ? box.lastChild : box.firstChild;
  for (let i = 0; i < rows.length; i++) {
    if (node !== rows[reverse ? rows.length - 1 - i : i]) throw Error('wrong sibling');
    node = reverse ? node.previousSibling : node.nextSibling;
  }
  const elapsed = __cpuNs() - start;
  if (node !== null) throw Error('wrong end');
  return elapsed;
}
__readBridge();
rows.length
"""
MOVE = """
box.insertBefore(rows.at(-1), rows[0]);
rows.unshift(rows.pop());
__readBridge().calls
"""


def sample(boot, size):
    with patch.object(javascript, 'ENGINE', PROFILE), patch.object(javascript, 'BOOT', boot), Session(js=True) as s:
        s.load('about:blank', b'<main>' + b'<i></i>' * size + b'</main>')

        def evaluate(source):
            return s.run(dict(action='evaluate', source=source))['value']

        if evaluate(SETUP) != size:
            raise ValueError('unexpected initial length')
        times = dict(first=evaluate('walk(false)'), forward=evaluate('walk(false)'),
                     backward=evaluate('walk(true)'))
        if evaluate('__readBridge().calls') or evaluate(MOVE) != 1:
            raise ValueError('unexpected navigation traffic')
        times['edited'] = evaluate('walk(false)')
        calls = evaluate('__readBridge().calls')
        if calls or min(times.values()) < 0:
            raise ValueError(f'invalid walk on {boot} size={size} calls={calls} {times}')
        if not evaluate("const host = document.querySelectorAll('main > i'); "
                        "host.length === rows.length && host.every((n,i) => n === rows[i])"):
            raise ValueError('wrong host order')
        return times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    boots = {'before': args.before.resolve(), 'after': javascript.BOOT}
    hashes = {name: sha256(path.read_bytes()).hexdigest() for name, path in boots.items()}
    if hashes['before'] == hashes['after']:
        parser.error('supply distinct DOM scripts')
    rounds = 1 if args.smoke else 21
    data = dict(utc=datetime.now(timezone.utc).isoformat(), cpu=args.cpu, sha256=hashes,
                worker=sha256(PROFILE.read_bytes()).hexdigest(), rounds=rounds, warmups=1, cases=[])
    for size in SIZES:
        pairs = []
        for i in range(rounds + 1):
            order = ['before', 'after'] if i % 2 else ['after', 'before']
            pair = {name: sample(boots[name], size) for name in order}
            if any(min(walks.values()) == 0 for walks in pair.values()):
                raise ValueError(f'no CPU clock advance at size={size}, round={i}, measurements={pair}')
            if i:
                pairs.append(pair)
        data['cases'].append(dict(rows=size, samples_ns=pairs))
        print(size, 'forward walk (ms)', [median(p[k]['forward'] for p in pairs) / 1e6 for k in boots])
    output = ROOT / '.work' / ('siblings-smoke.json' if args.smoke else 'siblings.json')
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    main()
