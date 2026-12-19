const assert = require('node:assert/strict');
const fs = require('node:fs');
const {sizes} = require('./scale.cjs');
const {frameworks} = require('./perf.cjs');
const {order} = require('./cache-cpu.cjs');
const {stats} = require('./report.cjs');
const {validateTrials} = require('./scale-report.cjs');
const {compare, frameworkTables} = require('./reorder-report.cjs');

const loops = ['splice', 'maps', 'chunks'];

function validate(cache, data) {
  for (const sample of [cache, data]) {
    assert.equal(sample.operation, 'cache');
    assert.equal(sample.warmups, 1);
    assert.equal(sample.rounds, 21);
  }
  assert.equal(cache.sha256.before, data.before);
  assert.equal(cache.sha256.after, data.runtime['js/dom.js']);
  assert.notEqual(cache.sha256.before, cache.sha256.after);
  assert.deepEqual(data.sizes, sizes);
  assert.deepEqual(cache.cases.map(row => row.rows), sizes);
  for (const row of cache.cases) {
    assert.equal(row.samples_ns.length, cache.rounds);
    row.samples_ns.forEach((sample, i) => {
      const offset = (i + 1) % loops.length;
      const order = loops.slice(offset).concat(loops.slice(0, offset));
      const pair = i % 2 ? ['after', 'before'] : ['before', 'after'];
      assert.deepEqual(Object.keys(sample), order.concat(pair));
      for (const n of Object.values(sample)) assert.ok(Number.isSafeInteger(n) && n > 0);
    });
  }
  validateTrials(data);
  for (const t of data.trials) assert.equal(t.blocked, undefined);
}

function validateCpu(data, pinned) {
  assert.match(pinned.affinity, /^\d+$/);
  assert.deepEqual(pinned.sizes, [1024]);
  for (const key of ['before', 'rounds', 'warmups', 'bundles', 'versions', 'node', 'python']) {
    assert.deepEqual(pinned[key], data[key]);
  }
  for (const [file, hash] of Object.entries(data.runtime)) {
    if (!['bench/frameworks/cache.py', 'bench/frameworks/worker.py'].includes(file)) {
      assert.equal(pinned.runtime[file], hash);
    }
  }
  validateCpuTrials(pinned);
}

function validateCpuTrials(pinned) {
  let i = 0;
  for (let round = 1; round <= pinned.rounds; round++) {
    for (const expected of order(round)) {
      const t = pinned.trials[i++];
      assert.ok(t, 'missing scheduled trial');
      assert.equal(t.round, round);
      assert.deepEqual({engine: t.engine, framework: t.framework, size: t.size}, expected);
      assert.equal(t.blocked, undefined);
      assert.equal(t.error, undefined);
      for (const clock of [t.cpu, t.ns]) {
        assert.deepEqual(Object.keys(clock), ['mount', 'insert', 'remove']);
        for (const n of Object.values(clock)) assert.ok(Number.isSafeInteger(n) && n > 0);
      }
    }
  }
  assert.equal(pinned.trials.length, i);
}

function report(cache, data, pinned) {
  validate(cache, data);
  validateCpu(data, pinned);
  const lines = ['# QuickJS child list timings', '',
    'See the [method](../CACHE.md), [QuickJS samples](cache.json), and [framework samples](cache-scale.json), and [pinned samples](cache-cpu.json).',
    '', 'Times show median / nearest-rank p95 across 21 rounds. Ratios divide the before median by the after median. ' +
    'Counts compare the two Certus versions within each round.',
    '', '## Isolated JavaScript loops in microseconds', '',
    '| Rows | Per-child splice | WeakMap updates | Grouped splice |',
    '| ---: | ---: | ---: | ---: |'];
  const tableRow = cells => lines.push('| ' + cells.join(' | ') + ' |');
  for (const row of cache.cases) {
    const times = key => stats(row.samples_ns.map(s => s[key])).map(n => (n / 1000).toFixed(3)).join(' / ');
    tableRow([row.rows, ...loops.map(times)]);
  }
  lines.push('', '## Live DOM moves in milliseconds', '',
    '| Rows | Before | After | Ratio | Faster / tied / slower |',
    '| ---: | ---: | ---: | ---: | ---: |');
  for (const row of cache.cases) {
    const times = key => row.samples_ns.map(s => s[key]);
    tableRow([row.rows, ...compare(times('before'), times('after'), 1e6)]);
  }
  lines.push(...frameworkTables(data));
  const names = {preact: 'Preact', vue: 'Vue', react: 'React'};
  const operations = {mount: 'Mount', insert: 'Move and insert', remove: 'Remove'};
  for (const [clock, label] of [['cpu', 'QuickJS CPU time'], ['ns', 'Elapsed time']]) {
    lines.push('', '## ' + label + ' in milliseconds at 1,024 rows on CPU ' + pinned.affinity, '',
      '| Framework | Operation | Before | After | Ratio | Faster / tied / slower |',
      '| --- | --- | ---: | ---: | ---: | ---: |');
    for (const f of frameworks) for (const [op, action] of Object.entries(operations)) {
      const times = engine => pinned.trials.filter(t => t.framework === f && t.engine === engine)
        .map(t => t[clock][op]);
      tableRow([names[f], action, ...compare(times('before'), times('after'), 1e6)]);
    }
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, validate, validateCpu, validateCpuTrials};
if (require.main === module) {
  const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
  process.stdout.write(report(read(process.argv[2]), read(process.argv[3]), read(process.argv[4])));
}
