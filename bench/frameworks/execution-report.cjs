const assert = require('node:assert/strict');
const fs = require('node:fs');
const {frameworks} = require('./perf.cjs');
const {stats} = require('./report.cjs');
const execution = require('./execution.cjs');
const pure = require('./pure.cjs');
const rotation = require('./rotation.cjs');

const operations = {mount: 'Mount', insert: 'Move and insert', remove: 'Remove'};
const names = {preact: 'Preact', vue: 'Vue', react: 'React'};
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);

function checkSample(s, mode) {
  for (const n of [s.elapsed, s.cpu, s.writes]) positive(n);
  if (mode === 'control') {
    assert.deepEqual(Object.keys(s), ['elapsed', 'cpu', 'writes']);
    return;
  }
  for (const n of [s.view, s.render, s.dom, s.bridge.wall, s.bridge.cpu, s.page, s.service,
      s.bridge.calls, ...Object.values(s.calls), ...Object.values(s.methods)]) positive(n);
  assert.ok(Object.keys(s.methods).length);
  assert.ok(s.dom <= s.render);
  assert.ok(s.elapsed >= s.bridge.wall && s.bridge.wall >= s.service && s.service >= s.page);
  assert.equal(s.bridge.calls, Object.values(s.calls).reduce((a,b) => a + b, 0));
  assert.ok(s.bridge.calls <= 128);
}

function checkSchedule(data, schedule, check) {
  assert.equal(data.warmups, 1);
  assert.equal(data.rounds, 21);
  let index = 0;
  for (let round = 1; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const row = data.trials[index++];
      assert.ok(row, 'missing scheduled trial');
      assert.equal(row.round, round);
      for (const [key, value] of Object.entries(item)) assert.equal(row[key], value);
      check(row);
    }
  }
  assert.equal(index, data.trials.length);
}

function validate(data, kernels, rotations) {
  assert.match(data.affinity, /^\d+$/);
  assert.deepEqual(data.sizes, execution.sizes);
  assert.deepEqual(kernels.sizes, data.sizes);
  assert.deepEqual(rotations.sizes, [1024]);
  for (const other of [kernels, rotations]) {
    for (const key of ['affinity', 'node', 'python', 'versions', 'bundles']) {
      assert.deepEqual(other[key], data[key]);
    }
    for (const file of ['bazel-bin/js/certus_profile', 'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html',
        'js/dom.js', 'bench/frameworks/worker.py', 'bench/frameworks/execution_worker.py', 'bench/frameworks/list.cjs']) {
      assert.match(data.runtime[file], /^[0-9a-f]{64}$/);
      assert.equal(other.runtime[file], data.runtime[file]);
    }
  }
  const writes = new Map();
  checkSchedule(data, execution.schedule, t => {
    assert.deepEqual(Object.keys(t.samples), Object.keys(operations));
    for (const [name, s] of Object.entries(t.samples)) {
      checkSample(s, t.mode);
      const key = [t.size, t.framework, name].join('/');
      if (writes.has(key)) assert.equal(s.writes, writes.get(key));
      writes.set(key, s.writes);
    }
  });
  assert.equal(kernels.clock, 'CLOCK_THREAD_CPUTIME_ID');
  assert.deepEqual(kernels.loops, pure.loops);
  checkSchedule(kernels, pure.schedule, t => {
    assert.deepEqual(Object.keys(t.ns), Object.keys(pure.loops));
    Object.values(t.ns).forEach(positive);
  });
  checkSchedule(rotations, rotation.schedule, t => {
    checkSample(t.sample, t.mode);
    assert.equal(t.sample.writes, t.direction === 'front' ? 1023 : 1);
    if (t.mode === 'profile') assert.equal(t.sample.methods.appendChild, t.sample.writes);
  });
}

function report(data, kernels, rotations) {
  validate(data, kernels, rotations);
  const lines = ['# Execution profile samples', '',
    'See the [method](../EXECUTION.md), [framework samples](execution.json), [rotation samples](rotation.json), ' +
    'and [JavaScript samples](pure.json). Times show median / nearest-rank p95 over 21 rounds.',
    '', '## Opposite React rotations at 1,024 rows', '',
    'CPU times are in milliseconds. Renderer CPU excludes the measured DOM calls.',
    '', '| Move | Appends | Requests | Control CPU | Profile CPU | View | Renderer | DOM |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const format = (values, divisor = 1e6) => stats(values).map(n => (n / divisor).toFixed(3)).join(' / ');
  const time = (rows, fn) => format(rows.map(fn));
  const count = values => {
    assert.ok(values.every(v => v === values[0]));
    return values[0];
  };
  const cpu = (c, p) => [time(c, s => s.cpu), time(p, s => s.cpu), time(p, s => s.view),
    time(p, s => s.render - s.dom), time(p, s => s.dom)];
  for (const direction of ['front', 'back']) {
    const samples = mode => rotations.trials.filter(t => t.direction === direction && t.mode === mode).map(t => t.sample);
    const p = samples('profile');
    row([direction === 'front' ? 'Last to first' : 'First to last', count(p.map(s => s.methods.appendChild)),
      count(p.map(s => s.bridge.calls)), ...cpu(samples('control'), p)]);
  }
  lines.push('', '## Pure JavaScript thread CPU in microseconds per iteration', '',
    '| Rows | Loop | QuickJS | Node.js V8 | Ratio of medians |',
    '| ---: | --- | ---: | ---: | ---: |');
  for (const size of data.sizes) for (const [name, loops] of Object.entries(kernels.loops)) {
    const values = engine => kernels.trials.filter(t => t.size === size && t.engine === engine).map(t => t.ns[name] / loops);
    const a = values('quickjs'), b = values('v8');
    row([size, name, format(a, 1000), format(b, 1000), (stats(a)[0] / stats(b)[0]).toFixed(2) + '×']);
  }
  const bridge = [];
  for (const f of frameworks) {
    lines.push('', '## ' + names[f] + ' worker CPU in milliseconds', '',
      '| Rows | Operation | Control CPU | Profile CPU | View | Renderer | DOM |',
      '| ---: | --- | ---: | ---: | ---: | ---: | ---: |');
    for (const size of data.sizes) for (const [op, label] of Object.entries(operations)) {
      const samples = mode => data.trials.filter(t => t.framework === f && t.size === size && t.mode === mode)
        .map(t => t.samples[op]);
      const c = samples('control'), p = samples('profile');
      row([size, label, ...cpu(c, p)]);
      bridge.push([names[f], size, label, count(p.map(s => s.bridge.calls)),
        time(c, s => s.elapsed), time(p, s => s.elapsed), time(p, s => s.bridge.wall),
        time(p, s => s.page), time(p, s => s.service - s.page), time(p, s => s.bridge.wall - s.service)]);
    }
  }
  lines.push('', '## Elapsed time and nested request intervals in milliseconds', '',
    'Bridge time includes the last three columns. Differences are computed per sample before taking percentiles.',
    '', '| Framework | Rows | Operation | Requests | Control | Profile | Bridge | Page command | Python handling | Transfer and other |',
    '| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
  bridge.forEach(row);
  return lines.join('\n') + '\n';
}

module.exports = {report, validate, checkSchedule};
if (require.main === module) {
  const files = process.argv.slice(2).map(file => JSON.parse(fs.readFileSync(file, 'utf8')));
  process.stdout.write(report(...files));
}
