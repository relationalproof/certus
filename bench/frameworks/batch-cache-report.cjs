const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {stats} = require('./report.cjs');
const {widths, modes, rounds, jobs, capacity, files, schedule} = require('./batch-cache.cjs');

const sum = values => values.reduce((a, b) => a + b, 0);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const fixed = n => n.toFixed(2);
const ms = n => fixed(n / 1e6);
const mib = n => fixed(n / 1024);

function validateTrial(t) {
  const {width, mode, kind} = t;
  assert.ok(Number.isFinite(t.load) && t.load >= 0);
  if (kind !== 'memory') {
    assert.equal(t.pssKiB, undefined);
    const durations = kind === 'profile' ? t.profile.map(([duration]) => duration) : t.durations;
    assert.equal(durations.length, t.count);
    [t.elapsed, t.dispatcherCpu, t.childrenCpu, ...durations].forEach(positive);
    assert.ok(Math.max(...durations) <= t.elapsed);
    assert.ok(sum(durations) <= t.elapsed * width);
  } else {
    assert.equal(t.elapsed, undefined);
    assert.equal(t.durations, undefined);
    assert.equal(t.processes, 1 + 3 * width);
    assert.deepEqual(Object.keys(t.pssKiB).sort(), ['children', 'dispatcher', 'python']);
    Object.values(t.pssKiB).forEach(positive);
  }
  if (mode === 'source' || mode === 'local') assert.equal(t.cache, undefined);
  else validateCache(t.cache, mode === 'hybrid' ? width : t.count, width, capacity);
}

function validateCache(c, count, width, limit) {
  assert.deepEqual([c.failures, c.evictions, c.misses], [0, 0, 4]);
  for (const n of [c.hits, c.waits]) assert.ok(Number.isSafeInteger(n) && n >= 0);
  assert.equal(c.hits + c.waits, 4 * (count - 1));
  if (width === 1) assert.equal(c.waits, 0);
  positive(c.peak);
  assert.ok(c.peak <= limit);
}

function validate(data) {
  assert.equal(data.fixture, digest(plan(tickets)));
  assert.deepEqual([data.tickets, data.jobs, data.rounds, data.capacity, data.warmups],
    [tickets, jobs, rounds, capacity, 0]);
  assert.match(data.affinity, /^[0-9,-]+$/);
  for (const name of [...files, 'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html', 'js/dom.js',
    'transport/javascript.py', 'transport/session.py', 'bench/frameworks/batch_cache.py',
    'bench/frameworks/batch-cache.cjs', 'bench/frameworks/batch.cjs']) {
    assert.match(data.runtime[name], /^[a-f0-9]{64}$/);
  }
  let index = 0, peak;
  function check(round, kind, {width, mode}) {
    const t = data.trials[index++];
    assert.ok(t);
    assert.deepEqual([t.round, t.kind, t.width, t.mode], [round, kind, width, mode]);
    assert.equal(t.count, kind === 'timed' ? jobs : width);
    validateTrial(t);
    if (mode !== 'source') {
      const c = t.cache;
      peak ??= c.peak;
      assert.equal(c.peak, peak);
    }
  }
  for (let r = 0; r < rounds; r++) for (const item of schedule(r)) check(r, 'timed', item);
  for (const item of schedule(0)) check(0, 'memory', item);
  assert.equal(index, data.trials.length);
  return peak;
}

function summarize(trials) {
  const ns = trials.flatMap(t => t.durations).sort((a, b) => a - b);
  const [median, p95] = stats(ns);
  const rates = trials.map(t => t.count * 1e9 / t.elapsed);
  const driver = sum(trials.map(t => t.dispatcherCpu)) / ns.length;
  const cpu = driver + sum(trials.map(t => t.childrenCpu)) / ns.length;
  return {rates, rate: ns.length * 1e9 / sum(trials.map(t => t.elapsed)), median, p95,
    p99: ns[Math.ceil(ns.length * 0.99) - 1], cpu, driver};
}

function tables(data, title) {
  const peak = validate(data);
  const timed = data.trials.filter(t => t.kind === 'timed');
  const out = ['## ' + title, '', '### Timed batches', ''];
  const row = (...cells) => out.push('| ' + cells.join(' | ') + ' |');
  row('Workers', 'Mode', 'Jobs/s', 'p50', 'p95', 'p99', 'Mean CPU/job', 'Dispatcher CPU/job', 'Jobs/s by round');
  row('---:', '---', '---:', '---:', '---:', '---:', '---:', '---:', '---');
  for (const width of widths) for (const mode of modes) {
    const s = summarize(timed.filter(t => t.width === width && t.mode === mode));
    row(width, mode, fixed(s.rate), ...[s.median, s.p95, s.p99, s.cpu, s.driver].map(ms), s.rates.map(fixed).join(', '));
  }
  const loads = timed.map(t => t.load);
  out.push('', 'Starting one-minute load averages ranged from ' + Math.min(...loads) + ' to ' + Math.max(...loads) + '.',
    '', '### Cache activity', '',
    'Each cached batch started empty. The four distinct entries occupied ' + peak.toLocaleString('en-US') +
    ' bytes out of the ' + capacity / 1048576 + ' MiB payload budget. No entries were evicted and no compiles failed.', '');
  row('Workers', 'Requests', 'Hits', 'Waits for a pending compile', 'Compiles', 'Faster cached batches');
  row('---:', '---:', '---:', '---:', '---:', '---:');
  for (const width of widths) {
    const group = mode => timed.filter(t => t.width === width && t.mode === mode);
    const source = group('source'), cached = group('cached');
    row(width, jobs * rounds * 4, ...['hits', 'waits', 'misses'].map(k => sum(cached.map(t => t.cache[k]))),
      cached.filter((t, i) => t.elapsed < source[i].elapsed).length + '/' + rounds);
  }
  out.push('', '### Live process memory', '',
    'One separate checkpoint per mode and width, in MiB of proportional set size. All jobs held a live page and JS heap.', '');
  row('Workers', 'Mode', 'Processes', 'Dispatcher', 'Python workers', 'Rattle and QuickJS', 'Total');
  row('---:', '---', '---:', '---:', '---:', '---:', '---:');
  for (const t of data.trials.filter(t => t.kind === 'memory')) {
    const p = t.pssKiB;
    row(t.width, t.mode, t.processes, ...[p.dispatcher, p.python, p.children, sum(Object.values(p))].map(mib));
  }
  return out.join('\n') + '\n';
}

function report(data, repeat) {
  for (const key of ['runtime', 'fixture', 'affinity', 'cpu', 'node', 'python', 'bundles']) {
    assert.deepEqual(data[key], repeat[key]);
  }
  assert.ok(Date.parse(data.utc) < Date.parse(repeat.utc));
  return ['# Offline batch bytecode cache results', '',
    'See [methods and interpretation](../BATCH-CACHE.md). Each timed row pools four cold batches of 96 jobs. ' +
    'Per-job latency starts at dispatch to a Python worker. Durations and CPU are in milliseconds.', '',
    tables(data, 'Initial run'), tables(repeat, 'Repeat')].join('\n');
}

module.exports = {report, summarize, validate, validateTrial, validateCache};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)))));
