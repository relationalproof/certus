const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {stats} = require('./report.cjs');
const {jobs, capacity} = require('./batch-cache.cjs');
const {summarize, validateTrial} = require('./batch-cache-report.cjs');
const {widths, modes, drivers, binaries, rounds, schedule} = require('./ipc.cjs');

const sum = values => values.reduce((a, b) => a + b, 0);
const ms = ns => (ns / 1e6).toFixed(3);
const label = mode => mode === 'cached' ? 'pipe' : mode;
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const delivery = f => f[6] + f[7] + f[8] + f[11];
const wall = f => f[3] + f[4] + delivery(f) + f[9];

function validateProfile(t, sizes) {
  const events = {hit: 0, wait: 0, compile: 0};
  for (const [duration, frames] of t.profile) {
    assert.equal(frames.length, 4);
    assert.deepEqual(frames.map(f => f.slice(0, 2)), sizes);
    assert.ok(sum(frames.map(wall)) <= duration);
    for (const frame of frames) {
      assert.equal(frame.length, 12);
      const [, , event, request, lookup, nested, reply, forward, map, decode, cpu, release] = frame;
      assert.ok(Object.hasOwn(events, event));
      events[event]++;
      [request, lookup, reply, forward, decode].forEach(positive);
      assert.ok(Number.isSafeInteger(cpu) && cpu >= 0);
      assert.ok(nested <= lookup);
      if (event === 'hit') assert.equal(nested, 0);
      else positive(nested);
      if (t.mode === 'memfd') [map, release].forEach(positive);
      else assert.deepEqual([map, release], [0, 0]);
    }
  }
  assert.deepEqual(events, {hit: t.cache.hits, wait: t.cache.waits, compile: t.cache.misses});
}

function validate(data) {
  const input = plan(tickets);
  assert.equal(data.fixture, digest(input));
  assert.deepEqual([data.tickets, data.jobs, data.rounds, data.capacity, data.warmups],
    [tickets, jobs, rounds, capacity, 0]);
  assert.match(data.affinity, /^[0-9,-]+$/);
  for (const name of [...binaries, ...drivers.map(f => 'bench/frameworks/' + f), 'js/dom.js',
    'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html', 'transport/javascript.py', 'transport/session.py']) {
    assert.match(data.runtime[name], /^[a-f0-9]{64}$/);
  }
  const trials = [...schedule()];
  assert.equal(data.trials.length, trials.length);
  const first = data.trials.find(t => t.kind === 'profile');
  const sizes = first.profile[0][1].map(f => f.slice(0, 2));
  sizes.flat().forEach(positive);
  assert.deepEqual(sizes.slice(1).map(f => f[0]), [...input.loads, input.setup].map(s => Buffer.byteLength(s)));
  const page = first.cache.pageSize;
  positive(page);
  const sealed = sum(sizes.map(([, bytes]) => Math.ceil(bytes / page) * page));
  const peak = sum(sizes.flat()) + sizes.length * (Buffer.byteLength('https://inbox.test:443') + 1);
  for (const [i, t] of data.trials.entries()) {
    for (const [key, value] of Object.entries(trials[i])) assert.equal(t[key], value);
    assert.equal(Array.isArray(t.profile), t.kind === 'profile');
    assert.equal(Array.isArray(t.durations), t.kind === 'timed');
    validateTrial(t);
    if (t.mode === 'source') continue;
    const c = t.cache;
    assert.deepEqual([c.peak, c.fallbacks, c.pageSize, c.sealedBytes],
      [peak, 0, page, t.mode === 'memfd' ? sealed : 0]);
    if (t.kind === 'profile') validateProfile(t, sizes);
  }
  return sizes;
}

