const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const {report, validate} = require('./spa-report.cjs');
const data = require('./spa.json');

test('the published inbox tables reproduce all sessions and match the expected observations', () => {
  assert.equal(report(data), fs.readFileSync(__dirname + '/spa-results.md', 'utf8'));
});

test('the inbox report rejects missing trials, mismatches, and invalid samples', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.trials.reverse(),
    d => d.trials[0].observed = 'changed',
    d => d.fixtures[0].sha256 = 'changed',
    d => d.fixtures[1].counts.hydrate.writes++,
    d => d.fixtures[1].counts.next.calls++,
    d => d.trials[0].ns.submit = 0,
    d => delete d.trials[0].ns.invalid,
    d => d.trials[0].tree.pssKiB = -1,
    d => d.trials.find(t => t.engine === 'chromium').chromium = '1.2',
  ]) {
    const copy = structuredClone(data);
    change(copy);
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});
