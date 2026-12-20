const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const {report, validate} = require('./startup-report.cjs');
const initial = require('./startup-14.json');
const repeat = require('./startup-6.json');

test('both startup tables reproduce from raw timings and the pinned inbox trace', () => {
  assert.equal(report(initial, repeat), fs.readFileSync(__dirname + '/startup-results.md', 'utf8'));
});

test('reject missing jobs, mixed modes, invalid clocks, false hits and changed effects', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.trials[1].mode = 'cached',
    d => d.trials[0].frames = [],
    d => d.trials[0].elapsed = 0,
    d => d.traces.bundles = 'other',
    d => d.sourceBytes[1]++,
    (d, p) => p.turns[2][0] = 1,
    (d, p) => p.frames[0].pop(),
    (d, p) => p.frames[1][1] = 0,
    (d, p) => p.frames[4][1]++,
    (d, p) => p.frames[5][1] = 11,
    (d, p) => p.pssKiB = 0,
    d => d.trials.find(t => t.mode === 'profile-source').frames[3][1] = 1,
  ]) {
    const data = structuredClone(initial);
    change(data, data.trials.find(t => t.mode === 'profile-cached'));
    assert.throws(() => validate(data), assert.AssertionError);
  }
});

test('repeats require distinct CPUs and identical worker binaries', () => {
  assert.throws(() => report(initial, initial), assert.AssertionError);
  const copy = structuredClone(repeat);
  copy.runtime['bazel-bin/js/certus_startup'] = 'a'.repeat(64);
  assert.throws(() => report(initial, copy), assert.AssertionError);
});
