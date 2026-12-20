const assert = require('node:assert/strict');
const {test} = require('node:test');
const {counts, rounds, schedule, warm} = require('./cache-throughput.cjs');
const {widths, modes} = require('./local-cache.cjs');
const {run} = require('./batch-cache.cjs');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');

test('each cache mode runs in each position per width and size', () => {
  const trials = [...schedule()];
  assert.equal(trials.length, 54);
  for (const count of counts) for (const width of widths) {
    const rows = trials.filter(t => t.count === count && t.width === width);
    const orders = Array.from({length: rounds}, (_, r) => rows.filter(t => t.round === r).map(t => t.mode));
    for (const order of orders) assert.deepEqual(new Set(order), new Set(modes));
    for (const i of modes.keys()) assert.deepEqual(new Set(orders.map(o => o[i])), new Set(modes));
  }
});

test('warm window waits for the last first job and excludes drain', () => {
  const t = {count: 8, width: 2, laneJobs: [5, 3], finished: [2, 5, 6, 13, 15, 9, 12, 18]};
  assert.equal(warm(t), null);
  assert.deepEqual(warm(t, 2), {start: 9, end: 13, count: 2, elapsed: 4});
  assert.deepEqual(warm(t, 5), {start: 12, end: 13, count: 1, elapsed: 1});
  assert.throws(() => warm(t, 6), assert.AssertionError);
});

test('the dispatcher records completion offsets on one clock for every worker', () => {
  const t = run(plan(tickets), 'local', 2, 'sustained', 12);
  assert.equal(t.finished.length, 12);
  let i = 0;
  for (const n of t.laneJobs) {
    let prev = 0;
    for (let j = 0; j < n; j++, i++) {
      assert.ok(t.finished[i] - t.durations[i] >= prev);
      assert.ok(t.finished[i] <= t.elapsed);
      prev = t.finished[i];
    }
  }
});
