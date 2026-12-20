const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {current, traceJob} = require('./bridge.cjs');
const {pairs} = require('./bridge-cpu.cjs');

test('the inbox hydrates from one child tree, with the two outer tags still read directly', async () => {
  const input = plan(tickets);
  const {turns} = await traceJob(input, current);
  assert.deepEqual(turns[4].requests.filter(([op]) => ['tag', 'children', 'child-tree'].includes(op)),
    [['tag', 4], ['child-tree', 4], ['tag', 3]]);
  const [trial] = await pairs(input, current, 1, 'hydration_worker.py');
  for (const {hydrate: h} of [trial.before, trial.after]) {
    for (const n of [h.wall, h.quickjs, h.adapter, h.rattle]) assert.ok(Number.isSafeInteger(n) && n > 0);
  }
});

test('published hydration traces and all 40 alternating CPU pairs reproduce', () => {
  const {report} = require('./hydration.cjs');
  const fs = require('node:fs');
  const data = require('./hydration.json');
  assert.equal(report(data), fs.readFileSync(__dirname + '/hydration-results.md', 'utf8'));
  for (const change of [
    d => d.turns.after[4].requests[1][1]++,
    d => d.turns.before[4].requests[3][1]++,
    d => d.turns.after[4].epoch++,
    d => d.turns.after[10].writes++,
    d => d.turns.after[11].requests.reverse(),
    d => d.trials[0].first = 'after',
    d => d.trials[1].before.hydrate.quickjs = 0,
    d => d.trials.pop(),
  ]) {
    const copy = structuredClone(data);
    change(copy);
    assert.throws(() => report(copy), assert.AssertionError);
  }
});
