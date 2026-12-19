const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const pinned = require('./cache-cpu.json');
const {report, validate, validateCpu} = require('./cache-report.cjs');
const cache = require('./cache.json');
const data = require('./cache-scale.json');

test('the cache comparison preserves the native host, worker and production workloads', () => {
  const last = require('./reorder-scale.json');
  assert.equal(data.before, last.runtime['js/dom.js']);
  for (const key of ['versions', 'bundles', 'playwright', 'node', 'python']) {
    assert.deepEqual(data[key], last[key]);
  }
  for (const [file, digest] of Object.entries(last.runtime)) {
    if (!['js/dom.js', 'bench/frameworks/scale.cjs', 'bench/frameworks/worker.py'].includes(file)) {
      assert.equal(data.runtime[file], digest);
    }
  }
  assert.equal(data.trials.length, 945);
  for (const t of data.trials) {
    if (t.engine === 'chromium') assert.equal(t.version, '145.0.7632.6');
  }
  assert.equal(pinned.trials.length, 126);
  assert.equal(report(cache, data, pinned), fs.readFileSync(path.join(__dirname, 'cache-results.md'), 'utf8'));
});

test('reject changed baselines, incomplete rounds, bad controls and mismatched pairs', () => {
  assert.throws(() => validate(cache, {...data, before: 'different'}));
  assert.throws(() => validate(cache, {...data, trials: data.trials.slice(1)}));
  assert.throws(() => validate({...cache, rounds: 1}, data));
  for (const patch of [{maps: -1}, {chunks: 0}, {before: 1.5}]) {
    const invalid = structuredClone(cache);
    Object.assign(invalid.cases[0].samples_ns[0], patch);
    assert.throws(() => validate(invalid, data));
  }
  const invalid = structuredClone(cache);
  const samples = invalid.cases.at(-1).samples_ns;
  [samples[0], samples[1]] = [samples[1], samples[0]];
  assert.throws(() => validate(invalid, data));
  samples.shift();
  assert.throws(() => validate(invalid, data));
});

test('the pinned follow-up requires the same engine, one CPU and complete worker measurements', () => {
  assert.throws(() => validateCpu(data, {...pinned, affinity: '0-31'}));
  const invalid = structuredClone(pinned);
  invalid.runtime['bazel-bin/js/certus_js'] = 'other';
  assert.throws(() => validateCpu(data, invalid));
  const missing = structuredClone(pinned);
  delete missing.trials[0].cpu.insert;
  assert.throws(() => validateCpu(data, missing));
});
