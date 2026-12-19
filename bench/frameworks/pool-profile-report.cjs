const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {summarize} = require('./sustained-report.cjs');
const {widths, schedule, rounds, targetNs, minimum, files} = require('./pool-profile.cjs');

const sum = values => values.reduce((a, b) => a + b, 0);
const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const counter = n => assert.ok(Number.isSafeInteger(n) && n >= 0);

function split(ns, p) {
  positive(ns);
  for (const key of ['open', 'evaluate', 'finish', 'exchange', 'host', 'bridge', 'service',
    'page', 'calls', 'jsCpu', 'bridgeCpu', 'pythonCpu', 'pageCpu']) positive(p[key]);
  for (const key of ['jsWait', 'pythonWait', 'pageWait']) counter(p[key]);
  const wall = {
    driver: ns - p.open - p.evaluate - p.finish,
    lifecycle: p.open + p.finish,
    adapter: p.evaluate - p.exchange - p.host,
    transactions: p.host,
    worker: p.exchange - p.bridge,
    transfer: p.bridge - p.service,
    handling: p.service - p.page,
    page: p.page,
  };
  Object.values(wall).forEach(counter);
  assert.equal(sum(Object.values(wall)), ns);
  assert.ok(p.bridgeCpu <= p.jsCpu);
  return {...p, ...wall, ns, jsOther: p.jsCpu - p.bridgeCpu};
}

function validate(data) {
  assert.equal(data.tickets, tickets);
  assert.equal(data.fixture, digest(plan(tickets)));
  assert.equal(data.warmups, 1);
  assert.equal(data.rounds, rounds);
  assert.equal(data.minimum, minimum);
  assert.equal(data.targetNs, targetNs);
  positive(data.cpus);
  assert.match(data.affinity, /^[0-9,-]+$/);
  for (const file of [...files, 'bazel-bin/js/certus_js', 'bazel-bin/parse/certus_html',
    'bench/frameworks/pool_profile.py', 'bench/frameworks/pool-profile.cjs',
    'bench/frameworks/pool_worker.py', 'bench/frameworks/pool.cjs', 'bench/frameworks/spa.cjs',
    'transport/session.py', 'transport/javascript.py', 'js/dom.js']) {
    assert.match(data.runtime[file], /^[0-9a-f]{64}$/);
  }
  let index = 0, calls;
  for (let round = 0; round < rounds; round++) for (const {mode, width} of schedule(round)) {
    const t = data.trials[index++];
    assert.ok(t);
    assert.deepEqual([t.round, t.mode, t.width], [round, mode, width]);
    assert.ok(Number.isFinite(t.load) && t.load >= 0);
    positive(t.driver.cpu);
    counter(t.driver.wait);
    positive(t.elapsed);
    assert.ok(t.elapsed >= targetNs);
    assert.equal(t.samples.length, width);
    let jobs = 0;
    for (const lane of t.samples) {
      assert.deepEqual(lane.failures, []);
      positive(lane.durations.length);
      jobs += lane.durations.length;
      lane.durations.forEach(positive);
      assert.ok(sum(lane.durations) <= t.elapsed);
      if (mode === 'control') {
        assert.equal(lane.profiles, undefined);
        continue;
      }
      assert.equal(lane.profiles?.length, lane.durations.length);
      for (const [i, ns] of lane.durations.entries()) {
        const row = split(ns, lane.profiles[i]);
        calls ??= row.calls;
        assert.equal(row.calls, calls, 'bridge count changed within the fixed workload');
      }
    }
    assert.ok(jobs >= minimum);
  }
  assert.equal(index, data.trials.length);
  return calls;
}

function groups(trials) {
  const rows = trials.flatMap(t => t.samples.flatMap(lane =>
    lane.durations.map((ns, i) => split(ns, lane.profiles[i]))));
  rows.sort((a, b) => b.ns - a.ns);
  return [rows, rows.slice(0, Math.ceil(rows.length / 20))];
}

function report(data) {
  const calls = validate(data);
  const lines = ['# Pool profiling results', '',
    '[Method and interpretation](../POOL-PROFILE.md) · [Per-job samples](pool-profile.json)', '',
    '## Paired controls', '',
    'Rates pool completed jobs and elapsed seconds across four runs. The range covers individual run rates. Latencies are in milliseconds. Driver CPU and runnable wait are percentages of elapsed time for the Node.js main thread.', '',
    '| Workers | Mode | Jobs | Jobs/s | Range | Median | p95 | p99 | Driver CPU | Driver wait |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const ms = n => (n / 1e6).toFixed(2);
  const sets = [];
  for (const width of widths) for (const mode of ['control', 'profile']) {
    const trials = data.trials.filter(t => t.width === width && t.mode === mode);
    const {attempts, latency, rate, rates} = summarize(trials);
    const elapsed = sum(trials.map(t => t.elapsed));
    const percent = key => (100 * sum(trials.map(t => t.driver[key])) / elapsed).toFixed(2) + '%';
    row([width, mode, attempts, rate.toFixed(2),
      Math.min(...rates).toFixed(2) + '–' + Math.max(...rates).toFixed(2),
      ...latency.map(ms), percent('cpu'), percent('wait')]);
    if (mode === 'profile') groups(trials).forEach((rows, i) =>
      sets.push({width, group: i ? 'Slowest 5%' : 'All', rows}));
  }
  function means(keys) {
    for (const {width, group, rows} of sets) {
      row([width, group, rows.length, ...keys.map(key => ms(sum(rows.map(r => r[key])) / rows.length))]);
    }
  }
  lines.push('', '## Wall time by job', '',
    'Mean milliseconds in the same jobs. The eight components sum to the job time before rounding. The slowest group takes the longest 5% of profiled jobs at each width, rounded up.', '',
    '| Workers | Group | Jobs | Total | Driver and pipes | Open and finish | Adapter | Begin and commit | Exchange outside bridge | Bridge transfer | Bridge handling | Rattle round trips |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
  means(['ns', 'driver', 'lifecycle', 'adapter', 'transactions', 'worker', 'transfer', 'handling', 'page']);
  lines.push('', '## CPU and runnable wait', '',
    'Mean milliseconds for the same groups. Each profiled job made ' + calls + ' synchronous bridge calls. Bridge wall time spans the last three components above. CPU and runnable wait overlap the wall intervals.', '',
    '| Workers | Group | Jobs | Bridge wall | QuickJS CPU outside bridge | Bridge CPU in QuickJS | Python CPU | Rattle CPU | QuickJS wait | Python wait | Rattle wait |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
  means(['bridge', 'jsOther', 'bridgeCpu', 'pythonCpu', 'pageCpu', 'jsWait', 'pythonWait', 'pageWait']);
  lines.push('', '## Variation within each profiled run', '',
    'Each pair shows mean milliseconds for all jobs and for the slowest 5% selected within that run. Load is the host one-minute load average at the start.', '',
    '| Workers | Round | Load | Jobs | Total | Bridge | Driver and pipes | QuickJS CPU | QuickJS wait | Python wait |',
    '| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
  for (const width of widths) {
    for (const trial of data.trials.filter(t => t.width === width && t.mode === 'profile')) {
      const pair = groups([trial]);
      const compare = key => pair.map(rows => ms(sum(rows.map(r => r[key])) / rows.length)).join(' / ');
      row([width, trial.round + 1, trial.load.toFixed(2), pair[0].length,
        ...['ns', 'bridge', 'driver', 'jsCpu', 'jsWait', 'pythonWait'].map(compare)]);
    }
  }
  return lines.join('\n') + '\n';
}

module.exports = {split, groups, validate, report};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))));
