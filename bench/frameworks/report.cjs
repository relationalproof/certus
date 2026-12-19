const assert = require('node:assert/strict');
const fs = require('node:fs');
const {order, engines, frameworks} = require('./perf.cjs');
const actions = ['mount', 'insert', 'remove'];

function positive(n) {
  assert.ok(Number.isSafeInteger(n) && n > 0, 'expected a positive integer');
}

function validate(data) {
  positive(data.rounds);
  positive(data.iterations);
  assert.ok(data.sizes.length > 0);
  data.sizes.forEach((size, i) => {
    positive(size);
    if (i) assert.ok(size > data.sizes[i - 1]);
  });
  const pairs = order(0).length;
  assert.equal(data.trials.length, data.rounds * pairs);
  for (const [i, row] of data.trials.entries()) {
    const round = Math.floor(i / pairs) + 1;
    assert.equal(row.round, round);
    assert.deepEqual({engine: row.engine, framework: row.framework}, order(round)[i % pairs]);
    for (const key of ['start', 'load', 'mount', 'firstClick']) positive(row.ns[key]);
    for (const key of ['clicks', 'noops']) {
      assert.equal(row.ns[key].length, data.iterations);
      row.ns[key].forEach(positive);
    }
    for (const sample of [row.ready, row.mounted]) {
      positive(sample.pssKiB);
      positive(sample.processes);
    }
    assert.ok(row.lists.length > 0 && row.lists.length <= data.sizes.length);
    for (const [j, list] of row.lists.entries()) {
      assert.equal(list.size, data.sizes[j]);
      if (list.blocked) {
        assert.equal(row.engine, 'certus');
        assert.equal(list.error, 'DOM call limit exceeded (JS context reset)');
        assert.equal(list, row.lists.at(-1));
        assert.ok(actions.includes(list.blocked));
      }
      const completed = list.blocked ? actions.slice(0, actions.indexOf(list.blocked)) : actions;
      assert.deepEqual(Object.keys(list.ns), completed);
      Object.values(list.ns).forEach(positive);
    }
    if (!row.lists.at(-1).blocked) assert.equal(row.lists.length, data.sizes.length);
  }
}

function stats(values) {
  assert.ok(values.length);
  const sorted = [...values].sort((a, b) => a - b);
  const n = sorted.length;
  return [(sorted[Math.floor((n - 1) / 2)] + sorted[Math.floor(n / 2)]) / 2,
    sorted[Math.ceil(0.95 * n) - 1]];
}

function report(data, replay = false) {
  validate(data);
  const names = {preact: 'Preact', vue: 'Vue', react: 'React', certus: 'Certus', chromium: 'Chromium'};
  const lines = [];
  const table = titles => {
    lines.push('', '| ' + titles.join(' | ') + ' |', '|' + ' --- |'.repeat(titles.length));
  };
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const format = (values, divisor = 1e6) => stats(values).map(v => (v / divisor).toFixed(3)).join(' / ');
  const groups = frameworks.flatMap(f => engines.map(e => [f, e,
    data.trials.filter(t => t.engine === e && t.framework === f)]));
  const title = replay ? 'Framework performance after DOM caching and batching' : 'Framework performance samples';
  const raw = replay ? 'perf-replay.json' : 'perf.json';
  lines.push('# ' + title, '',
    'Each cell shows the median / p95 in milliseconds or MiB. Each framework and engine pair has ' +
    data.rounds + ' fresh sessions. Repeated calls use the median of ' + data.iterations +
    ' samples within each session before computing percentiles across sessions.', '',
    'See the [method and interpretation](../FRAMEWORK-PERFORMANCE.md) and [raw samples](' + raw + ').', '',
    '## Fresh processes and memory');
  table(['Engine', 'Start (ms)', 'Ready PSS (MiB)', 'Mounted PSS (MiB)']);
  for (const e of engines) {
    const trials = data.trials.filter(t => t.engine === e);
    row([names[e], format(trials.map(t => t.ns.start)), ...['ready', 'mounted'].map(k =>
      format(trials.map(t => t[k].pssKiB), 1024))]);
  }
  lines.push('', '## Counter application');
  table(['Framework', 'Engine', 'Bundles', 'Mount', 'First click', 'Repeated click', 'Constant', 'Mounted PSS (MiB)']);
  for (const [f, e, trials] of groups) {
    row([names[f], names[e], ...['load', 'mount', 'firstClick'].map(k => format(trials.map(t => t.ns[k]))),
      ...['clicks', 'noops'].map(k => format(trials.map(t => stats(t.ns[k])[0]))),
      format(trials.map(t => t.mounted.pssKiB), 1024)]);
  }
  lines.push('', '## Keyed lists', '',
    'A dash means no successful timing. The last two columns count blocked trials and trials that stopped at a smaller size. Each timing includes only verified operations.');
  table(['Framework', 'Rows', 'Engine', 'Mount', 'Move and insert', 'Remove', 'Blocked at this size', 'Skipped']);
  for (const name of frameworks) {
    for (const size of data.sizes) {
      for (const [f, e, trials] of groups) {
        if (f !== name) continue;
        const lists = trials.flatMap(t => t.lists.filter(l => l.size === size));
        const cells = actions.map(k => {
          const values = lists.map(l => l.ns[k]).filter(v => v !== undefined);
          if (!values.length) return '—';
          return format(values) + (values.length < trials.length ? ' (n=' + values.length + ')' : '');
        });
        const blocked = actions.map(k => [k, lists.filter(l => l.blocked === k).length])
          .filter(([, n]) => n).map(([k, n]) => k + ' × ' + n);
        row([names[name], size, names[e], ...cells, blocked.join(', ') || 0, trials.length - lists.length]);
      }
    }
  }
  return lines.join('\n') + '\n';
}

module.exports = {stats, validate, report};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), process.argv[3] === '--replay'));
