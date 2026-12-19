const {test} = require('node:test');
const assert = require('node:assert/strict');
const {frameworks, sizes} = require('./perf.cjs');
const {profile} = require('./calls.cjs');
const baseline = require('./calls.json');
const saved = require('./calls-replay.json');

function check(rows) {
  for (const row of rows) {
    assert.equal(row.attempts, Object.values(row.calls).reduce((a, b) => a + b));
    if (row.blocked) {
      assert.equal(row, rows.at(-1));
      assert.equal(row.attempts, 129);
    } else assert.ok(row.attempts <= 128);
  }
  if (!rows.at(-1).blocked) {
    assert.equal(rows.at(-1).size, sizes.at(-1));
    assert.equal(rows.at(-1).operation, 'remove');
  }
  return rows.filter(row => !row.blocked).map(row => [row.size, row.operation]);
}

for (const name of frameworks) {
  test(name + ' completes at least the recorded list operations within the budget', () => {
    const initial = check(baseline[name]);
    const previous = check(saved[name]);
    assert.deepEqual(previous.slice(0, initial.length), initial);
    assert.equal(saved[name].at(-1).operation, 'remove');
    assert.equal(saved[name].at(-1).size, sizes.at(-1));
    const trace = profile(name);
    const current = check(trace);
    // Keep the cache and batch savings without pinning exact call counts.
    const clicks = trace.filter(row => row.operation === 'click').slice(1);
    assert.ok(clicks.every(row => row.attempts <= 4));
    assert.ok(trace.some(row => row.size === 64 && row.operation === 'mount' && row.calls.build));
    assert.deepEqual(current.slice(0, previous.length), previous);
  });
}
