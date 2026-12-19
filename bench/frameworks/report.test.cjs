const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const {stats, report, validate} = require('./report.cjs');
const {sizes, iterations} = require('./perf.cjs');
const data = require('./perf.json');
const replay = require('./replay.json');

test('median and nearest-rank p95 preserve samples', () => {
  const input = [7, 9, 1, 2];
  assert.deepEqual(stats(input), [4.5, 9]);
  assert.deepEqual(input, [7, 9, 1, 2]);
  assert.deepEqual(stats(Array.from({length: 21}, (_, i) => i + 1)), [11, 20]);
  assert.throws(() => stats([]));
});

test('raw samples regenerate every timing and failure count in the published report', () => {
  assert.equal(data.rounds, 21);
  assert.equal(data.warmups, 1);
  assert.equal(data.iterations, iterations);
  assert.deepEqual(data.sizes, sizes);
  assert.deepEqual(data.bundles, replay.bundles);
  assert.deepEqual(data.versions, replay.versions);
  for (const [key, hash] of Object.entries(replay.runtime)) {
    if (key !== 'bench/frameworks/run.py') assert.equal(data.runtime[key], hash, key);
  }
  for (const row of data.trials) {
    if (row.engine === 'chromium') assert.equal(row.version, replay.chromium);
    assert.equal(row.mounted.processes, row.engine === 'chromium' ? 6 : 3);
  }
  assert.equal(report(data), fs.readFileSync(path.join(__dirname, 'results.md'), 'utf8'));
});

test('reject missing trials, missing operations, mislabeled failures and invalid timings', () => {
  for (const mutate of [
    d => d.trials.pop(),
    d => d.trials.reverse(),
    d => d.trials[0].ns.clicks.pop(),
    d => { d.trials[0].ns.start = 0; },
    d => { d.trials[0].ready.pssKiB = -1; },
    d => d.trials[0].lists.pop(),
    d => { d.trials[0].lists.at(-1).ns.mount = 1; },
    d => { d.trials[0].lists.at(-1).error = 'timeout'; },
  ]) {
    const copy = structuredClone(data);
    mutate(copy);
    assert.throws(() => validate(copy));
  }
});

test('the replay keeps the same workload and completes every list size', () => {
  const after = require('./perf-replay.json');
  for (const key of ['rounds', 'warmups', 'iterations', 'sizes', 'bundles', 'versions',
                     'playwright', 'node', 'python', 'cpu', 'affinity']) {
    assert.deepEqual(after[key], data[key], key);
  }
  for (const [file, digest] of Object.entries(data.runtime)) {
    if (file.startsWith('bench/') || file === 'transport/session.py') {
      assert.equal(after.runtime[file], digest, file);
    }
  }
  for (const trial of after.trials) {
    if (trial.engine === 'chromium') assert.equal(trial.version, replay.chromium);
    assert.equal(trial.lists.length, sizes.length);
    for (const list of trial.lists) assert.equal(list.blocked, undefined);
  }
  assert.equal(report(after, true), fs.readFileSync(path.join(__dirname, 'results-replay.md'), 'utf8'));
});
