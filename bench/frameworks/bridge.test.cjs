const {test} = require('node:test');
const assert = require('node:assert/strict');
const {trace, current, order} = require('./bridge.cjs');
const {plan} = require('./spa.cjs');

test('untimed inbox counters separate application, observation and isolation requests', async () => {
  const counts = await trace(plan(4800), current);
  assert.equal(counts.application['set-text'], 12);
  assert.equal(counts.application.append, 40);
  assert.equal(counts.application.remove, 40);
  assert.ok(counts.application['lookup-text'] > 0 && counts.checks['lookup-text'] > 0);
  assert.equal(counts.isolation['set-attr'], 1);
  assert.ok(Object.values(counts.checks).reduce((a, b) => a + b, 0) < 168);
});

test('baseline and new DOM alternate order within each width', () => {
  for (const width of [4, 16, 32]) {
    const pairs = [0, 1, 2, 3].map(r => order(r).filter(t => t.width === width).map(t => t.version));
    for (const pair of pairs) assert.deepEqual([...pair].sort(), ['after', 'before']);
    assert.equal(pairs.filter(pair => pair[0] === 'after').length, 2);
  }
});
