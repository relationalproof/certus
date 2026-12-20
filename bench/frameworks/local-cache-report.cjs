const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {stats} = require('./report.cjs');
const {jobs, capacity} = require('./batch-cache.cjs');
const {summarize, validateTrial, validateCache} = require('./batch-cache-report.cjs');
const {widths, modes, binaries, drivers, localCapacity, rounds, schedule} = require('./local-cache.cjs');

const sum = values => values.reduce((a, b) => a + b, 0);
const fixed = n => n.toFixed(2);
const ms = n => fixed(n / 1e6);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const caches = t => [...(t.lanes ?? []), ...(t.cache ? [t.cache] : [])];

function split(t) {
  assert.equal(t.laneJobs.length, t.width);
  t.laneJobs.forEach(positive);
  assert.equal(sum(t.laneJobs), t.count);
  const first = [], later = [];
  let offset = 0;
  for (const n of t.laneJobs) {
    const lane = t.durations.slice(offset, offset + n);
    assert.ok(sum(lane) <= t.elapsed);
    first.push(lane[0]);
    later.push(...lane.slice(1));
    offset += n;
  }
  return {first, later};
}

function validate(data) {
  assert.equal(data.fixture, digest(plan(tickets)));
  assert.deepEqual([data.tickets, data.jobs, data.rounds, data.capacity, data.localCapacity, data.warmups],
    [tickets, jobs, rounds, capacity, localCapacity, 0]);
  return validateTrials(data, [...schedule()]);
}

function validateTrials(data, expected, extraDrivers = []) {
  assert.match(data.affinity, /^[0-9,-]+$/);
  const scripts = [...drivers, ...extraDrivers].map(f => 'bench/frameworks/' + f);
  for (const name of [...binaries, ...scripts, 'js/dom.js',
    'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html', 'transport/javascript.py', 'transport/session.py']) {
    assert.match(data.runtime[name], /^[a-f0-9]{64}$/);
  }
  assert.equal(data.trials.length, expected.length);
  let payload;
  for (const [i, t] of data.trials.entries()) {
    for (const [key, value] of Object.entries(expected[i])) assert.equal(t[key], value);
    validateTrial(t);
    if (t.kind !== 'memory') split(t);
    else assert.equal(t.laneJobs, undefined);
    if (t.mode === 'local' || t.mode === 'hybrid') {
      assert.equal(t.lanes.length, t.width);
      t.lanes.forEach((c, j) => validateCache(c, t.laneJobs?.[j] ?? 1, 1, localCapacity));
    } else assert.equal(t.lanes, undefined);
    for (const c of caches(t)) {
      assert.equal(c.fallbacks, 0);
      positive(c.pageSize);
      positive(c.sealedBytes);
      assert.equal(c.sealedBytes % c.pageSize, 0);
      assert.ok(c.sealedBytes < c.peak + 4 * c.pageSize);
      payload ??= [c.pageSize, c.sealedBytes, c.peak];
      assert.deepEqual([c.pageSize, c.sealedBytes, c.peak], payload);
    }
  }
  return payload;
}

function memory(t) {
  const pss = sum(Object.values(t.pssKiB)) * 1024;
  // A hybrid worker references the dispatcher's files. The live benchmark
  // verifies that all workers retain the same set of backing files.
  const sealed = t.mode === 'hybrid' ? t.cache.sealedBytes : sum(caches(t).map(c => c.sealedBytes));
  return {pss, sealed, total: pss + sealed};
}

function tables(data, title) {
  const out = ['## ' + title, '', '### Cold batches', ''];
  const row = (...cells) => out.push('| ' + cells.join(' | ') + ' |');
  const timed = data.trials.filter(t => t.kind === 'timed');
  const group = (width, mode) => timed.filter(t => t.width === width && t.mode === mode);
  const loads = timed.map(t => t.load);
  out.push('Starting one-minute load averages ranged from ' + Math.min(...loads) + ' to ' + Math.max(...loads) + '.', '');
  row('Workers', 'Mode', 'Jobs/s', 'p50', 'p95', 'p99', 'CPU/job', 'Dispatcher CPU/job', 'Jobs/s by round');
  row('---:', '---', '---:', '---:', '---:', '---:', '---:', '---:', '---');
  for (const width of widths) for (const mode of modes) {
    const s = summarize(group(width, mode));
    row(width, mode, fixed(s.rate), ...[s.median, s.p95, s.p99, s.cpu, s.driver].map(ms), s.rates.map(fixed).join(', '));
  }
  out.push('', '### Throughput change with local caching', '');
  row('Workers', 'Baseline', 'Change', 'Faster rounds');
  row('---:', '---', '---:', '---:');
  for (const width of widths) for (const mode of ['source', 'memfd']) {
    const base = summarize(group(width, mode));
    const local = summarize(group(width, 'local'));
    row(width, mode, fixed(100 * (local.rate / base.rate - 1)) + '%',
      local.rates.filter((n, i) => n > base.rates[i]).length + '/' + rounds);
  }

  out.push('', '### First and subsequent jobs on each worker', '',
    'Service times include worker startup when it overlaps the first request. The counts cover all six batches.', '');
  row('Workers', 'Mode', 'First jobs', 'First p50', 'First p95', 'Later jobs', 'Later p50', 'Later p95',
    'Compiles', 'Waits', 'Hits');
  row('---:', '---', ...Array(9).fill('---:'));
  for (const width of widths) for (const mode of modes) {
    const trials = group(width, mode), groups = trials.map(split);
    const times = key => {
      const ns = groups.flatMap(g => g[key]);
      return [ns.length, ...stats(ns).map(ms)];
    };
    const activity = trials.flatMap(caches);
    row(width, mode, ...times('first'), ...times('later'),
      ...['misses', 'waits', 'hits'].map(k => activity.length ? sum(activity.map(c => c[k])) : '—'));
  }

  out.push('', '### Live memory in MiB', '',
    'Each checkpoint covers one held page per worker. Sealed pages count each retained object once per cache.', '');
  row('Workers', 'Mode', 'Processes', 'Dispatcher PSS', 'Python PSS', 'Child PSS', 'Total PSS',
    'Sealed pages', 'PSS + sealed pages');
  row('---:', '---', ...Array(7).fill('---:'));
  for (const t of data.trials.filter(t => t.kind === 'memory')) {
    const p = t.pssKiB, m = memory(t);
    row(t.width, t.mode, t.processes, ...[p.dispatcher, p.python, p.children].map(n => fixed(n / 1024)),
      ...[m.pss, m.sealed, m.total].map(n => fixed(n / 1048576)));
  }
  return out.join('\n') + '\n';
}

function report(data, repeat) {
  for (const key of ['runtime', 'fixture', 'affinity', 'cpu', 'node', 'python', 'bundles', 'commit']) {
    assert.deepEqual(data[key], repeat[key]);
  }
  assert.ok(Date.parse(data.utc) < Date.parse(repeat.utc));
  assert.deepEqual(validate(data), validate(repeat));
  return ['# Worker-local bytecode cache results', '',
    'See [methods and interpretation](../LOCAL-CACHE.md). Each timed row pools six batches of 96 jobs. ' +
    'Times are in milliseconds. The memfd rows use one shared cache. The local rows use one cache per worker.',
    '', tables(data, 'Initial run'), tables(repeat, 'Repeat')].join('\n');
}

module.exports = {validate, validateTrials, split, memory, report};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)))));
