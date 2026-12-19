const assert = require('node:assert/strict');
const {test} = require('node:test');
const {listPlan} = require('./list.cjs');
const {order, frameworks, engines, measureList} = require('./perf.cjs');

test('rotate the first framework and alternate the paired engines', () => {
  for (let i = 0; i < 6; i++) {
    const trial = order(i);
    assert.equal(trial.length, 6);
    assert.equal(trial[0].framework, frameworks[i % 3]);
    for (const framework of frameworks) {
      const pair = n => order(n).filter(row => row.framework === framework).map(row => row.engine);
      assert.deepEqual(pair(i), pair(i + 1).reverse());
      assert.deepEqual(pair(i).sort(), [...engines].sort());
      assert.equal(trial.findIndex(row => row.framework === framework) % 2, 0);
    }
  }
});

test('only completed, checked list edits have timings', async () => {
  const plan = listPlan('vue', 8);
  const expected = plan.operations[0].expected;
  const error = 'DOM call limit exceeded (JS context reset)';
  const result = await measureList(async source => {
    if (source === plan.inspect) return expected;
    if (source === plan.operations[1].source) throw Error(error);
  }, 'vue', 8);
  assert.deepEqual(Object.keys(result.ns), ['mount']);
  assert.equal(result.blocked, 'insert');
  assert.equal(result.error, error);
  await assert.rejects(measureList(async () => null, 'vue', 8), /vue 8 mount/);
  await assert.rejects(measureList(async source => {
    if (source === plan.inspect) throw Error(error);
  }, 'vue', 8), /DOM call limit/);
  await assert.rejects(measureList(async source => {
    if (source === plan.operations[0].source) throw Error('timeout');
  }, 'vue', 8), /timeout/);
});
