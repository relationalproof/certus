const {test} = require('node:test');
const assert = require('node:assert/strict');
const {modes} = require('./pool.cjs');
const {widths} = require('./concurrency.cjs');
const {plan} = require('./spa.cjs');
const {schedule, growth} = require('./sustained.cjs');

test('each lifecycle appears first, second and third once per width', () => {
  for (const width of widths) {
    const orders = [0, 1, 2].map(n => schedule(n).filter(t => t.width === width).map(t => t.mode));
    for (const row of orders) assert.deepEqual(new Set(row), new Set(modes));
    for (const i of [0, 1, 2]) assert.deepEqual(new Set(orders.map(r => r[i])), new Set(modes));
  }
});

test('memory checkpoints follow repeated verified jobs on occupied workers', async () => {
  const {samples} = await growth(plan(240), 'reuse', [1, 3]);
  assert.deepEqual(samples.map(t => t.count), [1, 3]);
  assert.ok(samples.every(t => t.pssKiB > 0));
});
