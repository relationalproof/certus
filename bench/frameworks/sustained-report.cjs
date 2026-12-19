const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {stats} = require('./report.cjs');
const {tickets, widths} = require('./concurrency.cjs');
const {modes} = require('./pool.cjs');
const {schedule, checkpoints, targetNs, minimum} = require('./sustained.cjs');

const extended = require('./long-run.cjs');

const names = {fresh: 'Fresh', pool: 'Pool', reuse: 'Reuse'};
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const sum = values => values.reduce((total, n) => total + n, 0);
const median = values => stats(values)[0];

function validate(data, followup) {
  const input = plan(tickets);
  assert.equal(data.fixture, digest(input));
  assert.equal(data.tickets, tickets);
  assert.equal(data.warmups, 1);
  assert.equal(data.rounds, 3);
  assert.equal(data.targetNs, targetNs);
  assert.equal(data.minimum, minimum);
  positive(data.cpus);
  assert.match(data.affinity, /^[0-9,-]+$/);
  for (const name of ['bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js', 'js/dom.js',
    'transport/session.py', 'transport/javascript.py', 'bench/frameworks/perf.cjs',
    'bench/frameworks/pool_worker.py', 'bench/frameworks/pool.cjs', 'bench/frameworks/sustained.cjs',
    'bench/frameworks/spa.cjs']) assert.match(data.runtime[name], /^[0-9a-f]{64}$/);
  const stages = ['prepare', 'open', 'react', 'react-dom', 'setup', 'finish', ...input.steps.map(s => s.name)];
  function check(trial, mode, width, duration, count) {
    assert.ok(Number.isFinite(trial.load) && trial.load >= 0);
    if (mode === 'fresh') assert.equal(trial.prepare, 0);
    else positive(trial.prepare);
    [trial.before, trial.after, trial.elapsed].forEach(positive);
    assert.ok(trial.elapsed >= duration);
    assert.equal(trial.samples.length, width);
    let attempts = 0;
    for (const {durations, failures} of trial.samples) {
      positive(durations.length);
      durations.forEach(positive);
      assert.ok(sum(durations) <= trial.elapsed, 'overlapping jobs on one lane');
      attempts += durations.length;
      let previous = -1;
      for (const {job, cause, stage} of failures) {
        assert.ok(Number.isInteger(job) && job > previous && job < durations.length);
        assert.ok(stages.includes(stage));
        assert.ok(['timeout', 'mismatch', 'runtime', 'limit'].includes(cause));
        previous = job;
      }
    }
    assert.ok(attempts >= count);
  }
  let index = 0;
  for (let round = 0; round < data.rounds; round++) for (const {mode, width} of schedule(round)) {
    const trial = data.trials[index++];
    assert.ok(trial, 'missing trial');
    assert.deepEqual([trial.round, trial.mode, trial.width], [round, mode, width]);
    check(trial, mode, width, targetNs, minimum);
  }
  assert.equal(data.trials.length, index);
  if (followup) {
    for (const key of ['tickets', 'fixture', 'cpu', 'cpus', 'affinity', 'node', 'python', 'bundles', 'versions']) {
      assert.deepEqual(followup[key], data[key]);
    }
    for (const [file, hash] of Object.entries(data.runtime)) {
      if (file !== 'bench/frameworks/sustained.cjs') assert.equal(followup.runtime[file], hash);
    }
    assert.match(followup.runtime['bench/frameworks/long-run.cjs'], /^[0-9a-f]{64}$/);
    assert.equal(followup.rounds, 1);
    assert.equal(followup.warmups, 1);
    assert.equal(followup.targetNs, extended.targetNs);
    assert.equal(followup.minimum, extended.minimum);
    assert.deepEqual(followup.trials.map(t => t.mode), modes);
    for (const t of followup.trials) {
      assert.equal(t.width, extended.width);
      check(t, t.mode, t.width, extended.targetNs, extended.minimum);
    }
  }
  assert.deepEqual(data.growth.map(t => t.mode), modes);
  for (const {samples} of data.growth) {
    assert.deepEqual(samples.map(t => t.count), checkpoints);
    samples.forEach(t => positive(t.pssKiB));
  }
}

