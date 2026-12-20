const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {batch, verify} = require('./batch.cjs');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');

const widths = [1, 4, 16, 32], modes = ['source', 'cached'];
const rounds = 4, jobs = 96, capacity = 12 * 1024 * 1024;
const files = ['bazel-bin/js/certus_batch', 'js/batch.h', 'js/worker.c',
  'transport/batch.py', 'transport/batch_worker.py', 'transport/bytecode.py'];
function schedule(round) {
  return widths.flatMap((_, i) => {
    const width = widths[(round + i) % widths.length];
    return (round % 2 ? [...modes].reverse() : modes).map(mode => ({mode, width}));
  });
}

function run(input, mode, width, kind, count) {
  const load = os.loadavg()[0];
  const raw = execFileSync('python3', [path.join(__dirname, 'batch_cache.py'), mode, kind, String(count), String(width)],
    {input: batch(input, 1), maxBuffer: 64 * 1024 * 1024, timeout: 300000, encoding: 'utf8'});
  const end = raw.trimEnd().lastIndexOf('\n');
  verify(input, count, raw.slice(0, end));
  const row = JSON.parse(raw.slice(end + 1));
  if (mode === 'local' || mode === 'hybrid') {
    assert.equal(row.lanes.length, width);
    for (const [i, c] of row.lanes.entries()) {
      assert.deepEqual([c.misses, c.hits, c.waits, c.fallbacks, c.failures, c.evictions],
        [4, 4 * ((row.laneJobs?.[i] ?? 1) - 1), 0, 0, 0, 0]);
    }
  }
  if (mode !== 'source' && mode !== 'local') {
    assert.equal(row.cache.fallbacks, 0);
    assert.equal(row.cache.failures, 0);
    assert.equal(row.cache.evictions, 0);
    assert.equal(row.cache.misses, 4);
    assert.equal(row.cache.hits + row.cache.waits, 4 * ((mode === 'hybrid' ? width : count) - 1));
  }
  return {mode, width, kind, count, load, ...row};
}

function main() {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : rounds, ['batch-cache.cjs', 'batch_cache.py', 'cache_worker.py', 'batch.cjs',
    'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.iterations;
  delete data.sizes;
  Object.assign(data, {warmups: 0, tickets, fixture: digest(input), capacity, jobs: smoke ? 4 : jobs});
  for (const file of files) {
    data.runtime[file] = createHash('sha256').update(fs.readFileSync(path.join(__dirname, '../..', file))).digest('hex');
  }
  function collect(round, kind, item) {
    if (smoke && item.width !== 4) return;
    const row = run(input, item.mode, item.width, kind, kind === 'timed' ? data.jobs : item.width);
    console.log(round, kind, item.width, item.mode, row.elapsed ? (data.jobs * 1e9 / row.elapsed).toFixed(2) : row.pssKiB);
    data.trials.push({round, ...row});
    save(data, 'batch-cache', smoke);
  }
  for (let r = 0; r < data.rounds; r++) for (const item of schedule(r)) collect(r, 'timed', item);
  for (const item of schedule(0)) collect(0, 'memory', item);
}

module.exports = {widths, modes, rounds, jobs, capacity, files, schedule, run};
if (require.main === module) main();
