const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {validate, report} = require('./ipc-report.cjs');
const data = require('./ipc.json');
const repeat = require('./ipc-repeat.json');

test('the two complete IPC runs reproduce the published tables', () => {
  assert.equal(report(data, repeat), fs.readFileSync(__dirname + '/ipc-results.md', 'utf8'));
  assert.throws(() => report(data, data), assert.AssertionError);
  const changed = structuredClone(repeat);
  changed.runtime['js/batch_fd.h'] = '0'.repeat(64);
  assert.throws(() => report(data, changed), assert.AssertionError);
});

test('reject missing trials, invalid clocks, mixed transports and inconsistent cache totals', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.trials[0].durations.pop(),
    d => d.trials[1].cache.fallbacks++,
    d => d.trials[2].cache.sealedBytes--,
    d => d.trials.at(-1).processes++,
    (d, t) => t.profile[0][0] = 1,
    (d, t) => t.profile.pop(),
    (d, t) => t.profile[0][1].pop(),
    (d, t) => { t.cache.hits--; t.cache.waits++; },
    (d, t, f) => f[1]++,
    (d, t, f) => f[2] = 'unknown',
    (d, t, f) => f[3] = -1,
    (d, t, f) => f[5] = f[4] + 1,
    (d, t, f) => f[8] = 0,
    (d, t, f) => f[10] = -1,
    (d, t, f) => f[11] = 0,
  ]) {
    const copy = structuredClone(data);
    const t = copy.trials.find(t => t.kind === 'profile' && t.mode === 'memfd');
    change(copy, t, t.profile[0][1][0]);
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});
