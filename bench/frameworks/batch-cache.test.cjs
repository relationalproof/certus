const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {widths, modes, schedule, rounds, run} = require('./batch-cache.cjs');

test('all widths occupy each position and both modes lead twice', () => {
  const orders = Array.from({length: rounds}, (_, r) => schedule(r));
  for (const [i, width] of widths.entries()) {
    assert.deepEqual(new Set(orders.map(o => o[2 * i].width)), new Set(widths));
    const pairs = orders.map(o => o.filter(row => row.width === width).map(row => row.mode));
    assert.ok(pairs.every(pair => pair.length === 2 && new Set(pair).size === 2));
    assert.equal(pairs.filter(p => p[0] === modes[0]).length, 2);
  }
});

test('the real batch cache serves one copy of each large input across two workers', () => {
  const input = plan(tickets);
  const row = run(input, 'cached', 2, 'timed', 5);
  assert.equal(row.durations.length, 5);
  assert.equal(row.cache.misses, 4);
  assert.equal(row.cache.waits + row.cache.hits, 16);
  const memory = run(input, 'cached', 2, 'memory', 2);
  assert.equal(memory.processes, 7);
  assert.ok(Object.values(memory.pssKiB).every(n => n > 0));
  assert.equal(memory.cache.peak, row.cache.peak);
});
