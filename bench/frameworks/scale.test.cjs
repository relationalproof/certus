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

for (const framework of frameworks) {
  test(framework + ' mounts, inserts and removes at 1024 rows in one turn per edit', async () => {
    const result = await trial('after', framework, 1024);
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
    assert.ok(!row.blocked && row.attempts <= 128);
  }
});

test('the overflow walk rejects missing, extra, and replaced rows', async () => {
  const labels = Array.from({length: 1025}, (_, i) => String(i));
  for (const failure of ['missing', 'extra', 'replaced']) {
    let index = 0;
    await assert.rejects(verify(async source => {
      if (source.startsWith('globalThis.')) return;
      if (source === 'scaleCursor === null') return failure !== 'extra';
      const rows = labels.slice(index, index + 32).map(label => ['li', label, true]);
      index += rows.length;
      if (index === labels.length && failure === 'missing') return [];
      if (index === labels.length && failure === 'replaced') rows[0][2] = false;
      return rows;
    }, {labels}), assert.AssertionError);
    assert.equal(index, 1025);
  }
});
