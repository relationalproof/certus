const assert = require('node:assert/strict');
const fs = require('node:fs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {checkSchedule} = require('./execution-report.cjs');
const {stats} = require('./report.cjs');
const {schedule, engines, widths, tickets} = require('./concurrency.cjs');

const positive = n => assert.ok(Number.isSafeInteger(n) && n > 0);
const names = {quickjs: 'Certus', chromium: 'Chromium'};
const sum = values => values.reduce((a, b) => a + b, 0);

function validate(data) {
  assert.deepEqual(data.widths, widths);
  assert.equal(data.tickets, tickets);
  const input = plan(tickets);
  assert.equal(data.fixture, digest(input));
  positive(data.cpus);
  assert.match(data.affinity, /^[0-9,-]+$/);
  for (const file of ['bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js', 'js/dom.js',
    'transport/session.py', 'transport/javascript.py', 'bench/frameworks/spa.cjs',
    'bench/frameworks/worker.py', 'bench/frameworks/perf.cjs', 'bench/frameworks/burst.cjs',
    'bench/frameworks/concurrency.cjs']) assert.match(data.runtime[file], /^[a-f0-9]{64}$/);
  const early = ['launch', 'open', 'react', 'react-dom', 'setup', 'hydrate'];
  const late = input.steps.slice(1).map(s => s.name);
  let version;
  checkSchedule(data, schedule, row => {
    const {width, engine, sessions, tree, released} = row;
    positive(released);
    assert.ok(Number.isFinite(row.load) && row.load >= 0);
    assert.equal(sessions.length, width);
    const launch = sessions.some(t => t.failure?.stage === 'launch');
    if (launch) assert.ok(sessions.every(t => t.failure?.stage === 'launch'));
    if (engine === 'chromium' && !launch) {
      assert.match(row.chromium, /^\d+\./);
      version ??= row.chromium;
      assert.equal(row.chromium, version);
    } else assert.equal(row.chromium, undefined);

    for (const {ready, done, failure} of sessions) {
      positive(done);
      if (failure !== undefined) {
        assert.ok(['timeout', 'limit', 'runtime', 'mismatch'].includes(failure.cause));
        assert.ok((ready === undefined ? early : late).includes(failure.stage));
      }
      if (ready === undefined) {
        assert.ok(failure && done <= released);
      } else {
        positive(ready);
        assert.ok(ready <= released && released < done);
      }
    }
    if (sessions.some(t => t.failure)) {
      assert.equal(tree, null);
    } else {
      positive(tree.pssKiB);
      positive(tree.processes);
      if (engine === 'quickjs') assert.equal(tree.processes, 3 * width);
    }
  });
}

function summarize(rows) {
  const attempts = rows.flatMap(row => row.sessions);
  const completed = attempts.filter(t => !t.failure);
  const durations = rows.map(row => Math.max(row.released, ...row.sessions.map(t => t.done)));
  const interactions = rows.flatMap(row =>
    row.sessions.filter(t => !t.failure).map(t => t.done - row.released));
  const activeNs = sum(durations.map((end, i) => end - rows[i].released));
  return {
    attempts: attempts.length, failures: attempts.length - completed.length,
    perSecond: completed.length * 1e9 / sum(durations),
    activePerSecond: activeNs ? completed.length * 1e9 / activeNs : null,
    ready: completed.map(t => t.ready), elapsed: completed.map(t => t.done),
    interactions, durations, memory: rows.filter(r => r.tree).map(r => r.tree.pssKiB),
  };
}

function report(data) {
  validate(data);
  const lines = ['# Concurrent React inbox results', '',
    '[Method](../CONCURRENCY.md) · [Raw batches](concurrency.json)', '',
    'Each row covers 21 batches. Time and memory cells show median / nearest-rank p95. ' +
    'The batch clock starts before launch and stops at the last result. Rates divide completed sessions by total measured seconds.'];
  const row = cells => lines.push('| ' + cells.join(' | ') + ' |');
  const pair = (values, divisor = 1e6) => values.length ?
    stats(values).map(v => (v / divisor).toFixed(2)).join(' / ') : '—';
  const grouped = widths.flatMap(width => engines.map(engine => {
    const trials = data.trials.filter(t => t.width === width && t.engine === engine);
    return {width, name: names[engine], ...summarize(trials)};
  }));
  lines.push('', '## Throughput and failures', '',
    '| Sessions | Engine | Attempts | Failed | Failure rate | Completed/s | Batch time (ms) |',
    '| ---: | --- | ---: | ---: | ---: | ---: | ---: |');
  for (const group of grouped) {
    const {width, name, attempts, failures, perSecond, durations} = group;
    row([width, name, attempts, failures, (100 * failures / attempts).toFixed(2) + '%',
      perSecond.toFixed(2), pair(durations)]);
  }
  lines.push('', '## Successful session latency', '',
    'Times pool individual sessions. The ready clock ends after hydration checks. ' +
    'The last column starts when all sessions are ready or have failed to start.', '',
    '| Sessions | Engine | Ready (ms) | Start to completion (ms) | Eleven interactions (ms) |',
    '| ---: | --- | ---: | ---: | ---: |');
  for (const {width, name, ready, elapsed, interactions} of grouped) {
    row([width, name, pair(ready), pair(elapsed), pair(interactions)]);
  }
  lines.push('', '## After hydration', '',
    'The interaction rate counts completed eleven-action workflows per second after the synchronized release. ' +
    'PSS covers all engine descendants held open after the last result. Only fully successful batches have a memory sample.', '',
    '| Sessions | Engine | Workflows/s | PSS samples | Total PSS (MiB) | PSS per session (MiB) |',
    '| ---: | --- | ---: | ---: | ---: | ---: |');
  for (const {width, name, memory, activePerSecond} of grouped) {
    row([width, name, activePerSecond?.toFixed(2) ?? '—', memory.length,
      pair(memory, 1024), pair(memory, 1024 * width)]);
  }
  lines.push('', '## Paired timing comparisons', '',
    'Counts show how often Certus finished sooner / tied / finished later than Chromium in the same round. ' +
    'Only pairs with all sessions successful in both batches are included.', '',
    '| Sessions | Through release | Release through last result | Full batch |', '| ---: | ---: | ---: | ---: |');
  for (const width of widths) {
    const pairs = data.trials.filter(t => t.width === width);
    const counts = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    function times(t) {
      const end = Math.max(...t.sessions.map(s => s.done));
      return [t.released, end - t.released, end];
    }
    for (let i = 0; i < pairs.length; i += 2) {
      const [quick, chrome] = pairs[i].engine === 'quickjs' ? [pairs[i], pairs[i + 1]] : [pairs[i + 1], pairs[i]];
      if (!quick.tree || !chrome.tree) continue;
      const q = times(quick), c = times(chrome);
      for (let j = 0; j < q.length; j++) counts[j][1 + Math.sign(q[j] - c[j])]++;
    }
    row([width, ...counts.map(values => values.join(' / '))]);
  }
  const failures = new Map();
  for (const t of data.trials) for (const s of t.sessions) if (s.failure) {
    const key = [t.width, names[t.engine], s.failure.stage, s.failure.cause].join(' | ');
    failures.set(key, (failures.get(key) ?? 0) + 1);
  }
  if (failures.size) {
    lines.push('', '## Failure breakdown', '', '| Sessions | Engine | Stage | Cause | Count |',
      '| ---: | --- | --- | --- | ---: |');
    for (const [key, count] of failures) row([key, count]);
  }
  return lines.join('\n') + '\n';
}

module.exports = {validate, summarize, report};
if (require.main === module) process.stdout.write(report(JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))));
