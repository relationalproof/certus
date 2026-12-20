const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {run} = require('./batch-cache.cjs');
const {base, widths, modes} = require('./local-cache.cjs');

const counts = [96, 384, 1536], rounds = 3;
const rotate = (items, n) => items.slice(n).concat(items.slice(0, n));

function* schedule(smoke = false) {
  const sizes = smoke ? [8, 32] : counts;
  for (let round = 0; round < (smoke ? 1 : rounds); round++) {
    for (const count of rotate(sizes, round)) {
      const index = sizes.indexOf(count);
      const order = (index + round) % 2 ? [...widths].reverse() : widths;
      for (const width of smoke ? [2] : order) {
        const controls = width === 32 ? [...modes].reverse() : modes;
        for (const mode of rotate(controls, (round + index) % modes.length)) {
          yield {round, count, width, mode, kind: 'sustained'};
        }
      }
    }
  }
}

// Count completions in a common wall-clock window, without pausing dispatch.
function warm(t, skip = counts[0]) {
  if (t.count <= skip) return null;
  let offset = 0, lastFirst = 0;
  for (const jobs of t.laneJobs) {
    lastFirst = Math.max(lastFirst, t.finished[offset]);
    offset += jobs;
  }
  const ends = [...t.finished].sort((a, b) => a - b);
  const start = Math.max(ends[skip - 1], lastFirst);
  const end = ends[t.count - t.width - 1];
  assert.ok(end > start, 'no interval after worker warm-up and before drain');
  const count = ends.filter(ns => ns > start && ns <= end).length;
  return {start, end, count, elapsed: end - start};
}

function collect(name, repeats, order, extra = []) {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const data = base(input, smoke ? 1 : repeats, ['cache-throughput.cjs', ...extra]);
  data.counts = smoke ? [8, 32] : counts;
  const folder = path.resolve(__dirname, '../../.work');
  fs.mkdirSync(folder, {recursive: true});
  const file = path.join(folder, name + (smoke ? '-smoke' : '') + '.json');
  const items = [...order(smoke)];
  if (process.argv.includes('--resume')) {
    const {trials, utc, ...saved} = JSON.parse(fs.readFileSync(file));
    const {trials: empty, utc: now, ...current} = data;
    assert.deepEqual(saved, current);
    for (const [i, t] of trials.entries()) {
      for (const [k, v] of Object.entries(items[i])) assert.equal(t[k], v);
    }
    Object.assign(data, {trials, utc});
  }
  for (const {round, count, width, mode, kind} of items.slice(data.trials.length)) {
    const utc = new Date().toISOString();
    const t = run(input, mode, width, kind, count);
    const window = kind === 'sustained' ? warm(t, data.counts[0]) : null;
    data.trials.push({round, utc, ...t});
    fs.writeFileSync(file + '.tmp', JSON.stringify(data) + '\n');
    fs.renameSync(file + '.tmp', file);
    const rate = s => (s.count * 1e9 / s.elapsed).toFixed(2);
    console.log(round, count, width, mode, kind === 'memory' ? 'memory' : rate(t), window ? rate(window) : '-');
  }
}

module.exports = {counts, rounds, schedule, warm, collect};
if (require.main === module) collect('cache-throughput', rounds, schedule);
