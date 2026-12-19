const assert = require('node:assert/strict');
const fs = require('node:fs');
const {frameworks} = require('./perf.cjs');
const {schedule, sizes} = require('./scale.cjs');
const {stats} = require('./report.cjs');

const operations = ['mount', 'insert', 'remove'];
const names = {preact: 'Preact', vue: 'Vue', react: 'React',
  before: 'Certus before', after: 'Certus after', chromium: 'Chromium'};

const duration = n => assert.ok(Number.isSafeInteger(n) && n > 0);

function validatePairs(arena, data) {
  for (const rounds of [arena.rounds, data.rounds]) assert.ok(Number.isInteger(rounds) && rounds > 0);
  assert.equal(arena.sha256.before, data.before);
  assert.equal(arena.sha256.after, data.runtime['bazel-bin/parse/certus_html']);
  assert.notEqual(arena.sha256.before, arena.sha256.after);
  assert.deepEqual(data.sizes, sizes);
  assert.deepEqual(arena.cases.map(row => row.rows), sizes);
  for (const row of arena.cases) {
    assert.equal(row.samples_ns.length, arena.rounds);
    row.samples_ns.forEach((pair, i) => {
      assert.deepEqual(Object.keys(pair), i % 2 ? ['after', 'before'] : ['before', 'after']);
      duration(pair.before);
      duration(pair.after);
    });
  }
  validateTrials(data);
}

function validateTrials(data) {
  let index = 0;
  for (let round = 1; round <= data.rounds; round++) {
    for (const expected of schedule(round)) {
      const row = data.trials[index++];
      assert.equal(row.round, round);
      const {engine, framework, size, blocked, ns} = row;
      assert.deepEqual({engine, framework, size}, expected);
      if (engine === 'chromium') assert.ok(!blocked);
      if (blocked) {
        assert.equal(row.error, 'DOM call limit exceeded (JS context reset)');
        assert.ok(operations.includes(blocked));
      } else assert.equal(row.error, undefined);
      assert.deepEqual(Object.keys(ns), blocked ? operations.slice(0, operations.indexOf(blocked)) : operations);
      Object.values(ns).forEach(duration);
    }
  }
  assert.equal(data.trials.length, index);
}

function validate(arena, data, calls) {
  validatePairs(arena, data);
  assert.ok(!arena.operation || arena.operation === 'append');
  assert.deepEqual(calls.map(c => [c.framework, c.size]), frameworks.flatMap(f => sizes.map(s => [f, s])));
  for (const c of calls) {
    assert.equal(c.operation, 'mount');
    assert.equal(c.attempts, Object.values(c.calls).reduce((a, b) => a + b));
    assert.ok(c.blocked ? c.attempts === 129 : c.attempts > 0 && c.attempts <= 128);
  }
}

function report(arena, data, calls) {
  validate(arena, data, calls);
  const lines = ['# Append and list scaling samples', '',
    'See the [method and findings](../APPEND.md). Each timing shows median / nearest-rank p95 in milliseconds.',
    '', '## Direct arena construction', '',
    '| Rows | Before | After | Ratio of medians |',
    '| ---: | ---: | ---: | ---: |'];
  const format = values => stats(values).map(n => (n / 1e6).toFixed(3)).join(' / ');
  for (const row of arena.cases) {
    const before = row.samples_ns.map(s => s.before);
    const after = row.samples_ns.map(s => s.after);
    const ratio = stats(before)[0] / stats(after)[0];
    lines.push(`| ${row.rows} | ${format(before)} | ${format(after)} | ${ratio.toFixed(2)}× |`);
  }
  lines.push('', '## Paired Certus mounts', '',
    'Each pair uses the same round, framework, and list size. Both mounts must complete to count.',
    '', '| Framework | Rows | Faster after | Tied | Slower after |',
    '| --- | ---: | ---: | ---: | ---: |');
  for (const f of frameworks) for (const size of sizes) {
    const timings = engine => data.trials.filter(t => t.framework === f && t.size === size && t.engine === engine);
    const before = timings('before'), after = timings('after');
    const counts = [0, 0, 0];
    for (const [i, row] of before.entries()) {
      const a = row.ns.mount, b = after[i].ns.mount;
      if (a && b) counts[1 + Math.sign(b - a)]++;
    }
    if (counts.some(Boolean)) lines.push('| ' + [names[f], size, ...counts].join(' | ') + ' |');
  }
  lines.push('', '## Single framework lists', '',
    'Every size starts on a fresh page. A dash means no verified timing. A blocked mount prevents the two updates on that page.',
    '', '| Framework | Rows | Engine | Mount | Move and insert | Remove | Blocked |',
    '| --- | ---: | --- | ---: | ---: | ---: | --- |');
  for (const f of frameworks) for (const size of sizes) {
    for (const engine of ['before', 'after', 'chromium']) {
      const rows = data.trials.filter(t => t.framework === f && t.size === size && t.engine === engine);
      const cells = operations.map(op => {
        const values = rows.map(row => row.ns[op]).filter(n => n !== undefined);
        return values.length ? format(values) : '—';
      });
      const blocked = operations.map(op => [op, rows.filter(t => t.blocked === op).length])
        .filter(([, n]) => n).map(([op, n]) => op + ' × ' + n).join(', ');
      lines.push('| ' + [names[f], size, names[engine], ...cells, blocked || 0].join(' | ') + ' |');
    }
  }
  lines.push('', '## Untimed Certus mount requests', '',
    'Counts include the first rejected request. A blocked attempt gives a lower bound on the work needed to mount.',
    '', '| Framework | Rows | Attempts | Construction batches | Individual appends | Text assignments | Result |',
    '| --- | ---: | ---: | ---: | ---: | ---: | --- |');
  for (const row of calls) {
    const c = row.calls;
    lines.push('| ' + [names[row.framework], row.size, row.attempts, c.build || 0, c.append || 0,
      c['set-text'] || 0, row.blocked ? 'Blocked' : 'Completed'].join(' | ') + ' |');
  }
  return lines.join('\n') + '\n';
}

module.exports = {report, validate, validatePairs, validateTrials};
if (require.main === module) {
  const inputs = process.argv.slice(2).map(file => JSON.parse(fs.readFileSync(file, 'utf8')));
  process.stdout.write(report(...inputs));
}
