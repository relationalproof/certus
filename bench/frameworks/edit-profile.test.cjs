const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {current, traceJob} = require('./bridge.cjs');
const {plan} = require('./spa.cjs');
const {variants, cap, measure, schedule, editSizes, rounds} = require('./edit-profile.cjs');

test('each cap occupies each position once in the control and profile runs', () => {
  for (const mode of ['control', 'profile']) {
    const orders = Array.from({length: rounds}, (_, i) =>
      schedule(i).filter(t => t.mode === mode).map(t => t.variant));
    for (const index of variants.keys()) {
      assert.deepEqual(new Set(orders.map(o => o[index])), new Set(variants));
    }
    assert.equal(new Set(orders.flatMap(o => o.slice(1).map((v, i) => o[i] + '/' + v))).size, 12);
  }
});

test('the benchmark changes just the sibling queue limit', () => {
  const source = fs.readFileSync(current, 'utf8');
  assert.equal(cap(source, 32), source);
  assert.equal(cap(source, 8).replace('edits.length === 9', 'edits.length === 33'), source);
  assert.throws(() => cap(source + source, 8));
});

test('Rattle CPU is sampled on the target list and matches its edit histogram', async () => {
  const input = plan(4800);
  const {turns} = await traceJob(input, current);
  const parent = turns.flatMap(t => t.requests).find(r => r[0] === 'edit-many')[1];
  const expected = editSizes(turns, parent);
  const {samples} = await measure(input, current, parent, 'profile', 1, 1, 2);
  for (const p of samples[0].profiles) {
    assert.equal(p.calls, turns.flatMap(t => t.requests).length);
    assert.deepEqual(Object.keys(p.edits), Object.keys(expected));
    for (const [size, [count, wall, cpu, max]] of Object.entries(p.edits)) {
      assert.equal(count, expected[size]);
      assert.ok(wall >= max && max > 0 && cpu >= 0 && p.page >= wall);
    }
  }
});

test('each mixed lane runs each cap once and every window includes four lanes per cap', () => {
  const {assignments, width} = require('./edit-profile.cjs');
  const runs = Array.from({length: rounds}, (_, r) => assignments(r, width));
  for (const run of runs) {
    for (const v of variants) assert.equal(run.filter(x => x === v).length, 4);
  }
  for (const i of runs[0].keys()) assert.deepEqual(new Set(runs.map(run => run[i])), new Set(variants));
});
