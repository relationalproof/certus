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

const {schedule, trial, widths, rounds} = require('./pool-profile.cjs');

test('each width gets balanced adjacent profile and control pairs', () => {
  const orders = Array.from({length: rounds}, (_, r) => schedule(r));
  for (const width of widths) {
    const pairs = orders.map(order => {
      const index = order.findIndex(t => t.width === width);
      assert.notEqual(index, -1);
      assert.equal(order[index + 1].width, width);
      return order.slice(index, index + 2).map(t => t.mode).join('/');
    });
    for (const order of ['control/profile', 'profile/control']) {
      assert.equal(pairs.filter(pair => pair === order).length, rounds / 2);
    }
  }
});

test('only measured profile jobs carry counters, in per-lane completion order', async () => {
  for (const mode of ['control', 'profile']) {
    const run = await trial(plan(240), {width: 2, mode}, 1, 6);
    assert.equal(run.samples.flatMap(lane => lane.durations).length, 6);
    assert.ok(run.driver.cpu > 0 && run.driver.wait >= 0);
    for (const lane of run.samples) {
      assert.deepEqual(lane.failures, []);
      if (mode === 'control') assert.equal(lane.profiles, undefined);
      else assert.equal(lane.profiles.length, lane.durations.length);
    }
  }
});
