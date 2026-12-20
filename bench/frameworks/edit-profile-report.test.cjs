const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {report, validate} = require('./edit-profile-report.cjs');
const single = require('./edit-profile.json');
const mixed = require('./edit-mixed.json');

test('the published report reproduces both schedules including all profile clocks', () => {
  assert.equal(report(single, mixed), fs.readFileSync(path.join(__dirname, 'edit-profile-results.md'), 'utf8'));
});

test('reject changed lane assignments, effects, counts, intervals and failures', () => {
  for (const change of [
    d => d.trials[0].variants.reverse(),
    d => d.versionsDOM[8].effects = '0'.repeat(64),
    d => d.trials[1].samples[0].profiles[0].at(-1)[1][0]--,
    d => d.trials[1].samples[0].profiles[0].at(-1)[1][2] = -1,
    d => d.trials[1].samples[0].profiles[0].at(-1)[1][3] = 0,
    d => d.trials[0].samples[0].failures.push({job: 0}),
    d => d.trials.pop(),
  ]) {
    const data = structuredClone(mixed);
    change(data);
    assert.throws(() => validate(data, true), assert.AssertionError);
  }
});
