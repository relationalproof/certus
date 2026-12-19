const os = require('node:os');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {widths, tickets} = require('./concurrency.cjs');
const {modes, slot, trial, checkpoint, all} = require('./pool.cjs');

const targetNs = 5e9;
const minimum = 48;
const checkpoints = [1, 10, 25, 50];

function schedule(round) {
  const rows = [];
  for (let i = 0; i < widths.length; i++) {
    const index = (i + 2 * round) % widths.length;
    for (let j = 0; j < modes.length; j++) {
      rows.push({width: widths[index], mode: modes[(j + index + round) % modes.length]});
    }
  }
  return rows;
}

// Separate from throughput runs. Every point samples four occupied workers
// after the final check, at the same job number on each lane.
async function growth(input, mode, points) {
  const lanes = Array.from({length: 4}, (_, i) => slot(mode, i));
  const samples = [];
  try {
    let done = 0;
    for (const count of points) {
      await all(lanes.map(async lane => {
        for (let i = done + 1; i < count; i++) {
          const failure = await lane.run(input);
          if (failure) throw Error('memory run failed ' + JSON.stringify(failure));
        }
      }));
      samples.push({count, pssKiB: await checkpoint(lanes, input)});
      done = count;
    }
  } finally {
    await all(lanes.map(lane => lane.close()));
  }
  return {mode, samples};
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : 3, ['pool_worker.py', 'pool.cjs', 'sustained.cjs',
    'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  Object.assign(data, {tickets, fixture: digest(input), cpus: os.availableParallelism(),
    targetNs: smoke ? 1 : targetNs, minimum: smoke ? 4 : minimum, growth: []});
  for (let round = 0; round < data.rounds; round++) {
    for (const item of schedule(round)) {
      if (smoke && item.width > 4) continue;
      const load = os.loadavg()[0];
      const result = await trial(input, item, data.targetNs, data.minimum);
      const attempts = result.samples.flatMap(t => t.durations).length;
      const failed = result.samples.flatMap(t => t.failures).length;
      console.log(round, item.width, item.mode, attempts, 'jobs', failed, 'failed');
      data.trials.push({round, ...item, load, ...result});
      save(data, 'sustained', smoke);
    }
  }
  for (const mode of modes) {
    data.growth.push(await growth(input, mode, smoke ? [1, 2] : checkpoints));
    console.log('Memory', mode);
  }
  save(data, 'sustained', smoke);
}

module.exports = {schedule, growth, targetNs, minimum, checkpoints};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
