const assert = require('node:assert/strict');
const fs = require('node:fs');
const {sizes} = require('./execution.cjs');
const {checkSchedule} = require('./execution-report.cjs');
const {compare} = require('./reorder-report.cjs');
const {order} = require('./continuous.cjs');
const {schedule, effects, cycles} = require('./engines.cjs');

const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const init = ['start', 'react', 'react-dom', 'setup', 'mount'];

function validate(data) {
  assert.match(data.affinity, /^\d+$/);
  assert.match(data.v8, /^\d+\./);
  assert.deepEqual(data.sizes, sizes);
  assert.equal(data.cycles, cycles);
  for (const path of ['bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html', 'js/dom.js',
    'transport/session.py', 'transport/javascript.py', 'bench/frameworks/v8-worker.cjs',
    'bench/frameworks/engine_worker.py', 'bench/frameworks/engines.cjs']) {
    assert.match(data.runtime[path], /^[0-9a-f]{64}$/);
  }
  for (const name of ['react', 'react-dom']) {
    assert.match(data.bundles[name + '/umd/' + name + '.production.min.js'], /^[0-9a-f]{64}$/);
  }
  checkSchedule(data, schedule, ({size, edit, samples}) => {
    const expected = [['start', 0, 0], ['react', 0, 0], ['react-dom', 1, 0], ['setup', 4, 1],
      ['mount', {128: 15, 512: 42, 1024: 78}[size], 2]];
    if (edit === 'list') {
      expected.push(['insert', 4 + size / 32, size], ['remove', 3, 1]);
    } else {
      for (let i = 1; i <= cycles; i++) {
        expected.push(['front' + i, 2 + size / 32, size - 1], ['back' + i, 3, 1]);
      }
    }
    assert.deepEqual(effects(samples), expected);
    for (const [key, sample] of Object.entries(samples)) {
      const fields = ['ns', 'cpu', 'calls', 'writes'];
      positive(sample.ns);
      positive(sample.cpu);
      if (['start', 'mount', 'remove', 'back' + cycles].includes(key)) {
        fields.push('pssKiB', 'rssKiB');
        positive(sample.pssKiB);
        positive(sample.rssKiB);
        assert.ok(sample.rssKiB >= sample.pssKiB);
      }
      assert.deepEqual(Object.keys(sample), fields);
    }
  });
}

function validateContinuous(data, run) {
  assert.equal(run.cumulative, true);
  assert.deepEqual(run.sizes, [1024]);
  for (const key of ['affinity', 'cpu', 'node', 'v8', 'python', 'bundles', 'versions', 'cycles']) {
    assert.deepEqual(run[key], data[key]);
  }
  for (const [file, hash] of Object.entries(data.runtime)) {
    // The second revision adds the uninterrupted sequence to the adapter.
    if (file !== 'bench/frameworks/engine_worker.py') assert.equal(run.runtime[file], hash);
  }
  const expected = effects(data.trials.find(t => t.edit === 'rotate').samples);
  checkSchedule(run, order, ({samples}) => {
    assert.deepEqual(effects(samples), expected);
    let prior = {ns: 0, cpu: 0};
    for (const sample of Object.values(samples)) {
      assert.deepEqual(Object.keys(sample), ['ns', 'cpu', 'calls', 'writes']);
      positive(sample.ns);
      positive(sample.cpu);
      assert.ok(sample.cpu > prior.cpu && sample.ns > prior.ns);
      prior = sample;
    }
  });
}

function report(data, continuous) {
  validate(data);
  const lines = ['# QuickJS and Node V8 on the same React renderer', '',
    '[Method and interpretation](../ENGINES.md) · [Raw paired trials](engines.json)', '',
    'Each cell shows median / nearest-rank p95 across 21 rounds. Ratios divide the QuickJS median by the Node V8 median. ' +
    'Counts compare Node V8 with QuickJS within each pair. Totals sum measured phases within each session before taking percentiles.'];
  function table(title, dimension, counts) {
    lines.push('', '## ' + title, '',
      '| ' + dimension + ' | Phase | QuickJS | Node V8 | Ratio | V8 ' + counts + ' |',
      '| ---: | --- | ---: | ---: | ---: | ---: |');
  }
  function row(size, edit, group, label, key, phases, divisor = 1e6) {
    const values = engine => data.trials.filter(t => t.size === size && t.edit === edit && t.engine === engine)
      .map(t => phases.reduce((total, phase) => total + t.samples[phase][key], 0));
    const cells = compare(values('quickjs'), values('v8'), divisor);
    lines.push('| ' + [group, label, ...cells].join(' | ') + ' |');
  }
  for (const [key, clock] of [['ns', 'elapsed time'], ['cpu', 'worker CPU time']]) {
    table('List edits in ' + clock + ' (ms)', 'Rows', 'faster / tied / slower');
    for (const size of sizes) {
      for (const [label, ...phases] of [
        ['Worker startup', 'start'], ['React bundles', 'react', 'react-dom'], ['Setup', 'setup'],
        ['Mount', 'mount'], ['Start through mount', ...init], ['Move and insert', 'insert'],
        ['Remove', 'remove'], ['Full list session', ...init, 'insert', 'remove'],
      ]) row(size, 'list', size, label, key, phases);
    }
    table('Repeated rotations at 1,024 rows in ' + clock + ' (ms)', 'Cycle', 'faster / tied / slower');
    const phases = [...init];
    row(1024, 'rotate', 0, 'Start through mount', key, phases);
    for (let i = 1; i <= cycles; i++) {
      const front = 'front' + i, back = 'back' + i;
      phases.push(front, back);
      row(1024, 'rotate', i, 'Last to first', key, [front]);
      row(1024, 'rotate', i, 'First to last', key, [back]);
      row(1024, 'rotate', i, 'Cumulative from startup', key, phases);
    }
  }
  for (const [key, metric] of [['pssKiB', 'proportional set size'], ['rssKiB', 'resident set size']]) {
    table('Worker ' + metric + ' (MiB)', 'Rows', 'lower / tied / higher');
    for (const size of sizes) {
      for (const [phase, label] of [['start', 'Startup'], ['mount', 'Mount'], ['remove', 'Removal']]) {
        row(size, 'list', size, label, key, [phase], 1024);
      }
    }
    row(1024, 'rotate', 1024, 'After five rotations and returns', key, ['back' + cycles], 1024);
  }
  if (continuous) {
    validateContinuous(data, continuous);
    lines.push('', 'The separate uninterrupted run measures cumulative times directly. ' +
      'Validation takes place only after the final return.');
    for (const [clock, metric] of [['ns', 'elapsed time'], ['cpu', 'worker CPU time']]) {
      table('Uninterrupted cumulative ' + metric + ' at 1,024 rows (ms)', 'Cycle', 'faster / tied / slower');
      for (let i = 0; i <= cycles; i++) {
        const phase = i ? 'back' + i : 'mount';
        const values = engine => continuous.trials.filter(t => t.engine === engine).map(t => t.samples[phase][clock]);
        const cells = compare(values('quickjs'), values('v8'), 1e6);
        lines.push('| ' + [i, i ? 'Through return' : 'Through mount', ...cells].join(' | ') + ' |');
      }
    }
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, validate, validateContinuous};
if (require.main === module) {
  const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
  process.stdout.write(report(...process.argv.slice(2).map(read)));
}
