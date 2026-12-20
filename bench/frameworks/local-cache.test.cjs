const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {run} = require('./batch-cache.cjs');
const {widths, modes, rounds, schedule} = require('./local-cache.cjs');

test('each width sees all six orders of the local and shared controls', () => {
  const trials = [...schedule()];
  assert.equal(trials.length, 42);
  for (const width of widths) {
    const orders = Array.from({length: rounds}, (_, round) => trials
      .filter(t => t.kind === 'timed' && t.width === width && t.round === round).map(t => t.mode));
    for (const order of orders) assert.deepEqual(new Set(order), new Set(modes));
    assert.equal(new Set(orders.map(order => order.join())).size, rounds);
  }
});

test('each occupied local worker compiles four times and reuses its own objects', () => {
  const input = plan(tickets);
  const timed = run(input, 'local', 2, 'timed', 6);
  assert.equal(timed.durations.length, 6);
  assert.equal(timed.laneJobs[0] + timed.laneJobs[1], 6);
  assert.deepEqual(timed.lanes.map(c => c.misses), [4, 4]);
  assert.equal(timed.lanes[0].hits + timed.lanes[1].hits, 16);
  const held = run(input, 'local', 2, 'memory', 2);
  assert.equal(held.processes, 7);
  assert.ok(held.lanes.every(c => c.sealedBytes > 0 && c.sealedBytes === timed.lanes[0].sealedBytes));
  assert.equal(held.cache, undefined);
});
