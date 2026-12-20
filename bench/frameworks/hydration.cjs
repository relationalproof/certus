const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {current, traceJob} = require('./bridge.cjs');
const {pairs, rounds} = require('./bridge-cpu.cjs');
const {stats} = require('./report.cjs');

function compare(before, after) {
  assert.equal(before.length, 29);
  assert.equal(before[4].group, 'application');
  const expected = structuredClone(before);
  // Only remove the 27 matched tag/children pairs under the existing root.
  // Preserve every other call, argument, turn boundary and state counter.
  const requests = expected[4].requests;
  assert.deepEqual(requests.slice(0, 2), [['tag', 4], ['children', 4]]);
  const seen = new Set();
  for (let i = 2; i < requests.length; i++) {
    const [op, handle] = requests[i];
    if (op !== 'tag' || handle === 3) continue;
    assert.ok(Number.isInteger(handle) && handle > 4 && handle <= 45 && !seen.has(handle));
    seen.add(handle);
    assert.deepEqual(requests.splice(i--, 2), [['tag', handle], ['children', handle]]);
  }
  assert.equal(seen.size, 27);
  for (const t of expected) for (const r of t.requests) if (r[0] === 'children') r[0] = 'child-tree';
  assert.deepEqual(after, expected);
}

function validate(d) {
  assert.equal(d.rounds, rounds);
  assert.equal(d.warmups, 1);
  assert.equal(d.tickets, tickets);
  assert.equal(d.fixture, digest(plan(tickets)));
  assert.match(d.affinity, /^\d+$/);
  assert.match(d.before, /^[0-9a-f]{64}$/);
  assert.notEqual(d.before, d.runtime['js/dom.js']);
  for (const file of ['js/dom.js', 'transport/javascript.py', 'bazel-bin/parse/certus_html',
    'bazel-bin/js/certus_js', 'bench/frameworks/hydration_worker.py', 'bench/frameworks/hydration.cjs']) {
    assert.match(d.runtime[file], /^[0-9a-f]{64}$/);
  }
  compare(d.turns.before, d.turns.after);
  assert.equal(d.trials.length, rounds);
  for (const [i, t] of d.trials.entries()) {
    assert.equal(t.first, i % 2 ? 'after' : 'before');
    for (const {adapter, children, hydrate: h} of [t.before, t.after]) {
      for (const n of [adapter, children, h.adapter, h.quickjs, h.rattle, h.wall]) {
        assert.ok(Number.isSafeInteger(n) && n > 0);
      }
      assert.ok(h.adapter <= adapter && h.quickjs + h.rattle <= children + 2000);
    }
  }
}

function report(d) {
  validate(d);
  const out = ['# Hydration on one logical CPU', '',
    'See [methods and interpretation](../HYDRATION.md). All durations are in milliseconds.', '',
    '| Requests | Before | After |', '| --- | ---: | ---: |'];
  for (const [label, select] of [['Hydration', ts => [ts[4]]],
    ['Application', ts => ts.filter(t => t.group === 'application')], ['Full job', ts => ts]]) {
    const count = v => select(d.turns[v]).flatMap(t => t.requests).length;
    out.push('| ' + [label, count('before'), count('after')].join(' | ') + ' |');
  }
  out.push('', 'Positive savings favor the subtree read. Each pair ran in alternating order.', '',
    '| Measurement | Median before | Median after | Median paired saving | Pairs faster | p95 before | p95 after |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |');
  const ms = n => (n / 1e6).toFixed(3);
  for (const [label, value] of [
    ['Hydration elapsed', r => r.hydrate.wall],
    ['Hydration CPU', r => r.hydrate.adapter + r.hydrate.quickjs + r.hydrate.rattle],
    ['Hydration Python CPU', r => r.hydrate.adapter],
    ['Hydration QuickJS CPU', r => r.hydrate.quickjs],
    ['Hydration Rattle CPU', r => r.hydrate.rattle],
    ['Full job CPU', r => r.adapter + r.children],
  ]) {
    const [a, b] = ['before', 'after'].map(v => stats(d.trials.map(t => value(t[v]))));
    const savings = d.trials.map(t => value(t.before) - value(t.after));
    out.push('| ' + [label, ms(a[0]), ms(b[0]), ms(stats(savings)[0]),
      savings.filter(n => n > 0).length + '/' + rounds, ms(a[1]), ms(b[1])].join(' | ') + ' |');
  }
  return out.join('\n') + '\n';
}

async function main() {
  if (process.argv[2] === '--report') {
    process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[3]))));
    return;
  }
  const before = path.resolve(process.argv[2]);
  const input = plan(tickets);
  const data = metadata(rounds, ['bridge_cpu.py', 'bridge-cpu.cjs', 'bridge_worker.py', 'bridge.cjs',
    'pool.cjs', 'pool_worker.py', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs',
    'engine_worker.py', 'hydration.cjs', 'hydration_worker.py']);
  assert.match(data.affinity, /^\d+$/, 'pin to a single logical CPU');
  delete data.iterations;
  delete data.sizes;
  data.before = createHash('sha256').update(fs.readFileSync(before)).digest('hex');
  Object.assign(data, {tickets, fixture: digest(input), turns: {}});
  for (const [v, file] of Object.entries({before, after: current})) {
    const {turns} = await traceJob(input, file);
    assert.deepEqual((await traceJob(input, file)).turns, turns);
    data.turns[v] = turns;
  }
  compare(data.turns.before, data.turns.after);
  data.trials = await pairs(input, before, rounds, 'hydration_worker.py');
  save(data, 'hydration', false);
  process.stdout.write(report(data));
}

module.exports = {report, compare};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
