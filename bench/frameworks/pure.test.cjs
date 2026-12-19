const assert = require('node:assert/strict');
const {test} = require('node:test');
const {loops, pureTrial, schedule} = require('./pure.cjs');

test('the same validated JavaScript loops run without DOM requests on both engines', async () => {
  for (const engine of ['quickjs', 'v8']) {
    const ns = await pureTrial(engine, 128);
    assert.deepEqual(Object.keys(ns), Object.keys(loops));
    for (const duration of Object.values(ns)) assert.ok(duration > 0);
  }
});

test('pure engine order alternates for each size', () => {
  const order = (round, n) => schedule(round).filter(t => t.size === n).map(t => t.engine);
  for (const size of [128, 512, 1024]) {
    assert.deepEqual(order(1, size).sort(), ['quickjs', 'v8']);
    assert.deepEqual(order(1, size), order(2, size).reverse());
  }
});
