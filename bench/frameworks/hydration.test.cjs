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
