const {test} = require('node:test');
const assert = require('node:assert/strict');
const {trace, current, order} = require('./bridge.cjs');
const {plan} = require('./spa.cjs');

test('untimed inbox counters separate application, observation and isolation requests', async () => {
  const counts = await trace(plan(4800), current);
  assert.equal(counts.application['set-text'], 12);
  assert.equal(counts.application['edit-many'], 6);
  assert.equal(counts.application.append, undefined);
  assert.equal(counts.application.remove, undefined);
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

test('CPU controls alternate order and exclude both warm-ups', async () => {
  const {pairs} = require('./bridge-cpu.cjs');
  const rows = await pairs(plan(240), current, 2);
  assert.deepEqual(rows.map(r => r.first), ['before', 'after']);
  for (const row of rows) for (const key of ['before', 'after']) {
    assert.ok(row[key].adapter > 0 && row[key].children > 0);
  }
});

test('edit traces compare every ordered command and transaction boundary', () => {
  const {expand} = require('./bridge.cjs');
  const turns = [{writes: 4, requests: [['edit-many', 2, 2, 3, 7, 9, 3], ['text', 2]]},
    {writes: 2, requests: [['append-many', 8, 1, 5]]}];
  assert.deepEqual(expand(turns), [
    {writes: 4, requests: [['remove', 2, 3], ['remove', 2, 7], ['append', 2, 9], ['append', 2, 3], ['text', 2]]},
    {writes: 2, requests: [['append', 8, 1], ['append', 8, 5]]},
  ]);
  for (const request of [['edit-many', 2, 0, 3], ['edit-many', 1, 2, 3],
    ['append-many', 8, -1], ['append-many', 1, ...Array(33).fill(3)]]) {
    assert.throws(() => expand([{requests: [request]}]), assert.AssertionError);
  }
});

test('the follow-up has eight adjacent pairs at 16 workers only', () => {
  const {repeatRounds, repeatOrder} = require('./bridge.cjs');
  assert.equal(repeatRounds, 8);
  for (let i = 0; i < repeatRounds; i++) {
    const rows = repeatOrder(i);
    assert.deepEqual(rows.map(t => t.width), [16, 16]);
    assert.deepEqual(rows.map(t => t.version), i % 2 ? ['before', 'after'] : ['after', 'before']);
  }
});
