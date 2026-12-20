const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {split} = require('./pool-profile-report.cjs');
const {summarize} = require('./sustained-report.cjs');
const {stats} = require('./report.cjs');
const {variants, keys, rounds, width, minimum, targetNs, schedule, assignments} = require('./edit-profile.cjs');

const sizes = {prior: {1: 80}, 4: {4: 20}, 8: {4: 2, 8: 9}, 32: {4: 1, 8: 2, 12: 1, 16: 3}};
const sum = a => a.reduce((x, y) => x + y, 0);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const fixed = n => n.toFixed(2);
const ms = n => fixed(n / 1e6);
const name = v => v === 'prior' ? 'Single' : v;

function decode(ns, fields, version) {
  assert.equal(fields.length, keys.length);
  const row = split(ns, Object.fromEntries(keys.map((k, i) => [k, fields[i]])));
  assert.equal(row.calls, version.calls);
  assert.deepEqual(Object.keys(row.edits), Object.keys(version.sizes));
  row.editWall = row.editCpu = 0;
  for (const [size, tuple] of Object.entries(row.edits)) {
    assert.equal(tuple.length, 4);
    const [count, wall, cpu, max] = tuple;
    [count, wall, max].forEach(positive);
    assert.ok(Number.isSafeInteger(cpu) && cpu >= 0);
    assert.equal(count, version.sizes[size]);
    assert.ok(max <= wall && wall <= count * max);
    row.editWall += wall;
    row.editCpu += cpu;
  }
  assert.ok(row.editWall <= row.page);
  return row;
}

function validate(d, mixed) {
  assert.deepEqual([d.width, d.rounds, d.minimum, d.targetNs, d.warmups, d.keys],
    [width, rounds, minimum, targetNs, 1, keys]);
  assert.equal(d.tickets, tickets);
  assert.equal(d.fixture, digest(plan(tickets)));
  positive(d.parent);
  assert.match(d.affinity, /^[0-9,-]+$/);
  const hash = /^[a-f0-9]{64}$/;
  for (const file of ['bazel-bin/js/certus_profile', 'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html',
    'transport/javascript.py', 'bench/frameworks/edit_profile.py', 'bench/frameworks/edit-profile.cjs']) {
    assert.match(d.runtime[file], hash);
  }
  const versions = d.versionsDOM;
  assert.equal(new Set(variants.map(v => versions[v].sha256)).size, 4);
  for (const v of variants) {
    assert.match(versions[v].sha256, hash);
    assert.match(versions[v].effects, hash);
    assert.equal(versions[v].effects, versions.prior.effects);
    assert.deepEqual(versions[v].sizes, sizes[v]);
    assert.equal(versions[v].calls, 277 + sum(Object.values(sizes[v])));
  }
  const groups = {};
  let index = 0;
  for (let round = 0; round < rounds; round++) for (const {variant, mode} of schedule(round)) {
    if (mixed && variant !== 'prior') continue;
    const t = d.trials[index++];
    assert.ok(t);
    assert.deepEqual([t.round, t.mode], [round, mode]);
    if (mixed) assert.deepEqual(t.variants, assignments(round, width));
    else assert.equal(t.variant, variant);
    assert.equal(t.samples.length, width);
    positive(t.elapsed);
    assert.ok(t.elapsed >= targetNs);
    assert.ok(Number.isFinite(t.load) && t.load >= 0);
    positive(t.driver.cpu);
    assert.ok(Number.isSafeInteger(t.driver.wait) && t.driver.wait >= 0);
    assert.ok(sum(t.samples.map(l => l.durations.length)) >= minimum);
    for (const v of mixed ? variants : [variant]) {
      const group = groups[mode + v] ??= {trials: [], rows: []};
      const samples = t.samples.filter((_, i) => !mixed || t.variants[i] === v);
      group.trials.push({samples, elapsed: t.elapsed});
      for (const lane of samples) {
        assert.deepEqual(lane.failures, []);
        positive(lane.durations.length);
        lane.durations.forEach(positive);
        assert.ok(sum(lane.durations) <= t.elapsed);
        if (mode === 'control') assert.equal(lane.profiles, undefined);
        else {
          assert.equal(lane.profiles.length, lane.durations.length);
          lane.durations.forEach((ns, i) => group.rows.push(decode(ns, lane.profiles[i], versions[v])));
        }
      }
    }
  }
  assert.equal(index, d.trials.length);
  return groups;
}

