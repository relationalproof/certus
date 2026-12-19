const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan, sizes} = require('./spa.cjs');
const {schedule, engines, trace} = require('./spa-bench.cjs');

test('each engine occupies every trial position seven times for each inbox size', () => {
  const rounds = Array.from({length: 21}, (_, i) => schedule(i + 1));
  for (const size of sizes) {
    const groups = rounds.map(rows => rows.filter(t => t.size === size));
    for (const group of groups) assert.deepEqual(new Set(group.map(t => t.engine)), new Set(engines));
    for (const engine of engines) for (const i of [0, 1, 2]) {
      assert.equal(groups.filter(group => group[i].engine === engine).length, 7);
    }
  }
});

test('SPA bridge traces agree on hydration, local edits, and submission', async () => {
  const input = plan(240);
  const counts = await trace(input, 'quickjs');
  assert.deepEqual(counts, await trace(input, 'v8'));
  assert.equal(counts.hydrate.writes, 0);
  assert.equal(counts.star.writes, 1);
  assert.equal(counts.submit.writes, 2);
  for (const sample of Object.values(counts)) assert.ok(sample.calls <= 128);
});
