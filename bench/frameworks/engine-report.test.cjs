const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {report, validate} = require('./engine-report.cjs');
const archive = require('./engines.json');

test('the engine tables reproduce all paired sessions from raw measurements', () => {
  assert.equal(report(archive), fs.readFileSync(__dirname + '/engine-results.md', 'utf8'));
});

test('engine report rejects incomplete schedules, changed effects, and invalid samples', () => {
  for (const change of [
    data => data.trials.pop(),
    data => data.trials.reverse(),
    data => data.trials[0].engine = data.trials[1].engine,
    data => data.trials[0].samples.mount.calls++,
    data => data.trials[0].samples.setup.writes++,
    data => data.trials[0].samples.start.cpu = 0,
    data => data.trials[0].samples.mount.ns = -1,
    data => data.trials[0].samples.start.rssKiB = 1,
    data => delete data.trials[0].samples.mount.pssKiB,
    data => delete data.trials.find(t => t.edit === 'rotate').samples.front3,
    data => delete data.runtime['js/dom.js'],
  ]) {
    const data = structuredClone(archive);
    change(data);
    assert.throws(() => validate(data), assert.AssertionError);
  }
});
