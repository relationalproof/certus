const assert = require('node:assert/strict');
const fs = require('node:fs');
const {frameworks} = require('./perf.cjs');
const {sizes} = require('./scale.cjs');
const {validatePairs} = require('./scale-report.cjs');
const {stats} = require('./report.cjs');

function validate(arena, data) {
  assert.equal(arena.operation, 'reorder');
  for (const sample of [arena, data]) {
    assert.equal(sample.warmups, 1);
    assert.equal(sample.rounds, 21);
  }
  validatePairs(arena, data);
  for (const row of data.trials) assert.equal(row.blocked, undefined);
}

function compare(before, after, divisor) {
  const format = samples => stats(samples).map(n => (n / divisor).toFixed(3)).join(' / ');
  const counts = [0, 0, 0];
  for (const [i, value] of after.entries()) counts[1 + Math.sign(value - before[i])]++;
  return [format(before), format(after), (stats(before)[0] / stats(after)[0]).toFixed(2) + '×',
    counts.join(' / ')];
}

function report(arena, data) {
  validate(arena, data);
  const lines = ['# Paired subtree move timings', '',
    'See the [method](../REORDER.md), [native samples](reorder-native.json), and [framework samples](reorder-scale.json).',
    '', 'Times show median / nearest-rank p95. The ratio divides the before median by the after median. ' +
    'The counts compare the new build with the baseline in each of 21 pairs.',
    '', '## Native sibling moves in microseconds', '',
    '| Rows | Before | After | Ratio | Faster / tied / slower |',
    '| ---: | ---: | ---: | ---: | ---: |'];
  const tableRow = cells => lines.push('| ' + cells.join(' | ') + ' |');
  for (const row of arena.cases) {
    const samples = key => row.samples_ns.map(pair => pair[key]);
    tableRow([row.rows, ...compare(samples('before'), samples('after'), 1000)]);
  }
  return lines.concat(frameworkTables(data)).join('\n') + '\n';
}

function frameworkTables(data) {
  const lines = [];
  const tableRow = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const names = {preact: 'Preact', vue: 'Vue', react: 'React'};
  const operations = {mount: 'Mount', insert: 'Move and insert', remove: 'Remove'};
  for (const f of frameworks) {
    lines.push('', '## ' + names[f] + ' in milliseconds', '',
      '| Rows | Operation | Certus before | Certus after | Ratio | Faster / tied / slower | Chromium |',
      '| ---: | --- | ---: | ---: | ---: | ---: | ---: |');
    for (const size of sizes) {
      // validateTrials checks that filtering by engine leaves matching round order.
      const rows = data.trials.filter(t => t.framework === f && t.size === size);
      for (const [op, label] of Object.entries(operations)) {
        const ns = engine => rows.filter(t => t.engine === engine).map(t => t.ns[op]);
        const chrome = stats(ns('chromium')).map(n => (n / 1e6).toFixed(3)).join(' / ');
        tableRow([size, label, ...compare(ns('before'), ns('after'), 1e6), chrome]);
      }
    }
  }
  return lines;
}

module.exports = {report, validate, compare, frameworkTables};
if (require.main === module) {
  const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
  process.stdout.write(report(read(process.argv[2]), read(process.argv[3])));
}
