// Alternate an uninstrumented control with the same closed-loop inbox under probes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {createHash} = require('node:crypto');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {slot, all, sustain} = require('./pool.cjs');

const widths = [4, 16, 32];
const rounds = 4, targetNs = 5e9, minimum = 96;
const files = ['bazel-bin/js/certus_profile', 'js/worker.c', 'js/profile.h'];

function schedule(round) {
  const items = [];
  for (let i = 0; i < widths.length; i++) {
    const index = (round + i) % widths.length;
    const pair = (round + index) % 2 ? ['profile', 'control'] : ['control', 'profile'];
    for (const mode of pair) items.push({width: widths[index], mode});
  }
  return items;
}

function scheduler() {
  const [cpu, wait] = fs.readFileSync('/proc/thread-self/schedstat', 'utf8').trim().split(/\s+/);
  return [BigInt(cpu), BigInt(wait)];
}

async function trial(input, {width, mode}, duration, count, startClient) {
  assert.ok(['profile', 'control'].includes(mode));
  const profiles = Array.from({length: width}, () => []);
  const lanes = profiles.map((rows, i) => slot('pool', i,
    mode === 'profile' ? row => rows.push(row) : undefined, startClient));
  try {
    await all(lanes.map(async lane => assert.equal(await lane.run(input), null, 'warm-up failed')));
    for (const rows of profiles) rows.length = 0;
    const load = os.loadavg()[0];
    const before = scheduler();
    const {elapsed, samples} = await sustain(lanes, input, duration, count);
    const [cpu, wait] = scheduler().map((n, i) => Number(n - before[i]));
    for (const [i, sample] of samples.entries()) {
      assert.deepEqual(sample.failures, [], 'failed job invalidates the comparison');
      if (mode === 'profile') {
        assert.equal(profiles[i].length, sample.durations.length);
        sample.profiles = profiles[i];
      }
    }
    return {elapsed, load, driver: {cpu, wait}, samples};
  } finally {
    await all(lanes.map(lane => lane.close()));
  }
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : rounds, ['pool.cjs', 'pool_worker.py', 'pool_profile.py',
    'pool-profile.cjs', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  for (const file of files) {
    const bytes = fs.readFileSync(path.resolve(__dirname, '../..', file));
    data.runtime[file] = createHash('sha256').update(bytes).digest('hex');
  }
  Object.assign(data, {tickets, fixture: digest(input), cpus: os.availableParallelism(),
    targetNs: smoke ? 1 : targetNs, minimum: smoke ? 8 : minimum});
  for (let round = 0; round < data.rounds; round++) {
    for (const item of schedule(round)) {
      if (smoke && item.width !== 4) continue;
      const run = await trial(input, item, data.targetNs, data.minimum);
      const jobs = run.samples.flatMap(s => s.durations).length;
      console.log(round, item.width, item.mode, jobs, 'jobs', (jobs * 1e9 / run.elapsed).toFixed(2), 'jobs/s');
      data.trials.push({round, ...item, ...run});
      save(data, 'pool-profile', smoke);
    }
  }
}

module.exports = {schedule, trial, widths, rounds, targetNs, minimum, files};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
