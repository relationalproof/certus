const {test} = require('node:test');
const assert = require('node:assert/strict');
const {order, trial} = require('./continuous.cjs');
const {effects, cycles} = require('./engines.cjs');

test('uninterrupted rotation sessions preserve host effects and cumulative clocks', async () => {
  const rows = [];
  for (const {engine} of order(1)) {
    const samples = await trial({engine, size: 64});
    rows.push(effects(samples));
    assert.equal(samples.back5.writes, 1);
    assert.equal(samples.front5.writes, 63);
    assert.equal(Object.keys(samples).length, 5 + 2 * cycles);
    let previous = {ns: 0, cpu: 0};
    for (const sample of Object.values(samples)) {
      assert.ok(sample.ns > previous.ns && sample.cpu > previous.cpu);
      previous = sample;
    }
  }
  assert.deepEqual(rows[0], rows[1]);
});
