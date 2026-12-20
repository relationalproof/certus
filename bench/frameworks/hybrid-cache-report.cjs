const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {capacity} = require('./batch-cache.cjs');
const {widths, localCapacity} = require('./local-cache.cjs');
const {counts} = require('./cache-throughput.cjs');
const {summarize} = require('./batch-cache-report.cjs');
const {validateTrials, memory, split} = require('./local-cache-report.cjs');
const {validateTimeline, compare, sustained} = require('./cache-throughput-report.cjs');
const {modes, rounds, schedule} = require('./hybrid-cache.cjs');
const {stats} = require('./report.cjs');

const sum = values => values.reduce((a, b) => a + b, 0);
const fixed = n => n.toFixed(2);
const ms = ns => fixed(ns / 1e6);

function validateFiles(t, sizes) {
  const copies = t.mode === 'source' ? 0 : t.mode === 'local' ? t.width : 1;
  const refs = t.mode === 'hybrid' ? t.width + 1 : copies;
  assert.equal(t.descriptors, refs * sizes.length);
  assert.deepEqual(t.objectSizes, sizes.flatMap(n => Array(copies).fill(n)));
  const page = (t.cache ?? t.lanes?.[0])?.pageSize;
  const sealed = sum(t.objectSizes.map(n => page * Math.ceil(n / page)));
  assert.equal(memory(t).sealed, sealed);
}

function validate(data) {
  const input = plan(tickets);
  assert.equal(data.fixture, digest(input));
  assert.deepEqual([data.tickets, data.counts, data.rounds, data.capacity, data.localCapacity, data.warmups],
    [tickets, counts, rounds, capacity, localCapacity, 0]);
  validateTrials(data, [...schedule()], ['cache-throughput.cjs', 'hybrid-cache.cjs']);
  const sizes = data.trials.find(t => t.kind === 'memory' && t.mode === 'memfd').objectSizes;
  assert.equal(sizes.length, 4);
  for (const n of sizes) assert.ok(Number.isSafeInteger(n) && n > 0);
  let previous = Date.parse(data.utc);
  for (const t of data.trials) {
    const start = Date.parse(t.utc);
    assert.ok(start >= previous);
    previous = start;
    if (t.kind === 'memory') {
      assert.equal(t.finished, undefined);
      validateFiles(t, sizes);
    } else {
      assert.equal(t.descriptors, undefined);
      assert.equal(t.objectSizes, undefined);
      validateTimeline(t);
    }
    if (t.mode === 'hybrid') {
      assert.equal(t.cache.hits + t.cache.waits + t.cache.misses, sum(t.lanes.map(c => c.misses)));
      assert.equal(sum(t.lanes.map(c => c.hits)), 4 * (t.count - t.width));
    }
  }
}

function groups(data) {
  const rows = [];
  for (const width of widths) for (const count of counts) {
    const controls = {};
    const trials = data.trials.filter(t => t.width === width && t.count === count);
    for (const mode of modes) {
      const samples = trials.filter(t => t.mode === mode);
      const first = samples.flatMap(t => split(t).first);
      controls[mode] = {batch: summarize(samples), warm: count > counts[0] ? sustained(samples) : null,
        first: stats(first)[0]};
    }
    rows.push({width, count, controls});
  }
  return rows;
}

function report(data) {
  validate(data);
  const results = groups(data);
  const loads = data.trials.filter(t => t.kind === 'sustained').map(t => t.load);
  const out = ['# Hybrid bytecode cache results', '',
    'See [methods and interpretation](../HYBRID-CACHE.md). Rates are jobs per second. Times are milliseconds. ' +
    'Each timed row pools four batches. Starting one-minute load averages ranged from ' +
    Math.min(...loads) + ' to ' + Math.max(...loads) + '.', ''];
  const row = (...cells) => out.push('| ' + cells.join(' | ') + ' |');
  for (const phase of ['batch', 'warm']) {
    const full = phase === 'batch';
    out.push(full ? '## Whole batches' : '## After warm-up', '',
      'Changes compare hybrid throughput with each baseline. Parentheses count faster hybrid rounds.', '');
    row('Workers', 'Jobs/batch', 'Source', 'Shared memfd', 'Local', 'Hybrid', 'vs. source', 'vs. shared', 'vs. local');
    row(...Array(9).fill('---:'));
    for (const {width, count, controls} of results) {
      const hybrid = controls.hybrid[phase];
      if (!hybrid) continue;
      const deltas = modes.slice(0, 3).map(mode => {
        const {change, wins} = compare(hybrid, controls[mode][phase]);
        return fixed(change) + '% (' + wins + '/' + rounds + ')';
      });
      row(width, count, ...modes.map(m => fixed(controls[m][phase].rate)), ...deltas);
    }
    out.push('', full ? '### Service times and CPU' : '### Warm completions', '');
    row('Workers', 'Jobs/batch', 'Mode', 'Jobs measured', 'p50', 'p95',
      ...(full ? ['p99', 'First p50', 'CPU/job', 'Dispatcher CPU/job'] : []), 'Jobs/s by round');
    row('---:', '---:', '---', ...Array(full ? 7 : 3).fill('---:'), '---');
    for (const {width, count, controls} of results) for (const mode of modes) {
      const s = controls[mode][phase];
      if (!s) continue;
      row(width, count, mode, full ? count * rounds : s.count, ms(s.median), ms(s.p95),
        ...(full ? [ms(s.p99), ms(controls[mode].first), ms(s.cpu), ms(s.driver)] : []),
        s.rates.map(fixed).join(', '));
    }
    out.push('');
  }
  out.push('## Hybrid cache activity', '',
    'The dispatcher receives only worker misses. Counts sum all four timed batches for each configuration.', '');
  row('Workers', 'Jobs/batch', 'Local hits', 'Requests to dispatcher', 'Shared hits', 'Waits', 'Compiles');
  row(...Array(7).fill('---:'));
  for (const {width, count} of results) {
    const trials = data.trials.filter(t => t.mode === 'hybrid' && t.width === width && t.count === count);
    const lanes = trials.flatMap(t => t.lanes);
    row(width, count, sum(lanes.map(c => c.hits)), sum(lanes.map(c => c.misses)),
      ...['hits', 'waits', 'misses'].map(k => sum(trials.map(t => t.cache[k]))));
  }
  out.push('', '## Live memory', '',
    'One checkpoint per configuration. Memory is in MiB. The final column adds each sealed file once.', '');
  row('Workers', 'Mode', 'Processes', 'Descriptors', 'Distinct files', 'Total PSS', 'Sealed pages', 'PSS + sealed pages');
  row('---:', '---', ...Array(6).fill('---:'));
  for (const t of data.trials.filter(t => t.kind === 'memory')) {
    const {pss, sealed, total} = memory(t);
    row(t.width, t.mode, t.processes, t.descriptors, t.objectSizes.length,
      ...[pss, sealed, total].map(n => fixed(n / 1048576)));
  }
  return out.join('\n') + '\n';
}

module.exports = {validate, validateFiles, report};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2]))));
