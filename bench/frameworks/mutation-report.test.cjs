const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {test} = require('node:test');
const {report, validate} = require('./mutation-report.cjs');
const previous = require('./scale.json');
const data = require('./scale-replay.json');
const calls = require('./scale-replay-calls.json');

test('the replay preserves the list workload and completes every scheduled size', () => {
  for (const key of ['versions', 'bundles', 'playwright', 'node', 'python', 'sizes', 'rounds']) {
    assert.deepEqual(data[key], previous[key]);
  }
  for (const key of ['bazel-bin/js/certus_js', 'transport/session.py',
      ...['app.cjs', 'run.cjs', 'list.cjs', 'perf.cjs', 'worker.py', 'package-lock.json']
        .map(file => 'bench/frameworks/' + file)]) {
    assert.equal(data.runtime[key], previous.runtime[key]);
  }
  assert.equal(data.trials.length, 630);
  for (const t of data.trials) {
    if (t.engine === 'chromium') assert.equal(t.version, '145.0.7632.6');
  }
  const completed = sample => sample.trials.filter(t => t.engine === 'after' && !t.blocked).length;
  assert.equal(completed(previous), 105);
  assert.equal(completed(data), 315);
  assert.equal(report(data, calls), fs.readFileSync(path.join(__dirname, 'mutation-results.md'), 'utf8'));
});

test('the report rejects missing or blocked trials, invalid timings and inconsistent counts', () => {
  const replaceFirst = patch => ({...data, trials: [{...data.trials[0], ...patch}, ...data.trials.slice(1)]});
  assert.throws(() => validate({...data, trials: data.trials.slice(1)}, calls));
  assert.throws(() => validate(replaceFirst({blocked: 'remove'}), calls));
  assert.throws(() => validate(replaceFirst({ns: {...data.trials[0].ns, remove: 0}}), calls));
  assert.throws(() => validate(data, calls.slice(1)));
  for (const patch of [{attempts: 0}, {attempts: 129, calls: {build: 129}}, {blocked: true}]) {
    assert.throws(() => validate(data, [{...calls[0], ...patch}, ...calls.slice(1)]));
  }
});
