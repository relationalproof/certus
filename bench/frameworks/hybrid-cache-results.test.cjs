const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {validate, report} = require('./hybrid-cache-report.cjs');
const data = require('./hybrid-cache.json');

test('the four-mode measurements reproduce the published hybrid tables', () => {
  assert.equal(report(data), fs.readFileSync(__dirname + '/hybrid-cache-results.md', 'utf8'));
});

test('reject miscounted requests, partial batches and inconsistent descriptor storage', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.trials[0].mode = 'hybrid',
    d => d.trials[0].finished.pop(),
    d => d.runtime['bench/frameworks/hybrid-cache.cjs'] = 'bad',
    (d, t) => t.lanes.pop(),
    (d, t) => t.cache.hits++,
    (d, t) => t.cache.fallbacks++,
    (d, t) => t.cache.misses++,
    (d, t) => t.cache.sealedBytes += t.cache.pageSize,
    (d, t) => t.lanes[0].hits--,
    (d, t) => t.lanes[0].evictions++,
    (d, t) => t.lanes[0].misses++,
    (d, t, m) => m.descriptors--,
    (d, t, m) => m.objectSizes.pop(),
    (d, t, m) => m.objectSizes[0]++,
  ]) {
    const copy = structuredClone(data);
    change(copy, copy.trials.find(t => t.mode === 'hybrid' && t.count === 1536),
      copy.trials.find(t => t.mode === 'hybrid' && t.kind === 'memory'));
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});

test('the published throughput chart covers both worker counts and every cache mode', () => {
  const {chart} = require('./hybrid-cache-chart.cjs');
  const svg = chart(data);
  assert.equal(svg, fs.readFileSync(__dirname + '/hybrid-cache.svg', 'utf8'));
  assert.equal(svg.match(/width="30"/g).length, 24);
  assert.doesNotMatch(svg, /NaN|undefined|Infinity/);
});
