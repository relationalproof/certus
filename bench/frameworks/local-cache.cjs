const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {capacity, jobs, files, run} = require('./batch-cache.cjs');
const {widths, rounds, schedule: ipcSchedule} = require('./ipc.cjs');

const modes = ['source', 'memfd', 'local'];
const localCapacity = 1024 * 1024;
const binaries = [...files, 'js/batch_fd.h'];
const drivers = ['local-cache.cjs', 'ipc.cjs', 'batch-cache.cjs', 'batch_cache.py', 'cache_worker.py',
  'batch.cjs', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs'];

function* schedule(smoke = false) {
  // Keep the previous six balanced orders, replacing pipe with local.
  for (const t of ipcSchedule(smoke)) {
    if (t.kind === 'profile') continue;
    const count = smoke && t.kind === 'timed' ? 2 * t.width : t.count;
    yield {...t, count, mode: t.mode === 'cached' ? 'local' : t.mode};
  }
}

function base(input, repeats, extra = []) {
  const data = metadata(repeats, [...drivers, ...extra]);
  delete data.iterations;
  delete data.sizes;
  Object.assign(data, {warmups: 0, tickets, fixture: digest(input), capacity, localCapacity});
  for (const file of binaries) {
    data.runtime[file] = createHash('sha256').update(fs.readFileSync(path.join(__dirname, '../..', file))).digest('hex');
  }
  return data;
}

function main() {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const data = base(input, smoke ? 1 : rounds);
  data.jobs = smoke ? 8 : jobs;
  for (const {round, kind, width, mode, count} of schedule(smoke)) {
    const t = run(input, mode, width, kind, count);
    data.trials.push({round, ...t});
    console.log(round, kind, width, mode, kind === 'timed' ? (count * 1e9 / t.elapsed).toFixed(2) : 'ok');
    save(data, 'local-cache', smoke);
  }
}

module.exports = {base, widths, modes, binaries, drivers, localCapacity, rounds, schedule};
if (require.main === module) main();
