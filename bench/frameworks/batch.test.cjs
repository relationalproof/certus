const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {batch, verify, run} = require('./batch.cjs');

test('the offline batch CLI runs independent full inbox jobs on reused workers', () => {
  const input = plan(4800);
  assert.ok(run(input, 6, batch(input, 6), 2) > 0);
});

test('batch checks accept out-of-order replies and reject crossed jobs or missing edits', () => {
  const input = plan(240);
  function reply(line) {
    const result = value => ({value, budget: 0});
    return {line, results: [result(line), ...input.loads.map(result), result(null),
      ...input.steps.flatMap(step => [result(null), result(step.expected)]), result(line)]};
  }
  const output = rows => rows.map(r => JSON.stringify(r)).join('\n');
  verify(input, 2, output([reply(2), reply(1)]));
  for (const edit of [r => r.line++, r => r.results.at(-1).value++,
    r => r.results.at(-2).value = {}, r => r.results[1].promisePending = true]) {
    const row = reply(1);
    edit(row);
    assert.throws(() => verify(input, 2, output([row, reply(2)])), assert.AssertionError);
  }
});

test('the published whole-command timings cover three rotations of the same batch', () => {
  const data = require('./batch.json');
  const fs = require('node:fs');
  const doc = fs.readFileSync(__dirname + '/../../transport/BATCH.md', 'utf8');
  const {digest} = require('./spa-bench.cjs');
  const input = plan(4800);
  assert.equal(data.fixture, digest(input));
  assert.equal(data.jobs, 96);
  assert.equal(data.bytes, Buffer.byteLength(batch(input, data.jobs)));
  assert.equal(data.trials.length, 9);
  const widths = [4, 16, 32];
  for (const [i, trial] of data.trials.entries()) {
    assert.equal(trial.round, Math.floor(i / 3));
    assert.equal(trial.width, widths[(i + trial.round) % 3]);
    assert.ok(Number.isSafeInteger(trial.elapsed) && trial.elapsed > 0);
  }
  for (const width of widths) {
    const times = data.trials.filter(t => t.width === width).map(t => t.elapsed);
    const rate = times.length * data.jobs * 1e9 / times.reduce((a, b) => a + b);
    const cells = [width, ...times.map(n => (n / 1e9).toFixed(3)), rate.toFixed(2)];
    assert.ok(doc.includes('| ' + cells.join(' | ') + ' |'));
  }
});