function tables(data, title) {
  const out = ['## ' + title, '', '### Cold batches', ''];
  const row = (...cells) => out.push('| ' + cells.join(' | ') + ' |');
  const group = (kind, width, mode) => data.trials.filter(t => t.kind === kind && t.width === width && t.mode === mode);
  const fixed = n => n.toFixed(2);
  const loads = data.trials.filter(t => t.kind === 'timed').map(t => t.load);
  out.push('Starting one-minute load averages ranged from ' + Math.min(...loads) + ' to ' + Math.max(...loads) + '.', '');
  row('Workers', 'Mode', 'Jobs/s', 'p50', 'p95', 'p99', 'CPU/job', 'Dispatcher CPU/job', 'Jobs/s by round');
  row('---:', '---', '---:', '---:', '---:', '---:', '---:', '---:', '---');
  for (const width of widths) for (const mode of modes) {
    const s = summarize(group('timed', width, mode));
    row(width, label(mode), fixed(s.rate), ...[s.median, s.p95, s.p99, s.cpu, s.driver].map(ms),
      s.rates.map(fixed).join(', '));
  }
  out.push('', '### Throughput change with memfd', '');
  row('Workers', 'Baseline', 'Change', 'Faster rounds');
  row('---:', '---', '---:', '---:');
  for (const width of widths) for (const mode of ['source', 'cached']) {
    const base = summarize(group('timed', width, mode));
    const mapped = summarize(group('timed', width, 'memfd'));
    row(width, label(mode), fixed(100 * (mapped.rate / base.rate - 1)) + '%',
      mapped.rates.filter((n, i) => n > base.rates[i]).length + '/' + rounds);
  }

  const profiles = widths.flatMap(width => modes.slice(1).map(mode => {
    const samples = group('profile', width, mode).flatMap(t => t.profile);
    return {width, mode: label(mode), samples, frames: samples.flatMap(([, frames]) => frames)};
  }));
  out.push('', '### Average time per traced job', '',
    'Each row covers 192 jobs. Lookup excludes the compile and wait columns. Decode CPU overlaps decode wall time.', '');
  row('Workers', 'Mode', 'Source', 'Lookup', 'Compile', 'Wait', 'Reply', 'Forward', 'Map + unmap',
    'Decode wall', 'Decode CPU', 'Total wall');
  row('---:', '---', ...Array(10).fill('---:'));
  for (const {width, mode, samples, frames} of profiles) {
    const avg = fn => ms(sum(frames.map(fn)) / samples.length);
    row(width, mode, ...[f => f[3], f => f[4] - f[5], f => f[2] === 'compile' ? f[5] : 0,
      f => f[2] === 'wait' ? f[5] : 0, f => f[6], f => f[7], f => f[8] + f[11], f => f[9], f => f[10], wall].map(avg));
  }
  out.push('', '### Jobs with four cache hits', '',
    'Delivery includes the reply, forwarding, mapping and unmapping. Total includes source transfer, lookup and decoding.', '');
  row('Workers', 'Mode', 'Jobs', 'Source p50', 'Source p95', 'Delivery p50', 'Delivery p95', 'Total p50', 'Total p95');
  row('---:', '---', ...Array(7).fill('---:'));
  for (const {width, mode, samples} of profiles) {
    const hits = samples.filter(([, frames]) => frames.every(f => f[2] === 'hit'));
    const pair = fn => stats(hits.map(([, frames]) => sum(frames.map(fn)))).map(ms);
    row(width, mode, hits.length, ...pair(f => f[3]), ...pair(delivery), ...pair(wall));
  }
  out.push('', '### Live memory in MiB', '', 'Each row is one checkpoint after the last script finished.', '');
  row('Workers', 'Mode', 'Processes', 'Dispatcher PSS', 'Python PSS', 'Child PSS', 'Total PSS',
    'Sealed pages', 'PSS + sealed pages');
  row('---:', '---', ...Array(7).fill('---:'));
  for (const t of data.trials.filter(t => t.kind === 'memory')) {
    const p = t.pssKiB, total = sum(Object.values(p)), pages = (t.cache?.sealedBytes ?? 0) / 1024;
    row(t.width, label(t.mode), t.processes,
      ...[p.dispatcher, p.python, p.children, total, pages, total + pages].map(n => fixed(n / 1024)));
  }
  return out.join('\n') + '\n';
}

function report(data, repeat) {
  for (const key of ['runtime', 'fixture', 'affinity', 'cpu', 'node', 'python', 'bundles', 'commit']) {
    assert.deepEqual(data[key], repeat[key]);
  }
  assert.ok(Date.parse(data.utc) < Date.parse(repeat.utc));
  const sizes = validate(data);
  assert.deepEqual(sizes, validate(repeat));
  return ['# Offline bytecode transport results', '',
    'See [methods and interpretation](../IPC.md). All times are in milliseconds. ' +
    'Each throughput row covers six uninstrumented batches of 96 jobs. Latency percentiles pool all 576 service times. ' +
    'Separate batches supply traces and memory readings.', '',
    '| Script | Source bytes | Serialized bytes |', '| --- | ---: | ---: |',
    ...['DOM bootstrap', 'React', 'React DOM', 'Setup'].map((name, i) => '| ' + name + ' | ' + sizes[i].join(' | ') + ' |'),
    '', tables(data, 'Initial run'), tables(repeat, 'Repeat')].join('\n');
}

module.exports = {validate, report};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f)))));
