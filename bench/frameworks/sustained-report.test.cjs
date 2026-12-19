const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {report, summarize, validate} = require('./sustained-report.cjs');

test('pooled percentiles use nearest rank and rates retain the cost of failures', () => {
  const durations = Array.from({length: 100}, (_, i) => 100 - i);
  const summary = summarize([
    {elapsed: 2e9, samples: [{durations: durations.slice(0, 75), failures: []}]},
    {elapsed: 3e9, samples: [{durations: [999, ...durations.slice(75)], failures: [{job: 0}]}]},
  ]);
  assert.equal(summary.attempts, 101);
  assert.equal(summary.failed, 1);
  assert.equal(summary.rate, 20);
  assert.deepEqual(summary.latency, [50.5, 95, 99]);
  assert.deepEqual(summarize([{elapsed: 99, samples: [{durations: [99], failures: [{job: 0}]}]}]).latency, []);
});

test('the sustained report reproduces the published tables from per-job measurements', () => {
  const data = require('./sustained.json');
  assert.equal(report(data, require('./long-run.json')), fs.readFileSync(__dirname + '/sustained-results.md', 'utf8'));
});

test('reject incomplete runs, invalid lifecycle timings, and duplicate failures', () => {
  for (const edit of [
    d => d.trials.reverse(),
    d => d.trials.pop(),
    d => d.trials[0].samples.pop(),
    d => d.trials[0].samples[0].durations = [1],
    d => d.trials[0].samples[0].durations[0] = d.trials[0].elapsed,
    d => d.trials[0].elapsed = d.targetNs - 1,
    d => d.trials[0].prepare = 100,
    d => d.trials[1].before = 0,
    d => d.trials[1].samples[0].failures = Array(2).fill({job: 0, cause: 'runtime', stage: 'open'}),
    d => d.growth[2].samples.pop(),
    d => d.growth[1].samples[0].count++,
    d => d.fixture = 'changed',
  ]) {
    const data = structuredClone(require('./sustained.json'));
    edit(data);
    assert.throws(() => validate(data), assert.AssertionError);
  }
});

test('the longer comparison requires the same application, clocks and worker count', () => {
  const data = require('./sustained.json');
  for (const edit of [
    d => d.fixture = 'changed',
    d => d.runtime['bench/frameworks/pool_worker.py'] = 'changed',
    d => d.trials[0].width--,
    d => d.trials[0].elapsed = 29999999999,
    d => d.trials[1].samples.forEach(t => t.durations = [1]),
  ]) {
    const followup = structuredClone(require('./long-run.json'));
    edit(followup);
    assert.throws(() => validate(data, followup), assert.AssertionError);
  }
});
