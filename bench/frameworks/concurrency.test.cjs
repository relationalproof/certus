const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {trial, schedule, widths, engines} = require('./concurrency.cjs');

test('rounds rotate widths, alternate paired order, and cover every target exactly once', () => {
  for (let n = 1; n <= 21; n++) {
    const rows = schedule(n);
    assert.equal(rows.length, widths.length * 2);
    assert.equal(rows[0].width, widths[n % widths.length]);
    for (const width of widths) {
      const order = r => schedule(r).filter(t => t.width === width).map(t => t.engine);
      assert.deepEqual(new Set(order(n)), new Set(engines));
      assert.deepEqual(order(n), order(n - 1).reverse());
    }
  }
});

test('two live Certus process trees finish the same validated inbox workload', async () => {
  const result = await trial(plan(240), {engine: 'quickjs', width: 2});
  assert.equal(result.sessions.length, 2);
  for (const row of result.sessions) {
    assert.equal(row.failure, undefined);
    assert.ok(row.ready > 0 && row.ready <= result.released && result.released < row.done);
  }
  assert.equal(result.tree.processes, 6);
  assert.ok(result.tree.pssKiB > 0);
});
