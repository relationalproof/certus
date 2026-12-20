const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {stats} = require('./report.cjs');
const {rounds, modes, order, files, scripts} = require('./startup.cjs');

const controls = modes.filter(m => !m.startsWith('profile-'));
const labels = {source: 'Source', dom: 'DOM only', bundles: 'React bundles', cached: 'All three'};
const ms = value => (value / 1e6).toFixed(3);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const median = values => stats(values)[0];
const sum = values => values.reduce((a, b) => a + b, 0);

function validate(data) {
  const input = plan(tickets);
  assert.equal(data.tickets, tickets);
  assert.equal(data.fixture, digest(input));
  assert.equal(data.rounds, rounds);
  assert.equal(data.warmups, 1);
  assert.match(data.affinity, /^\d+$/);
  const baseline = require('./hydration.json');
  assert.equal(data.runtime['js/dom.js'], baseline.runtime['js/dom.js']);
  assert.deepEqual(Object.keys(data.traces), controls);
  const expected = digest(baseline.turns.after);
  for (const mode of controls) assert.equal(data.traces[mode], expected);
  for (const file of [...files, ...scripts.map(f => 'bench/frameworks/' + f),
    'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html', 'transport/javascript.py', 'transport/session.py']) {
    assert.match(data.runtime[file], /^[0-9a-f]{64}$/);
  }
  assert.equal(data.bytes.length, 2);
  data.bytes.forEach(positive);
  assert.notEqual(data.runtime['bazel-bin/js/certus_js'], data.runtime['bazel-bin/js/certus_startup']);
  data.sourceBytes.forEach(positive);
  assert.deepEqual(data.sourceBytes.slice(1), [...input.loads, input.setup].map(s => Buffer.byteLength(s)));
  assert.equal(data.trials.length, rounds * modes.length);
  const groups = Object.fromEntries(modes.map(mode => [mode, []]));
  let objects;
  for (const [i, t] of data.trials.entries()) {
    const round = Math.floor(i / modes.length);
    assert.equal(t.round, round);
    assert.equal(t.mode, order(round)[i % modes.length]);
    [t.elapsed, t.adapter, t.children].forEach(positive);
    groups[t.mode].push(t);
    if (controls.includes(t.mode)) {
      for (const field of ['frames', 'turns', 'pssKiB']) assert.equal(t[field], undefined);
      continue;
    }
    positive(t.pssKiB);
    assert.equal(t.turns.length, 5);
    assert.equal(t.frames.length, 6);
    assert.equal(t.frames[0].length, 2);
    t.frames[0].forEach(positive);
    for (const turn of t.turns) {
      assert.equal(turn.length, 4);
      turn.slice(0, 3).forEach(positive);
      assert.ok(Number.isSafeInteger(turn[3]) && turn[3] >= 0);
    }
    assert.ok(sum(t.turns.map(turn => turn[0])) <= t.elapsed);
    assert.ok(sum(t.turns.map(turn => turn[1])) <= t.adapter);
    const frames = t.frames.slice(1);
    for (const frame of frames) {
      assert.equal(frame.length, 6);
      positive(frame[0]);
      frame.slice(2).forEach(positive);
    }
    assert.deepEqual([0, 2, 3, 4].map(j => frames[j][0]), data.sourceBytes);
    const sizes = frames.map(f => f[1]);
    if (t.mode === 'profile-cached') {
      for (const j of [0, 2, 3]) positive(sizes[j]);
      assert.equal(sizes[1], 0);
      assert.equal(sizes[4], 0);
      objects ??= sizes;
      assert.deepEqual(sizes, objects);
    } else assert.deepEqual(sizes, [0, 0, 0, 0, 0]);
    // Bootstrap and marker share the first transaction.
    const wall = f => f[2] + f[4];
    assert.ok(t.frames[0][0] + wall(frames[0]) + wall(frames[1]) <= t.turns[0][0]);
    for (let j = 2; j <= 4; j++) assert.ok(wall(frames[j]) <= t.turns[j - 1][0]);
  }
  return {groups, objects};
}

