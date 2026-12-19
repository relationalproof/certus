const assert = require('node:assert/strict');
const fs = require('node:fs');
const {test} = require('node:test');
const {report, summarize, validate} = require('./concurrency-report.cjs');

test('rates divide successful completions by batch time and retain the cost of failures', () => {
  const second = 1e9;
  const result = summarize([
    {released: second, sessions: [
      {ready: 1, done: 2 * second},
      {ready: 2, done: 3 * second, failure: {stage: 'submit', cause: 'timeout'}},
    ], tree: null},
    {released: 2 * second, sessions: [
      {ready: second, done: 3 * second}, {ready: second, done: 5 * second},
    ], tree: {pssKiB: 4096}},
  ]);
  assert.equal(result.attempts, 4);
  assert.equal(result.failures, 1);
  assert.equal(result.perSecond, 3 / 8);
  assert.equal(result.activePerSecond, 3 / 5);
  assert.deepEqual(result.interactions, [second, second, 3 * second]);
  assert.deepEqual(result.memory, [4096]);
  const failed = summarize([{released: 100, sessions: [{done: 99, failure: true}], tree: null}]);
  assert.equal(failed.perSecond, 0);
  assert.equal(failed.activePerSecond, null);
  assert.deepEqual(failed.elapsed, []);
});

test('the raw concurrency archive reproduces all published tables', () => {
  const data = require('./concurrency.json');
  assert.equal(report(data), fs.readFileSync(__dirname + '/concurrency-results.md', 'utf8'));
});

test('failed batches retain all attempts without presenting partial memory measurements', () => {
  const data = structuredClone(require('./concurrency.json'));
  const t = data.trials.find(t => t.engine === 'quickjs' && t.width === 4);
  t.tree = null;
  t.sessions[0] = {done: 1, failure: {stage: 'open', cause: 'runtime'}};
  t.sessions[1] = {ready: 1, done: t.released + 1, failure: {stage: 'search', cause: 'mismatch'}};
  const markdown = report(data);
  assert.match(markdown, /4 \| Certus \| 84 \| 2 \| 2.38%/);
  assert.match(markdown, /4 \| Certus \| search \| mismatch \| 1/);
});

test('reject missing attempts, impossible timestamps, misreported memory and schedule drift', () => {
  for (const edit of [
    d => d.trials.pop(),
    d => d.trials.reverse(),
    d => d.trials[0].sessions.pop(),
    d => d.trials[0].sessions[0].ready = d.trials[0].released + 1,
    d => d.trials[0].sessions[0].done = 0,
    d => d.trials[0].sessions[0].failure = {stage: 'search', cause: 'timeout'},
    d => d.trials[0].tree.pssKiB = 0,
    d => d.trials.find(t => t.engine === 'quickjs').tree.processes--,
    d => d.fixture = 'changed',
  ]) {
    const data = structuredClone(require('./concurrency.json'));
    edit(data);
    assert.throws(() => validate(data), assert.AssertionError);
  }
});
