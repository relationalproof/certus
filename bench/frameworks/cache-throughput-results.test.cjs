const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {validate, report} = require('./cache-throughput-report.cjs');
const data = require('./cache-throughput.json');

test('the measured batches reproduce the full and warm throughput tables', () => {
  const text = fs.readFileSync(__dirname + '/cache-throughput-results.md', 'utf8');
  assert.equal(report(data), text);
});

test('reject missing work, stale metadata and invalid cache or timeline samples', () => {
  for (const change of [
    d => d.trials.pop(),
    d => d.counts[1]++,
    d => d.trials[3].round++,
    d => d.trials[1].utc = 'invalid',
    d => d.trials[0].laneJobs.pop(),
    d => d.runtime['bench/frameworks/cache-throughput.cjs'] = 'invalid',
    (d, t) => t.finished.pop(),
    (d, t) => t.finished[0] = t.elapsed + 1,
    (d, t) => t.finished[0] = 0,
    (d, t) => t.lanes[0].hits++,
    (d, t) => t.lanes[0].fallbacks++,
    (d, t) => t.lanes[0].sealedBytes--,
  ]) {
    const copy = structuredClone(data);
    change(copy, copy.trials.find(t => t.mode === 'local' && t.count === 1536));
    assert.throws(() => validate(copy), assert.AssertionError);
  }
});

test('the SVG uses all three rounds and the pooled rate for each worker count', () => {
  const {chart} = require('./cache-throughput-chart.cjs');
  const svg = chart(data);
  assert.equal(svg, fs.readFileSync(__dirname + '/cache-throughput.svg', 'utf8'));
  assert.equal(svg.match(/<polyline /g).length, 8);
  assert.doesNotMatch(svg, /NaN|undefined|Infinity/);
});
