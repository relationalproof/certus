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
