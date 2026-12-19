const assert = require('node:assert/strict');
const {test} = require('node:test');
const {schedule, sizes, trial, verify} = require('./scale.cjs');
const {frameworks} = require('./perf.cjs');

test('every size runs independently and each pair reverses across rounds', () => {
  assert.deepEqual(sizes, [64, 128, 256, 512, 1024]);
  for (let round = 1; round <= 21; round++) {
    assert.equal(schedule(round).length, 45);
    for (const size of sizes) for (const framework of frameworks) {
      const engines = r => schedule(r).filter(t => t.framework === framework && t.size === size).map(t => t.engine);
      assert.deepEqual(engines(round).sort(), ['after', 'before', 'chromium']);
      assert.deepEqual(engines(round).slice(0, 2), engines(round - 1).slice(0, 2).reverse());
    }
  }
});

test('validation catches identity loss beyond the first 64 labels', async () => {
  const labels = Array.from({length: 65}, (_, i) => String(i));
  let calls = 0;
  await assert.rejects(verify(async () => {
    if (++calls === 1) return 65;
    if (calls === 2) return labels.slice(0, 64).map(label => [label, true]);
    return [['64', false]];
  }, {labels}), assert.AssertionError);
  assert.equal(calls, 3);
});

for (const framework of ['vue', 'preact']) {
  test(framework + ' renders and updates a 128-row list in one turn per edit', async () => {
    const result = await trial('after', framework, 128);
    assert.deepEqual(Object.keys(result.ns), ['mount', 'insert', 'remove']);
  });
}

test('an isolated 128-row mount gets its own request budget', () => {
  const {trace} = require('./scale-calls.cjs');
  for (const framework of frameworks) {
    const row = trace(framework, 128);
    assert.equal(row.size, 128);
    assert.equal(row.operation, 'mount');
    assert.equal(row.attempts, Object.values(row.calls).reduce((a, b) => a + b));
    if (row.blocked) {
      assert.equal(framework, 'react');
      assert.equal(row.attempts, 129);
    } else assert.ok(row.attempts <= 128);
  }
});
