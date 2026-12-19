const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {compare, report, validate} = require('./reorder-report.cjs');
const arena = require('./reorder-native.json');
const data = require('./reorder-scale.json');

test('paired counts retain round order, including ties', () => {
  assert.deepEqual(compare([2, 3, 1], [2, 1, 3], 1), ['2.000 / 3.000', '2.000 / 3.000', '1.00×', '1 / 1 / 1']);
});

test('all paired trials use the original framework workload and reproduce the tables', () => {
  const previous = require('./scale-replay.json');
  for (const key of ['versions', 'bundles', 'playwright', 'node', 'python']) {
    assert.deepEqual(data[key], previous[key]);
  }
  const host = 'bazel-bin/parse/certus_html';
  for (const key of Object.keys(previous.runtime)) {
    if (key !== host) assert.equal(data.runtime[key], previous.runtime[key]);
  }
  assert.equal(data.trials.length, 945);
  for (const t of data.trials) {
    if (t.engine === 'chromium') assert.equal(t.version, '145.0.7632.6');
  }
  assert.equal(report(arena, data), fs.readFileSync(path.join(__dirname, 'reorder-results.md'), 'utf8'));
});

test('reject construction timings, unmatched binaries, incomplete pairs and partial renders', () => {
  assert.throws(() => validate({...arena, operation: 'append'}, data));
  assert.throws(() => validate(arena, {...data, before: 'unrelated'}));
  const missing = structuredClone(arena);
  missing.cases[0].samples_ns.pop();
  assert.throws(() => validate(missing, data));
  const reversed = structuredClone(data);
  [reversed.trials[1], reversed.trials[0]] = [reversed.trials[0], reversed.trials[1]];
  assert.throws(() => validate(arena, reversed));
  const blocked = structuredClone(data);
  const row = blocked.trials.find(t => t.engine === 'after');
  row.blocked = 'remove';
  row.error = 'DOM call limit exceeded (JS context reset)';
  delete row.ns.remove;
  assert.throws(() => validate(arena, blocked));
});
