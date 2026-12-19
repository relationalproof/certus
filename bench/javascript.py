"""End-to-end local session operations. One fresh JS process per evaluation."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transport.session import Session

COUNT = 101
CSS = 'main a[href]'
OPS = {
    'query': {'action': 'query', 'selector': CSS},
    'js_constant': {'action': 'evaluate', 'source': '6 * 7'},
    'js_query': {'action': 'evaluate', 'source': f'document.querySelectorAll("{CSS}").length'},
    'js_edit': {'action': 'evaluate', 'source': """
        const p = document.getElementById('out');
        p.textContent = p.textContent === 'old' ? 'new' : 'old';
        p.textContent"""},
}


def run(rows):
    body = '<main><p id="out">old</p>' + '<p><span>some text</span></p>' * rows
    body += '<a href="/doc">Docs</a>' * 16 + '</main>'
    with Session(js='fresh') as s:
        info = s.run({'action': 'load', 'html': body})
        samples = {name: [] for name in OPS}
        for i in range(COUNT + 1):
            s.run({'action': 'snapshot'})
            for name, op in OPS.items():
                start = perf_counter_ns()
                result = s.run(op)
                elapsed = perf_counter_ns() - start
                expected = {'query': 16, 'js_constant': 42, 'js_query': 16,
                            'js_edit': 'new' if i % 2 == 0 else 'old'}
                if result.get('total', result.get('value')) != expected[name]:
                    raise RuntimeError(f"incorrect result for {name}")
                if name == 'js_edit' and result['writes'] != 1:
                    raise RuntimeError("edit missing")
                if i:
                    samples[name].append(elapsed)
        if not s.run({'action': 'snapshot'})['markdown'].startswith('old'):
            raise RuntimeError("snapshot mismatch")
    report = dict(rows=rows, nodes=info['nodes'], bytes=len(body))
    for name, times in samples.items():
        report[name] = dict(median_ms=median(times)/1e6, p95_ms=sorted(times)[95]/1e6, samples_ns=times)
        print(info['nodes'], name, report[name]['median_ms'], report[name]['p95_ms'])
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='.work/javascript-results.json')
    args = ap.parse_args()
    subprocess.run([ROOT / 'build.sh', '--js'], check=True)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  quickjs='2026-06-04', count=COUNT, pages=[run(rows) for rows in (16, 1024)])
    path = ROOT / args.out
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
