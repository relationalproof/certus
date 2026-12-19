const assert = require('node:assert/strict');
const fs = require('node:fs');
const {sizes} = require('./execution.cjs');
const {cases, schedule} = require('./placement.cjs');
const {checkSchedule} = require('./execution-report.cjs');
const {validateCpuTrials} = require('./cache-report.cjs');
const {compare} = require('./reorder-report.cjs');
const {stats} = require('./report.cjs');

const walks = {first: 'First', forward: 'Repeated', backward: 'Reverse', edited: 'After move'};
const edits = {front: 'Last to first', back: 'First to last', insert: 'Move and insert'};
const operations = {mount: 'Mount', insert: 'Move and insert', remove: 'Remove'};
const names = {preact: 'Preact', vue: 'Vue', react: 'React'};
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);

function validate(walk, first, final, trace, react, repeat) {
  for (const data of [walk, first, final, repeat]) {
    assert.equal(data.rounds, 21);
    assert.equal(data.warmups, 1);
  }
  assert.deepEqual(walk.cases.map(c => c.rows), [64, 128, 256, 512, 1024]);
  for (const row of walk.cases) {
    assert.equal(row.samples_ns.length, walk.rounds);
    row.samples_ns.forEach((pair, i) => {
      assert.deepEqual(Object.keys(pair), i % 2 ? ['after', 'before'] : ['before', 'after']);
      for (const sample of Object.values(pair)) {
        assert.deepEqual(Object.keys(sample), Object.keys(walks));
        Object.values(sample).forEach(positive);
      }
    });
  }
  assert.equal(new Set([walk.sha256.before, trace.first.sha256, trace.final.sha256]).size, 3);
  assert.equal(walk.sha256.after, trace.final.sha256);
  for (const [data, run] of [[first, trace.first], [final, trace.final], [repeat, trace.final]]) {
    assert.equal(data.before, walk.sha256.before);
    assert.equal(run.sha256, data.runtime['js/dom.js']);
    assert.equal(run.size, 1024);
    assert.deepEqual(data.sizes, [1024]);
    validateCpuTrials(data);
    assert.equal(data.affinity, String(walk.cpu));
    for (const key of ['affinity', 'cpu', 'node', 'python', 'bundles', 'versions']) {
      assert.deepEqual(data[key], react[key]);
    }
    for (const [file, hash] of Object.entries(data.runtime)) {
      if (file === 'js/dom.js' && data === first) continue;
      if (file === 'bench/frameworks/cache-cpu.cjs') assert.equal(hash, final.runtime[file]);
      else assert.equal(hash, react.runtime[file]);
    }
    for (const phase of Object.keys(operations)) {
      const {rebuilds, slots, tail} = run[phase];
      for (const n of [rebuilds, slots, tail]) assert.ok(Number.isSafeInteger(n) && n >= 0);
      assert.ok(tail <= rebuilds && slots >= rebuilds && slots <= (run.size + 1) * rebuilds);
    }
  }
  assert.notEqual(final.utc, repeat.utc);
  assert.deepEqual(final.runtime, repeat.runtime);
  positive(trace.first.mount.rebuilds);
  assert.equal(trace.first.mount.tail, trace.first.mount.rebuilds);
  assert.equal(trace.final.mount.rebuilds, 0);
  assert.equal(react.runtime['bazel-bin/js/certus_profile'], walk.worker);
  assert.deepEqual(react.sizes, sizes);
  const expected = sizes.flatMap(size => cases.map(edit => {
    const calls = {front: size - 1, back: 1, insert: size}[edit];
    return {size, edit, calls, visits: calls * (calls - 1) / 2, requests: 0};
  }));
  assert.deepEqual(react.counts, expected);
  const requests = new Map();
  checkSchedule(react, schedule, row => {
    const {size, edit, cpu, bridge, mode, search} = row;
    positive(cpu);
    positive(bridge);
    assert.ok(bridge <= 128);
    const count = expected.find(c => c.size === size && c.edit === edit);
    if (!requests.has(count)) requests.set(count, bridge);
    assert.equal(bridge, requests.get(count));
    if (mode === 'timed') {
      assert.equal(row.calls, count.calls);
      assert.ok(Number.isSafeInteger(search) && search >= 0 && search <= cpu);
      if (count.visits) positive(search);
    } else {
      assert.equal(search, undefined);
      assert.equal(row.calls, undefined);
    }
  });
}

function report(walk, first, final, trace, react, repeat) {
  validate(walk, first, final, trace, react, repeat);
  const lines = ['# Sibling navigation and placement results', '',
    'See the [method and raw data](../SIBLINGS.md). Times show median / nearest-rank p95 in milliseconds. ' +
    'Ratios divide the baseline median by the candidate median. Counts compare the candidate with the baseline within each round.'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const paired = (title, a, b) => {
    lines.push('', '## ' + title, '');
    row([a, b, 'Baseline', 'Candidate', 'Ratio', 'Faster / tied / slower']);
    row(['---', '---', '---:', '---:', '---:', '---:']);
  };
  paired('Complete walks in worker CPU time', 'Rows', 'Walk');
  for (const item of walk.cases) for (const [key, label] of Object.entries(walks)) {
    const ns = engine => item.samples_ns.map(pair => pair[engine][key]);
    row([item.rows, label, ...compare(ns('before'), ns('after'), 1e6)]);
  }
  lines.push('', '## Preact full index rebuilds at 1,024 rows', '',
    '| Version | Operation | Rebuilds | Slots written by rebuilds | Rebuilds at tail |',
    '| --- | --- | ---: | ---: | ---: |');
  for (const version of ['first', 'final']) for (const [op, label] of Object.entries(operations)) {
    const {rebuilds, slots, tail} = trace[version][op];
    row([version, label, rebuilds, slots, tail]);
  }
  for (const [version, run] of [['Final', final], ['Repeated final', repeat], ['First', first]]) {
    for (const [clock, unit] of [['cpu', 'worker CPU'], ['ns', 'elapsed']]) {
      paired(version + ' index at 1,024 rows in ' + unit + ' time', 'Framework', 'Operation');
      for (const [framework, name] of Object.entries(names)) {
        const rows = run.trials.filter(t => t.framework === framework);
        for (const [op, label] of Object.entries(operations)) {
          const ns = engine => rows.filter(t => t.engine === engine).map(t => t[clock][op]);
          row([name, label, ...compare(ns('before'), ns('after'), 1e6)]);
        }
      }
    }
  }
  lines.push('', '## React synchronous update CPU', '',
    'Search share is the median of the within-trial CPU fractions. Requests cover the whole update including its final flush. ' +
    'The separate counting run found zero requests inside every search.', '',
    '| Rows | Edit | Searches | Fiber sibling steps | Requests | Control | Timed | Search | Search share |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
  for (const {size, edit, calls, visits} of react.counts) {
    const all = react.trials.filter(t => t.size === size && t.edit === edit);
    const timed = all.filter(t => t.mode === 'timed');
    const ms = (rows, key) => stats(rows.map(t => t[key])).map(n => (n / 1e6).toFixed(4)).join(' / ');
    const share = stats(timed.map(t => t.search / t.cpu))[0];
    row([size, edits[edit], calls, visits, all[0].bridge, ms(all.filter(t => t.mode === 'control'), 'cpu'),
      ms(timed, 'cpu'), ms(timed, 'search'), (100 * share).toFixed(1) + '%']);
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, validate};
if (require.main === module) {
  process.stdout.write(report(...process.argv.slice(2).map(file => JSON.parse(fs.readFileSync(file, 'utf8')))));
}
