// Keep the 32-worker follow-up separate from the rotating short trials.
const os = require('node:os');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {modes, trial} = require('./pool.cjs');

const width = 32;
const targetNs = 30e9;
const minimum = 320;

async function main() {
  const input = plan(tickets);
  const data = metadata(1, ['pool_worker.py', 'pool.cjs', 'long-run.cjs',
    'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  Object.assign(data, {tickets, fixture: digest(input), cpus: os.availableParallelism(), targetNs, minimum});
  for (const mode of modes) {
    const load = os.loadavg()[0];
    const result = await trial(input, {mode, width}, targetNs, minimum);
    data.trials.push({width, mode, load, ...result});
    console.log(mode, result.samples.flatMap(s => s.durations).length, 'jobs',
      result.samples.flatMap(s => s.failures).length, 'failed');
    save(data, 'long-run', false);
  }
}

module.exports = {width, targetNs, minimum};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
