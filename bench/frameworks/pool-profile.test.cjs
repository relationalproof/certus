const {test} = require('node:test');
const assert = require('node:assert/strict');
const {slot} = require('./pool.cjs');
const {plan} = require('./spa.cjs');

test('a complete profile covers nested bridge calls and resets after retirement', async () => {
  const input = plan(4800);
  const profiles = [];
  const lane = slot('pool', 0, record => profiles.push(record));
  try {
    const broken = structuredClone(input);
    broken.steps[0].source = 'throw Error("stop")';
    assert.deepEqual(await lane.run(broken), {stage: 'hydrate', cause: 'runtime'});
    assert.equal(profiles.length, 0);
    for (let i = 0; i < 2; i++) {
      const start = process.hrtime.bigint();
      assert.equal(await lane.run(input), null);
      const elapsed = Number(process.hrtime.bigint() - start);
      const row = profiles[i];
      assert.ok(row.open + row.evaluate + row.finish <= elapsed);
      assert.ok(row.exchange + row.host <= row.evaluate);
      assert.ok(row.exchange >= row.bridge && row.bridge >= row.service && row.service >= row.page);
      assert.ok(row.calls > 0 && row.page > 0 && row.host > 0);
      assert.ok(row.jsCpu > row.bridgeCpu && row.pythonCpu > 0 && row.pageCpu > 0);
      assert.ok(row.jsWait >= 0 && row.pythonWait >= 0 && row.pageWait >= 0);
    }
    assert.equal(profiles[0].calls, profiles[1].calls);
  } finally {
    await lane.close();
  }
});

test('pool probes cannot change the lifecycle under study', () => {
  for (const mode of ['fresh', 'reuse']) assert.throws(() => slot(mode, 0, () => {}));
});
