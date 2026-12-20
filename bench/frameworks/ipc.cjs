const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {capacity, jobs, files, run} = require('./batch-cache.cjs');

const widths = [16, 32], modes = ['source', 'cached', 'memfd'];
const binaries = [...files, 'bazel-bin/js/certus_batch_trace', 'js/batch_fd.h'];
const drivers = ['ipc.cjs', 'ipc_probe.py', 'batch-cache.cjs', 'batch_cache.py', 'batch.cjs',
  'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs'];
const rounds = 6;

function* schedule(smoke = false) {
  const lanes = smoke ? [4] : widths;
  for (const kind of ['timed', 'profile', 'memory']) {
    const variants = kind === 'profile' ? modes.slice(1) : modes;
    const repeats = smoke || kind === 'memory' ? 1 : kind === 'profile' ? 2 : rounds;
    for (let round = 0; round < repeats; round++) {
      const offset = Math.floor(round / 2);
      const order = variants.slice(offset).concat(variants.slice(0, offset));
      if (round % 2) order.reverse();
      for (const width of round % 2 ? [...lanes].reverse() : lanes) {
        for (const mode of order) {
          yield {round, kind, width, mode, count: kind === 'memory' || smoke ? width : jobs};
        }
      }
    }
  }
}

function main() {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : rounds, [...drivers, 'cache_worker.py']);
  delete data.iterations;
  delete data.sizes;
  Object.assign(data, {warmups: 0, tickets, fixture: digest(input), capacity, jobs: smoke ? 4 : jobs});
  for (const file of binaries) {
    data.runtime[file] = createHash('sha256').update(fs.readFileSync(path.join(__dirname, '../..', file))).digest('hex');
  }
  for (const {round, kind, width, mode, count} of schedule(smoke)) {
    const t = run(input, mode, width, kind, count);
    data.trials.push({round, ...t});
    console.log(round, kind, width, mode, kind === 'timed' ? (count * 1e9 / t.elapsed).toFixed(2) : 'ok');
    save(data, 'ipc', smoke);
  }
}

module.exports = {widths, modes, binaries, drivers, rounds, schedule};
if (require.main === module) main();
