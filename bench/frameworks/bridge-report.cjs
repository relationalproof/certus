const assert = require('node:assert/strict');
const fs = require('node:fs');
const {order, expand, repeatRounds, repeatOrder} = require('./bridge.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {widths, rounds, minimum, targetNs} = require('./pool-profile.cjs');
const {summarize} = require('./sustained-report.cjs');

const {rounds: cpuRounds} = require('./bridge-cpu.cjs');
const {stats} = require('./report.cjs');
const versions = ['before', 'after'];
const phases = ['application', 'checks', 'isolation'];
const sum = a => a.reduce((n, x) => n + x, 0);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const hash = s => assert.match(s, /^[a-f0-9]{64}$/);

function counts(data, version, op) {
  const result = phases.map(phase => {
    const record = data.counts[version][phase];
    return op ? record[op] ?? 0 : sum(Object.values(record));
  });
  return [...result, sum(result)];
}

function validateEdits(data, input) {
  const groups = ['isolation', ...input.loads.map(() => 'application'), 'application',
    ...input.steps.flatMap(() => ['application', 'checks']), 'isolation'];
  for (const v of versions) {
    const rows = data.turns[v];
    assert.equal(rows?.length, groups.length);
    let epoch = 1;
    const counts = {application: {}, checks: {}, isolation: {}};
    for (const [i, turn] of rows.entries()) {
      assert.equal(turn.group, groups[i]);
      assert.equal(turn.budget, 32);
      positive(turn.nodes);
      assert.ok(Number.isSafeInteger(turn.writes) && turn.writes >= 0);
      if (turn.writes) epoch++;
      assert.equal(turn.epoch, epoch);
      assert.ok(turn.requests.length <= 128);
      const record = counts[turn.group];
      for (const [op] of turn.requests) record[op] = (record[op] || 0) + 1;
    }
    assert.deepEqual(counts, data.counts[v]);
  }
  assert.deepEqual(expand(data.turns.before), expand(data.turns.after),
    'the order, arguments, or per-turn effects changed');
}

function validate(data, baseline) {
  const expectedRounds = baseline ? repeatRounds : rounds;
  const runOrder = baseline ? repeatOrder : order;
  if (baseline) {
    assert.ok(data.turns && baseline.turns);
    for (const key of ['before', 'turns', 'affinity', 'cpu', 'linux', 'bundles', 'node', 'python']) {
      assert.deepEqual(data[key], baseline[key]);
    }
    for (const [file, digest] of Object.entries(baseline.runtime)) {
      // Only the scheduling entry point changed for the follow-up.
      if (file !== 'bench/frameworks/bridge.cjs') assert.equal(data.runtime[file], digest);
    }
  }
  const input = plan(tickets);
  assert.equal(data.tickets, tickets);
  assert.equal(data.fixture, digest(input));
  assert.deepEqual([data.rounds, data.warmups, data.minimum, data.targetNs], [expectedRounds, 1, minimum, targetNs]);
  hash(data.before);
  for (const file of ['js/dom.js', 'transport/javascript.py', 'transport/session.py',
    'bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js', 'bench/frameworks/pool_worker.py',
    'bench/frameworks/pool.cjs', 'bench/frameworks/pool-profile.cjs',
    'bench/frameworks/bridge_worker.py', 'bench/frameworks/bridge.cjs']) hash(data.runtime[file]);
  assert.notEqual(data.before, data.runtime['js/dom.js']);
  const ops = new Set();
  for (const v of versions) {
    const groups = data.counts[v];
    assert.deepEqual(Object.keys(groups).sort(), phases);
    for (const [phase, record] of Object.entries(groups)) {
      positive(Object.keys(record).length);
      for (const [op, n] of Object.entries(record)) {
        positive(n);
        if (phase === 'checks') assert.ok(['lookup', 'lookup-text', 'text'].includes(op));
        ops.add(op);
      }
    }
  }
  if (data.turns) {
    validateEdits(data, input);
  } else {
    for (const op of ops) {
      if (!['lookup', 'lookup-text', 'text'].includes(op)) {
        assert.deepEqual(counts(data, 'before', op), counts(data, 'after', op));
      }
    }
  }
  let index = 0;
  for (let round = 0; round < expectedRounds; round++) for (const {width, version} of runOrder(round)) {
    const t = data.trials[index++];
    assert.ok(t);
    assert.deepEqual([t.round, t.width, t.version], [round, width, version]);
    assert.ok(Number.isFinite(t.load) && t.load >= 0);
    positive(t.elapsed);
    assert.ok(t.elapsed >= targetNs);
    assert.equal(t.samples.length, width);
    let n = 0;
    for (const lane of t.samples) {
      assert.deepEqual(lane.failures, []);
      assert.equal(lane.profiles, undefined);
      positive(lane.durations.length);
      lane.durations.forEach(positive);
      n += lane.durations.length;
      assert.ok(sum(lane.durations) <= t.elapsed);
    }
    assert.ok(n >= minimum);
  }
  assert.equal(index, data.trials.length);
  return [...ops].sort();
}

function validateCpu(data, cpu) {
  for (const key of ['before', 'tickets', 'fixture', 'bundles', 'node', 'python', 'cpu', 'warmups']) {
    assert.deepEqual(cpu[key], data[key]);
  }
  for (const [path, digest] of Object.entries(data.runtime)) {
    if (!path.endsWith('/bridge_worker.py') && !path.endsWith('/pool-profile.cjs')) {
      assert.equal(cpu.runtime[path], digest);
    }
  }
  hash(cpu.runtime['bench/frameworks/bridge_cpu.py']);
  hash(cpu.runtime['bench/frameworks/bridge-cpu.cjs']);
  assert.match(cpu.affinity, /^\d+$/);
  assert.equal(cpu.rounds, cpuRounds);
  assert.equal(cpu.trials.length, cpuRounds);
  for (const [i, trial] of cpu.trials.entries()) {
    assert.equal(trial.first, versions[i % 2]);
    for (const v of versions) {
      positive(trial[v].adapter);
      positive(trial[v].children);
    }
  }
}

function report(data, cpu, repeat) {
  const ops = validate(data);
  const name = data.turns ? 'edits' : 'bridge';
  const lines = [data.turns ? '# Sibling edit comparison' : '# DOM read comparison', '',
    '[Method and interpretation](../' + name.toUpperCase() + '.md) · [Raw samples](' + name + '.json)', '',
    '## Requests per job', '',
    'Two separate untimed replays per version had identical counts. Application includes setup, hydration, and eleven interactions. Checks are the twelve inbox inspections. Isolation covers the two job marker probes.', '',
    '| Operation | Application before | Checks before | Isolation before | Total before | Application after | Checks after | Isolation after | Total after |',
    '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const ms = n => (n / 1e6).toFixed(2);
  for (const op of [...ops, undefined]) {
    row([op || '**Total**', ...versions.flatMap(v => counts(data, v, op))]);
  }
  if (data.turns) {
    lines.push('', '## Transactions with sibling edits', '',
      'Each row compares the same evaluation. The two request columns include all operations in the turn. Removals and appends count individual actions after expanding groups. Writes include other connected edits, such as text changes.', '',
      '| Turn | Requests before | Requests after | Removals | Appends | Writes | Epoch |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: |');
    const input = plan(tickets);
    const names = ['start', 'react', 'react-dom', 'setup',
      ...input.steps.flatMap(step => [step.name, 'check']), 'finish'];
    for (const [i, turn] of expand(data.turns.after).entries()) {
      const count = op => turn.requests.filter(r => r[0] === op).length;
      if (count('remove') || count('append')) row([names[i], data.turns.before[i].requests.length,
        data.turns.after[i].requests.length, count('remove'), count('append'), turn.writes, turn.epoch]);
    }
  }
  const runs = (width, v) => data.trials.filter(t => t.width === width && t.version === v);
  lines.push('', '## Closed-loop throughput and latency', '',
    'Each row pools four runs. Rate uses total jobs divided by total seconds. The range shows individual run rates. Latency percentiles use nearest rank.', '',
    '| Workers | Version | Jobs | Jobs/s | Range | Median (ms) | p95 (ms) | p99 (ms) |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |');
  for (const width of widths) for (const v of versions) {
    const s = summarize(runs(width, v));
    row([width, v, s.attempts, s.rate.toFixed(2),
      Math.min(...s.rates).toFixed(2) + '–' + Math.max(...s.rates).toFixed(2), ...s.latency.map(ms)]);
  }
  lines.push('', '## Adjacent pairs', '',
    'Each pair shows before / after, regardless of which ran first. Load is the starting one-minute host load average.', '',
    '| Workers | Round | First | Load | Jobs/s | p95 (ms) | p99 (ms) |',
    '| ---: | ---: | --- | ---: | ---: | ---: | ---: |');
  for (const width of widths) for (let r = 0; r < rounds; r++) {
    const pair = versions.map(v => runs(width, v)[r]);
    const first = order(r).find(t => t.width === width).version;
    const values = pair.map(t => summarize([t]));
    const compare = f => values.map(f).join(' / ');
    row([width, r + 1, first, pair.map(t => t.load.toFixed(2)).join(' / '),
      compare(s => s.rate.toFixed(2)), compare(s => ms(s.latency[1])), compare(s => ms(s.latency[2]))]);
  }
  if (repeat) {
    validate(repeat, data);
    lines.push('', '## Follow-up at 16 workers', '',
      'The [eight new pairs](edits-repeat.json) are separate from the first four. Values show before / after. The final row pools jobs and elapsed seconds for throughput and individual durations for percentiles.', '',
      '| Round | First | Load | Jobs | Jobs/s | p95 (ms) | p99 (ms) |',
      '| ---: | --- | ---: | ---: | ---: | ---: | ---: |');
    for (let r = 0; r <= repeatRounds; r++) {
      const all = r === repeatRounds;
      const trials = repeat.trials.filter(t => all || t.round === r);
      const sides = versions.map(v => trials.filter(t => t.version === v));
      const values = sides.map(summarize);
      const compare = f => values.map(f).join(' / ');
      row([all ? 'All' : r + 1, all ? '—' : trials[0].version,
        all ? '—' : sides.map(s => s[0].load.toFixed(2)).join(' / '),
        compare(s => s.attempts), compare(s => s.rate.toFixed(2)),
        compare(s => ms(s.latency[1])), compare(s => ms(s.latency[2]))]);
    }
  }
  validateCpu(data, cpu);
  lines.push('', '## Single-CPU pairs', '',
    'Median CPU milliseconds in 40 alternating [job pairs](' + name + '-cpu.json). The paired column takes the median of after minus before. The total adds both costs within each job before taking medians.', '',
    '| Process | Before | After | Paired difference | Lower after |',
    '| --- | ---: | ---: | ---: | ---: |');
  for (const [label, value] of [
    ['Python', r => r.adapter],
    ['Rattle and QuickJS', r => r.children],
    ['Total', r => r.adapter + r.children],
  ]) {
    const median = fn => ms(stats(cpu.trials.map(fn))[0]);
    const delta = r => value(r.after) - value(r.before);
    row([label, ...versions.map(v => median(r => value(r[v]))), median(delta),
      cpu.trials.filter(t => delta(t) < 0).length + ' / ' + cpuRounds]);
  }
  return lines.join('\n') + '\n';
}

module.exports = {validate, validateCpu, report, counts};
if (require.main === module) process.stdout.write(report(...process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f, 'utf8')))));
