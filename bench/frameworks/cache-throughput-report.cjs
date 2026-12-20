const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {capacity} = require('./batch-cache.cjs');
const {widths, modes, localCapacity} = require('./local-cache.cjs');
const {summarize} = require('./batch-cache-report.cjs');
const {validateTrials} = require('./local-cache-report.cjs');
const {rounds, counts, schedule, warm} = require('./cache-throughput.cjs');
const {stats} = require('./report.cjs');

const sum = xs => xs.reduce((a, b) => a + b, 0);
const fixed = x => x.toFixed(2);
const ms = ns => fixed(ns / 1e6);

function validateTimeline(t) {
  assert.equal(t.finished.length, t.count);
  let i = 0;
  for (const jobs of t.laneJobs) {
    let previous = 0;
    for (let j = 0; j < jobs; j++, i++) {
      const end = t.finished[i];
      assert.ok(Number.isSafeInteger(end) && end <= t.elapsed);
      assert.ok(end - t.durations[i] >= previous, 'overlapping jobs on one worker');
      previous = end;
    }
  }
  assert.equal(i, t.count);
  warm(t);
}

function validate(data) {
  assert.equal(data.fixture, digest(plan(tickets)));
  assert.deepEqual([data.tickets, data.counts, data.rounds, data.capacity, data.localCapacity, data.warmups],
    [tickets, counts, rounds, capacity, localCapacity, 0]);
  validateTrials(data, [...schedule()], ['cache-throughput.cjs']);
  let previous = Date.parse(data.utc);
  for (const t of data.trials) {
    const start = Date.parse(t.utc);
    assert.ok(start >= previous);
    previous = start;
    validateTimeline(t);
  }
}

function sustained(trials, skip = counts[0]) {
  const windows = trials.map(t => warm(t, skip));
  const durations = trials.flatMap((t, i) => t.durations.filter((_, j) =>
    t.finished[j] > windows[i].start && t.finished[j] <= windows[i].end));
  const count = sum(windows.map(w => w.count));
  assert.equal(durations.length, count);
  const [median, p95] = stats(durations);
  return {count, rate: 1e9 * count / sum(windows.map(w => w.elapsed)), median, p95,
    rates: windows.map(w => 1e9 * w.count / w.elapsed)};
}

function compare(local, baseline) {
  assert.equal(local.rates.length, baseline.rates.length);
  return {
    change: 100 * (local.rate / baseline.rate - 1),
    wins: local.rates.filter((rate, i) => rate > baseline.rates[i]).length,
  };
}

// Each prefix uses the dispatcher's time origin, including worker startup.
// Never estimate a crossover by interpolating between separate cold batches.
function prefixes(trials, step = counts[0]) {
  const ends = trials.map(t => [...t.finished].sort((a, b) => a - b));
  const result = [];
  for (let n = step; n <= trials[0].count; n += step) {
    const elapsed = ends.map(ns => ns[n - 1]);
    result.push({count: n, rate: 1e9 * n * trials.length / sum(elapsed),
      rates: elapsed.map(ns => 1e9 * n / ns)});
  }
  return result;
}

function report(data) {
  validate(data);
  const groups = [];
  for (const width of widths) for (const count of counts) {
    const modesAtSize = modes.map(mode => {
      const trials = data.trials.filter(t => t.width === width && t.count === count && t.mode === mode);
      return [mode, {batch: summarize(trials), warm: count > counts[0] ? sustained(trials) : null}];
    });
    groups.push({width, count, results: Object.fromEntries(modesAtSize)});
  }
  const loads = data.trials.map(t => t.load);
  const out = ['# Sustained batch cache results', '',
    'See [methods and interpretation](../CACHE-THROUGHPUT.md). Rates are jobs per second, times are milliseconds. ' +
    'Each row pools three batches. Starting one-minute load averages ranged from ' +
    Math.min(...loads) + ' to ' + Math.max(...loads) + '.', ''];
  const row = (...cells) => out.push('| ' + cells.join(' | ') + ' |');
  const delta = (local, base) => {
    const {change, wins} = compare(local, base);
    return fixed(change) + '% (' + wins + '/' + rounds + ')';
  };
  for (const phase of ['batch', 'warm']) {
    const full = phase === 'batch';
    out.push(full ? '## Whole batch' : '## After warm-up', '',
      'Parentheses show how often local caching was faster in the same round.', '');
    row('Workers', 'Jobs/batch', 'Source', 'Shared memfd', 'Local', 'Local vs. source', 'Local vs. shared');
    row(...Array(7).fill('---:'));
    for (const {width, count, results} of groups) {
      const {source, memfd, local} = results;
      if (!local[phase]) continue;
      row(width, count, ...modes.map(mode => fixed(results[mode][phase].rate)),
        delta(local[phase], source[phase]), delta(local[phase], memfd[phase]));
    }
    out.push('', '### ' + (full ? 'End-to-end rates and job service times' : 'Completion rates and job service times'), '');
    row('Workers', 'Jobs/batch', 'Mode', 'Jobs measured', 'p50', 'p95', ...(full ? ['p99', 'CPU/job'] : []),
      'Jobs/s by round');
    row('---:', '---:', '---', ...Array(full ? 5 : 3).fill('---:'), '---');
    for (const {width, count, results} of groups) for (const mode of modes) {
      const s = results[mode][phase];
      if (!s) continue;
      row(width, count, mode, full ? count * rounds : s.count, ms(s.median), ms(s.p95),
        ...(full ? [ms(s.p99), ms(s.cpu)] : []), s.rates.map(fixed).join(', '));
    }
    out.push('');
  }
  out.push('## Timing boundaries', '',
    'The start rank is the number of completed jobs excluded before the warm window. ' +
    'The final interval runs from the last decoded reply through dispatcher shutdown. Values follow round order.', '');
  row('Workers', 'Jobs/batch', 'Mode', 'Warm start ranks', 'Final intervals (ms)');
  row('---:', '---:', '---', '---', '---');
  for (const {width, count} of groups) for (const mode of modes) {
    const trials = data.trials.filter(t => t.width === width && t.count === count && t.mode === mode);
    const ranks = trials.map(t => {
      const window = warm(t);
      return window ? t.finished.filter(ns => ns <= window.start).length : null;
    });
    row(width, count, mode, count > counts[0] ? ranks.join(', ') : '—',
      trials.map(t => ms(t.elapsed - Math.max(...t.finished))).join(', '));
  }
  out.push('', '## Progress within the 1,536-job batches', '',
    'Each checkpoint compares cumulative jobs per second from dispatcher start through that completion. ' +
    'Work continues after intermediate checkpoints. The last checkpoint excludes shutdown. ' +
    'Parentheses count rounds in which local caching reached that checkpoint first against the named baseline.', '');
  row('Completed', '16 vs. source', '16 vs. shared', '32 vs. source', '32 vs. shared');
  row(...Array(5).fill('---:'));
  const curves = widths.map(width => Object.fromEntries(modes.map(mode => [mode,
    prefixes(data.trials.filter(t => t.width === width && t.mode === mode && t.count === counts.at(-1)))])));
  for (const [i, point] of curves[0].local.entries()) {
    row(point.count, ...curves.flatMap(c => [delta(c.local[i], c.source[i]), delta(c.local[i], c.memfd[i])]));
  }
  return out.join('\n') + '\n';
}

module.exports = {validate, validateTimeline, sustained, compare, prefixes, report};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2]))));
