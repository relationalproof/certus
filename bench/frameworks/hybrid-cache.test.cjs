const assert = require('node:assert/strict');
const {test} = require('node:test');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {run} = require('./batch-cache.cjs');
const {widths} = require('./local-cache.cjs');
const {counts} = require('./cache-throughput.cjs');
const {schedule, rounds, modes} = require('./hybrid-cache.cjs');

test('all modes occupy every position and follow every other mode once', () => {
  const trials = [...schedule()];
  assert.equal(trials.length, 104);
  for (const width of widths) for (const count of counts) {
    const rows = trials.filter(t => t.width === width && t.count === count);
    const orders = Array.from({length: rounds}, (_, r) => rows.filter(t => t.round === r).map(t => t.mode));
    for (const order of orders) assert.deepEqual(new Set(order), new Set(modes));
    for (const i of modes.keys()) assert.deepEqual(new Set(orders.map(o => o[i])), new Set(modes));
    const pairs = orders.flatMap(o => o.slice(1).map((m, i) => o[i] + '/' + m));
    assert.equal(new Set(pairs).size, 12);
  }
});

test('hybrid workers retain one shared file per script and query only on their own misses', () => {
  const input = plan(tickets);
  const t = run(input, 'hybrid', 2, 'sustained', 8);
  assert.equal(t.cache.misses, 4);
  assert.equal(t.cache.hits + t.cache.waits, 4);
  assert.equal(t.lanes[0].hits + t.lanes[1].hits, 24);
  const hybrid = run(input, 'hybrid', 2, 'memory', 2);
  const local = run(input, 'local', 2, 'memory', 2);
  const shared = run(input, 'memfd', 2, 'memory', 2);
  assert.deepEqual([hybrid.descriptors, local.descriptors, shared.descriptors], [12, 8, 4]);
  assert.equal(hybrid.objectSizes.length, 4);
  assert.deepEqual(hybrid.objectSizes, shared.objectSizes);
  assert.deepEqual(local.objectSizes, shared.objectSizes.flatMap(n => [n, n]));
});
