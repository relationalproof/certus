const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {validate, split, memory, report} = require('./local-cache-report.cjs');
const data = require('./local-cache.json');
const repeat = require('./local-cache-repeat.json');

test('both local cache measurements reproduce the published tables', () => {
  assert.equal(report(data, repeat), fs.readFileSync(__dirname + '/local-cache-results.md', 'utf8'));
  assert.throws(() => report(data, data), assert.AssertionError);
  const changed = structuredClone(repeat);
  changed.runtime['bench/frameworks/cache_worker.py'] = '0'.repeat(64);
  assert.throws(() => report(data, changed), assert.AssertionError);
});

test('split the first request per worker even with uneven scheduling', () => {
  const trial = {laneJobs: [2, 1, 3], width: 3, count: 6, elapsed: 16, durations: [1, 2, 3, 4, 5, 6]};
  assert.deepEqual(split(trial), {first: [1, 3, 4], later: [2, 5, 6]});
  assert.throws(() => split({...trial, elapsed: 14}), assert.AssertionError);
});

test('count sealed objects once for a shared cache and once per worker for local caches', () => {
  const pssKiB = {dispatcher: 4, python: 8, children: 4};
  const cache = {sealedBytes: 4096};
  assert.equal(memory({pssKiB}).total, 16384);
  assert.equal(memory({pssKiB, cache}).total, 20480);
  assert.equal(memory({pssKiB, lanes: [cache, cache]}).total, 24576);
});

test('reject incomplete batches, incorrect lane counts and missing or mixed cache events', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.localCapacity++,
    d => d.trials[0].laneJobs.pop(),
    d => d.trials[0].lanes = [],
    d => d.trials.at(-1).processes++,
    (d, t) => t.lanes.pop(),
    (d, t) => t.cache = t.lanes[0],
    (d, t) => t.laneJobs[0]++,
    (d, t) => t.lanes[0].hits--,
    (d, t) => t.lanes[0].misses++,
    (d, t) => t.lanes[0].fallbacks++,
    (d, t) => t.lanes[0].waits++,
    (d, t) => t.lanes[0].evictions++,
    (d, t) => t.lanes[0].peak = d.localCapacity + 1,
    (d, t) => t.lanes[0].sealedBytes--,
  ]) {
    const copy = structuredClone(data);
    change(copy, copy.trials.find(t => t.mode === 'local'));
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});
