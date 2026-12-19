const assert = require('node:assert/strict');
const fs = require('node:fs');
const {test} = require('node:test');
const {validate, report} = require('./sibling-report.cjs');

const samples = [require('./siblings.json'), require('./sibling-first-cpu.json'),
  require('./sibling-cpu.json'), require('./sibling-trace.json'), require('./placement.json'),
  require('./sibling-repeat.json')];

test('archived walks, index trials, and placement probes reproduce the published tables', () => {
  assert.equal(report(...samples), fs.readFileSync(__dirname + '/sibling-results.md', 'utf8'));
});

test('sibling report rejects missing pairs, repeated inputs, inconsistent counters, and invalid clocks', () => {
  for (const change of [
    ([walk]) => walk.cases[0].samples_ns.pop(),
    ([walk]) => walk.cases[2].samples_ns[0].before.forward = 0,
    ([, first]) => first.trials[0].cpu.insert = -1,
    ([,, final]) => final.before = final.runtime['js/dom.js'],
    ([,,, trace]) => trace.final.mount.rebuilds++,
    ([,,,, react]) => react.counts[0].visits++,
    ([,,,, react]) => react.counts[0].requests++,
    ([,,,, react]) => react.trials.pop(),
    ([,,,, react]) => react.trials[0].bridge++,
    ([,,,, react]) => react.trials.find(t => t.mode === 'timed').search = Number.MAX_SAFE_INTEGER,
    ([,,,, react]) => react.trials.find(t => t.mode === 'timed').calls++,
    (data) => data[5] = data[2],
  ]) {
    const data = structuredClone(samples);
    change(data);
    assert.throws(() => validate(...data), assert.AssertionError);
  }
});
