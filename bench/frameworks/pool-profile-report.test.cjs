const {test} = require('node:test');
const assert = require('node:assert/strict');
const {split, groups} = require('./pool-profile-report.cjs');

const profile = {
  open: 3, evaluate: 101, finish: 6, exchange: 80, host: 20, bridge: 60, service: 40, page: 30,
  jsCpu: 15, bridgeCpu: 5, pythonCpu: 8, pageCpu: 4, jsWait: 7, pythonWait: 0, pageWait: 6, calls: 1,
};

test('subtract nested intervals once, keeping scheduler times separate', () => {
  assert.deepEqual(split(120, profile), {
    ...profile, ns: 120, driver: 10, lifecycle: 9, adapter: 1, transactions: 20, worker: 20,
    transfer: 20, handling: 10, jsOther: 10,
  });
  for (const change of [{finish: 17}, {host: 22}, {bridge: 81}, {service: 61}, {page: 41},
    {bridgeCpu: 16}, {calls: 0}, {jsWait: -1}, {pythonCpu: NaN}, {pageWait: 0.5}]) {
    assert.throws(() => split(120, {...profile, ...change}), assert.AssertionError);
  }
});

test('slowest five percent keep their own counters across lanes and runs', () => {
  const lane = durations => ({durations, profiles: durations.map(ns => ({...profile, jsWait: ns - 100}))});
  const [all, slow] = groups([{samples: [lane([130]), lane(Array(18).fill(120))]},
    {samples: [lane([140, 125])]}]);
  assert.equal(all.length, 21);
  assert.deepEqual(slow.map(row => [row.ns, row.jsWait]), [[140, 40], [130, 30]]);
});
