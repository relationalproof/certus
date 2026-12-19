const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const {validate, validateCpu, report, counts} = require('./bridge-report.cjs');
const data = require('./bridge.json');
const cpu = require('./bridge-cpu.json');

test('published DOM read tables reproduce from job samples and operation counts', () => {
  assert.deepEqual(counts(data, 'before'), [268, 292, 5, 565]);
  assert.deepEqual(counts(data, 'after'), [240, 112, 5, 357]);
  assert.equal(report(data, cpu), fs.readFileSync(__dirname + '/bridge-results.md', 'utf8'));
});

test('incomplete or mixed timing runs and changed write counts are rejected', () => {
  for (const edit of [
    d => d.before = d.runtime['js/dom.js'],
    d => d.trials.pop(),
    d => d.trials.reverse(),
    d => d.trials[0].samples[0].failures.push({job: 0}),
    d => d.trials[0].samples[0].durations[0] = d.trials[0].elapsed + 1,
    d => d.trials[1].elapsed = 1,
    d => d.trials[0].samples[0].profiles = [],
    d => d.counts.after.application.remove--,
    d => d.counts.before.checks.lookup = -1,
    d => d.counts.after.checks.append = 1,
  ]) {
    const copy = structuredClone(data);
    edit(copy);
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});

test('CPU control requires the same fixture and binaries with alternating order', () => {
  for (const edit of [
    c => c.fixture = 'other',
    c => c.affinity = '0-15',
    c => c.runtime['js/dom.js'] = c.before,
    c => c.trials[0].first = 'after',
    c => c.trials[0].before.children = 0,
    c => c.trials.pop(),
  ]) {
    const copy = structuredClone(cpu);
    edit(copy);
    assert.throws(() => validateCpu(data, copy), assert.AssertionError);
  }
});

test('the edit comparison derives counts from equivalent operation streams', () => {
  const edits = require('./edits.json');
  assert.deepEqual(counts(edits, 'before'), [240, 112, 5, 357]);
  assert.deepEqual(counts(edits, 'after'), [167, 112, 5, 284]);
  assert.equal(report(edits, require('./edits-cpu.json'), require('./edits-repeat.json')),
    fs.readFileSync(__dirname + '/edits-results.md', 'utf8'));
});

test('the edit comparison rejects reordered handles and divergent transaction effects', () => {
  const edits = require('./edits.json');
  for (const change of [
    (row, request) => [request[3], request[4]] = [request[4], request[3]],
    (row, request) => request[2]--,
    row => row.writes++,
    row => row.nodes++,
    row => row.epoch++,
    row => row.budget--,
    row => row.requests.pop(),
  ]) {
    const copy = structuredClone(edits);
    const row = copy.turns.after.find(t => t.requests.some(r => r[0] === 'edit-many'));
    change(row, row.requests.find(r => r[0] === 'edit-many'));
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});

test('the repeat keeps the workers, traces, CPU set and measured binaries fixed', () => {
  const baseline = require('./edits.json');
  for (const change of [
    d => d.trials[0].width = 4,
    d => d.trials.pop(),
    d => d.trials.reverse(),
    d => d.affinity = '1',
    d => d.turns.before[0].writes++,
    d => d.runtime['bazel-bin/parse/certus_html'] = '0'.repeat(64),
  ]) {
    const copy = structuredClone(require('./edits-repeat.json'));
    change(copy);
    assert.throws(() => validate(copy, baseline), assert.AssertionError);
  }
});