function report(single, mixed) {
  assert.deepEqual(single.versionsDOM, mixed.versionsDOM);
  assert.equal(single.affinity, mixed.affinity);
  for (const [file, hash] of Object.entries(single.runtime)) {
    if (!file.endsWith('/edit-profile.cjs')) assert.equal(mixed.runtime[file], hash);
  }
  const out = ['# React inbox at 16 workers', '',
    'See [methods and interpretation](../EDIT-PROFILE.md). Rates include the final drain. Latencies are in milliseconds.', ''];
  for (const [i, d] of [single, mixed].entries()) {
    const groups = validate(d, Boolean(i));
    const loads = d.trials.map(t => t.load);
    out.push(i ? '## Four lanes per version in the same window' : '## Sixteen lanes per version in separate windows', '',
      'Starting one-minute load averages ranged from ' + Math.min(...loads) + ' to ' + Math.max(...loads) + '.',
      '', '| Mode | Cap | Jobs | Jobs/s | p50 | p95 | p99 | Jobs/s by round |',
      '| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |');
    for (const mode of ['control', 'profile']) for (const v of variants) {
      const {attempts, rate, rates, latency} = summarize(groups[mode + v].trials);
      out.push('| ' + [mode, name(v), attempts, fixed(rate), ...latency.map(ms), rates.map(fixed).join(', ')].join(' | ') + ' |');
    }
    out.push('', '### Profile means per job (ms)', '',
      'The tail includes the slowest 5% of jobs per version, rounded up. Columns overlap. Edits are part of page time. CPU and run queue waits are separate process measurements.', '',
      '| Cap | Jobs | Total | Driver | Transfer | Page | Edits | Edit CPU | JS CPU | Python CPU | Page CPU | JS wait | Python wait | Page wait |',
      '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
    for (const v of variants) {
      const rows = groups['profile' + v].rows.sort((a, b) => b.ns - a.ns);
      for (const [label, subset] of [['All', rows], ['Tail', rows.slice(0, Math.ceil(rows.length / 20))]]) {
        const means = ['ns', 'driver', 'transfer', 'page', 'editWall', 'editCpu', 'jsCpu', 'pythonCpu',
          'pageCpu', 'jsWait', 'pythonWait', 'pageWait'].map(k => ms(sum(subset.map(r => r[k])) / subset.length));
        out.push('| ' + [name(v), label + ' (' + subset.length + ')', ...means].join(' | ') + ' |');
      }
    }
    out.push('', '### List commands by actual size (µs)', '',
      'The final column is the p95 of each job’s longest command at that size. Other times are means per command.', '',
      '| Cap | Edits per command | Commands | Round trip | Rattle CPU | Residual | p95 of maxima |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: |');
    for (const v of variants) for (const size of Object.keys(sizes[v])) {
      const tuples = groups['profile' + v].rows.map(r => r.edits[size]);
      const [count, wall, cpu] = [0, 1, 2].map(j => sum(tuples.map(t => t[j])));
      out.push('| ' + [name(v), size, count, ...[wall, cpu, wall - cpu].map(n => fixed(n / count / 1000)),
        fixed(stats(tuples.map(t => t[3]))[1] / 1000)].join(' | ') + ' |');
    }
    out.push('');
  }
  return out.join('\n');
}

module.exports = {validate, report};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)))));
