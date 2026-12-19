const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan, sizes} = require('./spa.cjs');
const {engines, schedule, digest} = require('./spa-bench.cjs');
const {checkSchedule} = require('./execution-report.cjs');
const {stats} = require('./report.cjs');

const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const labels = {
  start: 'Cold start', noop: 'Evaluate 1', react: 'Load React', 'react-dom': 'Load React DOM',
  setup: 'Prepare inbox', hydrate: 'Hydrate', search: 'Search', filter: 'Filter open',
  next: 'Next page', star: 'Star first ticket', invalid: 'Reject empty note',
  type: 'Type note', submit: 'Submit note', previous: 'Previous page',
  return: 'Return to edited page', empty: 'Search with no matches', clear: 'Clear search',
};
const init = ['start', 'react', 'react-dom', 'setup', 'hydrate'];
const actions = Object.keys(labels).slice(init.length + 1);
const groups = {
  'Start through hydration': init, 'Eleven interactions': actions, 'Full session': [...init, ...actions],
};

function validate(data) {
  assert.match(data.affinity, /^\d+$/);
  assert.match(data.v8, /^\d+\./);
  assert.deepEqual(data.sizes, sizes);
  for (const file of ['bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js', 'js/dom.js',
    'transport/javascript.py', 'bench/frameworks/spa.cjs', 'bench/frameworks/spa-bench.cjs',
    'bench/frameworks/engine_worker.py', 'bench/frameworks/v8-worker.cjs']) {
    assert.match(data.runtime[file], /^[0-9a-f]{64}$/);
  }
  assert.deepEqual(data.fixtures.map(f => f.size), sizes);
  const expected = new Map();
  for (const {size, sha256, counts} of data.fixtures) {
    const input = plan(size);
    assert.equal(sha256, digest(input));
    // JSON records the field order returned by inspectInbox. The independent
    // expected states were assembled in a different order.
    const snapshots = {};
    for (const {name, expected: state} of input.steps) {
      const {controls, retained, rows, summary, query, filter, draft, status} = state;
      snapshots[name] = {controls, retained, rows, summary, query, filter, draft, status};
      assert.deepEqual(snapshots[name], state);
    }
    expected.set(size, digest(snapshots));
    assert.deepEqual(Object.keys(counts), Object.keys(labels).slice(2));
    for (const {calls, writes} of Object.values(counts)) {
      assert.ok(Number.isSafeInteger(calls) && calls >= 0 && calls <= 128);
      assert.ok(Number.isSafeInteger(writes) && writes >= 0);
    }
    assert.equal(counts.hydrate.writes, 0);
    assert.equal(counts.star.writes, 1);
    assert.equal(counts.submit.writes, 2);
    assert.deepEqual(counts, data.fixtures[0].counts);
  }
  let browser;
  checkSchedule(data, schedule, row => {
    assert.equal(row.observed, expected.get(row.size));
    assert.deepEqual(Object.keys(row.ns), Object.keys(labels));
    Object.values(row.ns).forEach(positive);
    positive(row.tree.pssKiB);
    positive(row.tree.processes);
    if (row.engine === 'chromium') {
      assert.match(row.chromium, /^\d+\./);
      browser ??= row.chromium;
      assert.equal(row.chromium, browser);
    } else {
      assert.equal(row.chromium, undefined);
      assert.equal(row.tree.processes, 3);
    }
  });
}

function report(data) {
  validate(data);
  const lines = ['# React inbox results', '',
    '[Method](../SPA.md) · [All sessions and bridge counts](spa.json)', '',
    'Cells show median / nearest-rank p95 over 21 rounds. Time is elapsed milliseconds. ' +
    'Totals sum phases within each session and exclude the no-op, observations, memory sampling, and teardown. ' +
    'The last column counts rounds in which each engine had the lowest value, followed by ties.'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  for (const size of sizes) {
    const trials = engines.map(engine => data.trials.filter(t => t.size === size && t.engine === engine));
    const summary = (name, read, divisor = 1e6) => {
      const values = trials.map(group => group.map(read));
      const wins = [0, 0, 0, 0];
      for (let i = 0; i < data.rounds; i++) {
        const paired = values.map(v => v[i]);
        const min = Math.min(...paired);
        wins[paired.indexOf(min) === paired.lastIndexOf(min) ? paired.indexOf(min) : 3]++;
      }
      const cells = values.map(v => stats(v).map(n => (n / divisor).toFixed(3)).join(' / '));
      row([name, ...cells, wins.join(' / ')]);
    };
    lines.push('', '## ' + size.toLocaleString('en-US') + ' tickets', '',
      '| Phase | QuickJS | Node V8 | Chromium | Lowest Q / V / C / ties |',
      '| --- | ---: | ---: | ---: | ---: |');
    for (const [label, phases] of Object.entries(groups)) {
      summary(label, t => phases.reduce((n, key) => n + t.ns[key], 0));
    }
    for (const [phase, label] of Object.entries(labels)) summary(label, t => t.ns[phase]);
    summary('Final process tree PSS (MiB)', t => t.tree.pssKiB, 1024);
  }
  lines.push('', '## Certus bridge activity', '',
    'Both dataset sizes and both Certus workers produced the same counts in separate sessions.', '',
    '| Phase | Requests | Connected writes |', '| --- | ---: | ---: |');
  for (const [key, {calls, writes}] of Object.entries(data.fixtures[0].counts)) row([labels[key], calls, writes]);
  return lines.join('\n') + '\n';
}

module.exports = {report, validate};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))));