function summarize(trials) {
  const successful = [];
  let attempts = 0;
  const rates = trials.map(trial => {
    const start = successful.length;
    for (const {durations, failures} of trial.samples) {
      const excluded = new Set(failures.map(f => f.job));
      durations.forEach((ns, i) => {
        if (!excluded.has(i)) successful.push(ns);
      });
      attempts += durations.length;
    }
    return (successful.length - start) * 1e9 / trial.elapsed;
  });
  successful.sort((a, b) => a - b);
  return {
    attempts, failed: attempts - successful.length,
    rate: successful.length * 1e9 / sum(trials.map(t => t.elapsed)), rates,
    latency: successful.length ? [...stats(successful), successful[Math.ceil(successful.length * 0.99) - 1]] : [],
  };
}

function report(data, followup) {
  validate(data, followup);
  const lines = ['# Sustained inbox results', '',
    '[Method and interpretation](../SUSTAINED.md) · [Raw timings and memory samples](sustained.json)', '',
    'Each row combines three closed-loop trials. Rates count successes per measured second, including the time spent on failures and draining active jobs. Latency percentiles pool successful jobs only.',
    '', '## Throughput and latency', '',
    '| Workers | Mode | Jobs | Failures | Jobs/s | Range across runs | Median (ms) | p95 (ms) | p99 (ms) |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const ms = n => (n / 1e6).toFixed(2);
  const mib = n => (n / 1024).toFixed(2);
  const groups = widths.flatMap(width => modes.map(mode => ({
    width, mode, trials: data.trials.filter(t => t.width === width && t.mode === mode),
  })));
  for (const {width, mode, trials} of groups) {
    const {attempts, failed, rates, rate, latency} = summarize(trials);
    const range = [Math.min(...rates), Math.max(...rates)].map(n => n.toFixed(2)).join('–');
    row([width, names[mode], attempts, failed, rate.toFixed(2), range,
      ...(latency.length ? latency.map(ms) : ['—', '—', '—'])]);
  }
  lines.push('', '## Preparation and occupied memory', '',
    'Preparation is the median time to start all idle adapters and Rattle sessions. Fresh jobs pay for startup inside the timer. PSS values cover all occupied workers. Changes are medians of within-run differences.', '',
    '| Workers | Mode | Preparation (ms) | Before (MiB) | After (MiB) | Change (MiB) |',
    '| ---: | --- | ---: | ---: | ---: | ---: |');
  for (const {width, mode, trials} of groups) {
    row([width, names[mode], mode === 'fresh' ? '—' : ms(median(trials.map(t => t.prepare))),
      ...[t => t.before, t => t.after, t => t.after - t.before].map(f => mib(median(trials.map(f))))]);
  }
  lines.push('', '## Separate four-worker memory run', '',
    'Each point is one combined PSS snapshot in MiB while all four documents are still open.', '');
  row(['Mode', ...checkpoints.map(n => 'Job ' + n), 'Last minus first']);
  row(['---', ...checkpoints.map(() => '---:'), '---:']);
  for (const {mode, samples} of data.growth) {
    row([names[mode], ...samples.map(t => mib(t.pssKiB)), mib(samples.at(-1).pssKiB - samples[0].pssKiB)]);
  }
  if (followup) {
    lines.push('', '## Extended run at 32 workers', '',
      'Each mode ran once for at least 30 seconds and admitted at least 320 jobs. ' +
      'The [extended samples](long-run.json) are separate from the three-run tables above.', '',
      '| Mode | Jobs | Failures | Seconds | Jobs/s | Median (ms) | p95 (ms) | p99 (ms) | Jobs per worker (min–max) | PSS before / after (MiB) |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
    for (const trial of followup.trials) {
      const {attempts, failed, rate, latency} = summarize([trial]);
      const counts = trial.samples.map(s => s.durations.length);
      row([names[trial.mode], attempts, failed, (trial.elapsed / 1e9).toFixed(2), rate.toFixed(2),
        ...(latency.length ? latency.map(ms) : ['—', '—', '—']),
        Math.min(...counts) + '–' + Math.max(...counts), mib(trial.before) + ' / ' + mib(trial.after)]);
    }
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, summarize, validate};
if (require.main === module) {
  const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
  process.stdout.write(report(...process.argv.slice(2).map(read)));
}
