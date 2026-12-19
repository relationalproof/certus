const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {report, validate} = require('./execution-report.cjs');
const data = require('./execution.json');
const kernels = require('./pure.json');
const rotations = require('./rotation.json');

test('all 588 scheduled trials reproduce the execution tables', () => {
  assert.equal(data.trials.length, 378);
  assert.equal(kernels.trials.length, 126);
  assert.equal(rotations.trials.length, 84);
  const last = require('./cache-scale.json');
  for (const file of ['js/dom.js', 'bench/frameworks/list.cjs', 'bazel-bin/parse/certus_html']) {
    assert.equal(data.runtime[file], last.runtime[file]);
  }
  assert.deepEqual(data.bundles, last.bundles);
  assert.equal(report(data, kernels, rotations),
    fs.readFileSync(path.join(__dirname, 'execution-results.md'), 'utf8'));
});

test('reject missing controls, mismatched engines, impossible intervals and wrong request counts', () => {
  assert.throws(() => validate({...data, trials: data.trials.slice(1)}, kernels, rotations));
  const mixed = structuredClone(kernels);
  mixed.runtime['bazel-bin/js/certus_profile'] = 'other';
  assert.throws(() => validate(data, mixed, rotations));
  const invalid = structuredClone(data);
  const s = invalid.trials.find(t => t.mode === 'profile').samples.insert;
  const wall = s.bridge.wall;
  s.bridge.wall = s.service - 1;
  assert.throws(() => validate(invalid, kernels, rotations));
  s.bridge.wall = wall;
  s.bridge.calls++;
  assert.throws(() => validate(invalid, kernels, rotations));
  const wrong = structuredClone(rotations);
  wrong.trials[0].sample.writes = 2;
  assert.throws(() => validate(data, kernels, wrong));
  const missing = structuredClone(kernels);
  delete missing.trials[0].ns.match;
  assert.throws(() => validate(data, missing, rotations));
});
