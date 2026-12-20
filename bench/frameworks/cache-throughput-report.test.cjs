const {test} = require('node:test');
const assert = require('node:assert/strict');
const {validateTimeline, compare, sustained, prefixes} = require('./cache-throughput-report.cjs');

const sample = {
  count: 8, width: 2, laneJobs: [4, 4], elapsed: 26,
  finished: [3, 8, 13, 21, 6, 10, 17, 24], durations: [2, 3, 4, 6, 4, 2, 5, 6],
};

test('pool warm completions over elapsed wall time, including jobs already in flight', () => {
  const slower = {...sample, finished: sample.finished.map(n => 2 * n), elapsed: 52};
  // Windows (6, 17] and (12, 34] both include 4 completions.
  const s = sustained([sample, slower], 2);
  assert.deepEqual(s, {rate: 8e9 / 33, count: 8, rates: [4e9 / 11, 4e9 / 22], median: 3.5, p95: 5});
  assert.deepEqual(compare(s, {...s, rates: [...s.rates].reverse()}), {change: 0, wins: 1});
});

test('concurrent workers may overlap, but jobs on a single worker cannot', () => {
  validateTimeline(sample);
  for (const change of [
    t => t.finished.pop(),
    t => t.finished[0] = 1,
    t => t.finished[1] = 5,
    t => t.finished[1] = 7.5,
    t => t.finished[7] = t.elapsed + 1,
  ]) {
    const t = structuredClone(sample);
    change(t);
    assert.throws(() => validateTimeline(t), assert.AssertionError);
  }
});

test('checkpoints use completion order and include startup but exclude teardown', () => {
  const second = {...sample, finished: sample.finished.map(n => n + 8), elapsed: 40};
  assert.deepEqual(prefixes([sample, second], 4), [
    {count: 4, rate: 8e9 / 28, rates: [4e9 / 10, 4e9 / 18]},
    {count: 8, rate: 16e9 / 56, rates: [8e9 / 24, 8e9 / 32]},
  ]);
  assert.deepEqual(sample.finished, [3, 8, 13, 21, 6, 10, 17, 24]);
});
