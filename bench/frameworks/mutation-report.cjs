const assert = require('node:assert/strict');
const fs = require('node:fs');
const {frameworks} = require('./perf.cjs');
const {schedule, sizes} = require('./scale.cjs');
const {stats} = require('./report.cjs');

const operations = ['mount', 'insert', 'remove'];
const names = {preact: 'Preact', vue: 'Vue', react: 'React', after: 'Certus', chromium: 'Chromium'};

function validate(data, calls) {
  assert.equal(data.rounds, 21);
  assert.equal(data.warmups, 1);
  assert.deepEqual(data.sizes, sizes);
  const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
  let index = 0;
  for (let round = 1; round <= data.rounds; round++) {
    for (const expected of schedule(round)) {
      if (expected.engine === 'before') continue;
      const row = data.trials[index++];
      assert.ok(row);
      const {engine, framework, size} = row;
      assert.equal(row.round, round);
      assert.deepEqual({engine, framework, size}, expected);
      assert.equal(row.blocked, undefined);
      assert.equal(row.error, undefined);
      assert.deepEqual(Object.keys(row.ns), operations);
      Object.values(row.ns).forEach(positive);
    }
  }
  assert.equal(index, data.trials.length);
  assert.deepEqual(calls.map(c => [c.framework, c.size, c.operation]),
    frameworks.flatMap(f => sizes.flatMap(s => operations.map(op => [f, s, op]))));
  for (const row of calls) {
    assert.equal(row.blocked, undefined);
    const counts = Object.values(row.calls);
    counts.forEach(positive);
    positive(row.attempts);
    assert.equal(row.attempts, counts.reduce((a, b) => a + b, 0));
    assert.ok(row.attempts <= 128);
  }
}

function report(data, calls) {
  validate(data, calls);
  const lines = ['# Batched list edits', '',
    'See the [method and findings](../MUTATIONS.md), [timings](scale-replay.json), and [request trace](scale-replay-calls.json).',
    '', 'Each cell shows the median / nearest-rank p95 in milliseconds across 21 verified trials.',
    '', '| Framework | Rows | Engine | Mount | Move and insert | Remove |',
    '| --- | ---: | --- | ---: | ---: | ---: |'];
  const format = values => stats(values).map(n => (n / 1e6).toFixed(3)).join(' / ');
  for (const f of frameworks) for (const size of sizes) {
    for (const engine of ['after', 'chromium']) {
      const rows = data.trials.filter(t => t.framework === f && t.size === size && t.engine === engine);
      const cells = operations.map(op => format(rows.map(t => t.ns[op])));
      lines.push('| ' + [names[f], size, names[engine], ...cells].join(' | ') + ' |');
    }
  }
  lines.push('', '## Untimed Certus request counts', '',
    'Each operation has its own 128-request budget. The last two columns count the append-many requests included in the totals.',
    '', '| Framework | Rows | Mount | Move and insert | Remove | Mount batches of appends | Move and insert batches of appends |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: |');
  for (const f of frameworks) for (const size of sizes) {
    const rows = calls.filter(c => c.framework === f && c.size === size);
    const batches = rows.slice(0, 2).map(c => c.calls['append-many'] || 0);
    lines.push('| ' + [names[f], size, ...rows.map(c => c.attempts), ...batches].join(' | ') + ' |');
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, validate};
if (require.main === module) {
  const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
  process.stdout.write(report(read(process.argv[2]), read(process.argv[3])));
}
