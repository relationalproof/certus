const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {report, validate, summarize} = require('./batch-cache-report.cjs');
const data = require('./batch-cache.json');
const repeat = require('./batch-cache-repeat.json');

test('both sets of batch results reproduce independently of the local host', () => {
  assert.equal(report(data, repeat), fs.readFileSync(__dirname + '/batch-cache-results.md', 'utf8'));
  assert.throws(() => report(data, data), assert.AssertionError);
  const altered = structuredClone(repeat);
  altered.runtime['js/dom.js'] = '0'.repeat(64);
  assert.throws(() => report(data, altered), assert.AssertionError);
});

test('validate all samples, cache events, process counts and interval bounds', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.trials[0].durations.pop(),
    d => d.trials[0].durations[0] = d.trials[0].elapsed,
    d => d.trials[0].childrenCpu = 0,
    d => d.trials[0].cache = {},
    d => d.trials[1].cache.misses++,
    d => d.trials[1].cache.hits--,
    d => d.trials[1].cache.peak = d.capacity + 1,
    d => d.trials[1].cache.failures++,
    d => d.trials[1].cache.evictions++,
    d => d.trials.at(-1).pssKiB.children = 0,
    d => d.trials.at(-1).processes--,
  ]) {
    const copy = structuredClone(data);
    change(copy);
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});

test('rates include all elapsed time and percentiles pool raw job samples', () => {
  const first = Array.from({length: 100}, (_, i) => i + 1);
  const summary = summarize([first, first.map(n => n + 100)].map((durations, i) => ({
    durations, elapsed: (1 + i) * 1e9, dispatcherCpu: 100, childrenCpu: 200, count: 100,
  })));
  assert.deepEqual(summary, {rates: [100, 50], rate: 200 / 3, median: 100.5, p95: 190, p99: 198, cpu: 3, driver: 1});
});
