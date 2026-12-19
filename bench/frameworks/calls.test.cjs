const {test} = require('node:test');
const assert = require('node:assert/strict');
const {frameworks, sizes} = require('./perf.cjs');
const {profile} = require('./calls.cjs');
const saved = require('./calls.json');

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
    const previous = check(saved[name]);
    const current = check(profile(name));
    assert.deepEqual(current.slice(0, previous.length), previous);
  });
}