function report(first, repeat) {
  for (const key of ['runtime', 'fixture', 'versions', 'bundles', 'cpu', 'bytes', 'sourceBytes', 'node', 'python']) {
    assert.deepEqual(first[key], repeat[key]);
  }
  assert.notEqual(first.affinity, repeat.affinity);
  const runs = [validate(first), validate(repeat)];
  assert.deepEqual(runs[0].objects, runs[1].objects);
  const out = ['# QuickJS startup and precompiled scripts', '',
    'See [methods and interpretation](../STARTUP.md). Durations are in milliseconds. Each group has ' + rounds + ' jobs per run.',
    '', '| Script | Source bytes | Bytecode bytes |', '| --- | ---: | ---: |'];
  const row = cells => out.push('| ' + cells.join(' | ') + ' |');
  for (const [i, name] of ['DOM', 'React', 'React DOM'].entries()) {
    row([name, first.sourceBytes[i], runs[0].objects[[0, 2, 3][i]]]);
  }
  out.push('', 'Worker sizes in bytes are ' + first.bytes[0] + ' for production and ' + first.bytes[1] + ' for the benchmark.');
  for (const [run, data] of [first, repeat].entries()) {
    const {groups} = runs[run];
    out.push('', '## Logical CPU ' + data.affinity, '', '### Full jobs without per-frame probes', '',
      'Savings are median within-round differences from source. Wins count strictly lower times.', '',
      '| Embedded scripts | Median CPU | CPU saving | CPU wins | Median elapsed | Elapsed saving | Elapsed wins | p95 elapsed |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
    for (const mode of controls) {
      const cells = [labels[mode]];
      for (const value of [t => t.adapter + t.children, t => t.elapsed]) {
        const times = groups[mode].map(value);
        const savings = times.map((n, i) => value(groups.source[i]) - n);
        cells.push(ms(median(times)), mode === 'source' ? '—' : ms(median(savings)),
          mode === 'source' ? '—' : savings.filter(n => n > 0).length);
      }
      row([...cells, ms(stats(groups[mode].map(t => t.elapsed))[1])]);
    }
    const profiles = [groups['profile-source'], groups['profile-cached']];
    const pair = value => profiles.map(ts => ms(median(ts.map(value)))).join(' → ');
    out.push('', '### Profile medians, source → all three', '',
      'From the start of main through context setup, QuickJS used ' +
      pair(t => t.frames[0][1]) + ' ms of CPU and ' + pair(t => t.frames[0][0]) + ' ms of elapsed time.', '',
      '| Script | Compile or load CPU | Execute CPU | Compile or load elapsed | Execute elapsed |',
      '| --- | ---: | ---: | ---: | ---: |');
    for (const [i, label] of ['DOM', 'Isolation marker', 'React', 'React DOM', 'App setup'].entries()) {
      row([label, ...[3, 5, 2, 4].map(j => pair(t => t.frames[i + 1][j]))]);
    }
    out.push('', 'The next table includes Python transaction handling and communication. The first turn includes process launch, initialization, DOM setup and the marker.', '',
      '| Turn | Elapsed | Python CPU | QuickJS CPU | Rattle CPU |', '| --- | ---: | ---: | ---: | ---: |');
    for (const [i, label] of ['Cold start', 'React', 'React DOM', 'App setup', 'Hydration'].entries()) {
      row([label, ...[0, 1, 2, 3].map(j => pair(t => t.turns[i][j]))]);
    }
    row(['Through app setup', ...[0, 1, 2, 3].map(j => pair(t => sum(t.turns.slice(0, 4).map(a => a[j]))))]);
    out.push('', 'Median worker PSS after setup (KiB) was ' +
      profiles.map(ts => median(ts.map(t => t.pssKiB))).join(' → ') + '.');
  }
  return out.join('\n') + '\n';
}

module.exports = {validate, report};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)))));
