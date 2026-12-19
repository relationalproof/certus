const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {bundles, scenarios, plan} = require('./app.cjs');

test('local production bundles have pinned versions and fit the worker source limit', () => {
  const pins = require('./package.json').dependencies;
  for (const file of Object.values(bundles).flat()) {
    const name = file.split('/')[0];
    assert.match(pins[name], /^\d+\.\d+\.\d+$/);
    assert.equal(require('./node_modules/' + name + '/package.json').version, pins[name]);
    assert.ok(fs.statSync(path.join(__dirname, 'node_modules', file)).size <= 256 * 1024);
  }
});

test('all frameworks use identical inputs and expected observations', () => {
  assert.deepEqual(scenarios, ['render', 'event', 'list', 'hydration']);
  for (const scenario of scenarios) {
    const {html, steps} = plan('preact', scenario);
    for (const framework of ['vue', 'react']) {
      const other = plan(framework, scenario);
      assert.equal(other.html, html);
      assert.deepEqual(other.steps.slice(1), steps.slice(1));
    }
    assert.equal(html.includes('Count 0'), scenario === 'hydration');
    assert.equal(steps.filter(s => s.expected).length, {render:1,event:2,list:3,hydration:2}[scenario]);
  }
});

test('scoring rejects missing checks, lost identity and late exceptions', () => {
  const {score} = require('./run.cjs');
  const expected = {initial: {sameA: true}, updated: {sameButton: true}};
  assert.ok(score(expected, {observations: expected}));
  assert.ok(!score(expected, {observations: {initial: expected.initial}}));
  assert.ok(!score(expected, {observations: {...expected, updated: {sameButton:false}}}));
  assert.ok(!score(expected, {observations: expected, failed_at: 'updated', error: 'error'}));
});
