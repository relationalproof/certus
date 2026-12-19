const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {report, validate} = require('./scale-report.cjs');
const arena = require('../append-results.json');
const data = require('./scale.json');
const calls = require('./scale-calls.json');

test('the two arena binaries and all independent list trials reproduce the tables', () => {
  assert.equal(data.rounds, 21);
  assert.equal(arena.rounds, 21);
  assert.equal(data.warmups, 1);
  assert.equal(arena.warmups, 1);
  assert.equal(data.trials.length, 945);
  const previous = require('./perf-replay.json');
  assert.deepEqual(data.versions, previous.versions);
  assert.deepEqual(data.bundles, previous.bundles);
  for (const key of ['js/dom.js', 'transport/javascript.py', 'transport/session.py',
                     'bazel-bin/js/certus_js', 'bench/frameworks/list.cjs']) {
    assert.equal(data.runtime[key], previous.runtime[key]);
  }
  for (const t of data.trials) {
    if (t.engine === 'chromium') assert.equal(t.version, '145.0.7632.6');
    else {
      const trace = calls.find(c => c.framework === t.framework && c.size === t.size);
      assert.equal(t.blocked, trace.blocked ? 'mount' : undefined);
    }
  }
  assert.equal(report(arena, data, calls), fs.readFileSync(path.join(__dirname, 'scale-results.md'), 'utf8'));
});

test('reject fabricated timings, missing sizes, and unrelated baseline binaries', () => {
  const invalid = structuredClone(data);
  invalid.trials.find(t => t.blocked).ns.mount = 1;
  assert.throws(() => validate(arena, invalid, calls));
  assert.throws(() => validate(arena, {...data, trials: data.trials.slice(1)}, calls));
  assert.throws(() => validate(arena, {...data, before: 'other'}, calls));
  assert.throws(() => validate(arena, data, calls.slice(1)));
});
