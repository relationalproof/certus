// Change only the DOM bootstrap. Count requests separately from timing.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {metadata, pythonClient} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {tickets} = require('./concurrency.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {slot} = require('./pool.cjs');
const {trial, schedule, rounds, targetNs, minimum} = require('./pool-profile.cjs');
const root = path.resolve(__dirname, '../..');
const current = path.join(root, 'js/dom.js');

async function trace(input, dom) {
  let counts;
  const lane = slot('pool', 0, result => { counts = result; },
    () => pythonClient('bridge_worker.py', [dom, '--trace']));
  try {
    assert.equal(await lane.run(input), null);
    assert.ok(counts.application && counts.checks && counts.isolation);
    return counts;
  } finally {
    await lane.close();
  }
}

function order(round) {
  return schedule(round).map(({width, mode}) => ({width, version: mode === 'control' ? 'before' : 'after'}));
}

async function main() {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const dom = {before: path.resolve(process.argv[2]), after: current};
  const data = metadata(smoke ? 1 : rounds, ['pool_worker.py', 'pool.cjs', 'pool-profile.cjs',
    'bridge.cjs', 'bridge_worker.py', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  data.before = createHash('sha256').update(fs.readFileSync(dom.before)).digest('hex');
  assert.notEqual(data.before, data.runtime['js/dom.js']);
  Object.assign(data, {tickets, fixture: digest(input), targetNs: smoke ? 1 : targetNs,
    minimum: smoke ? 8 : minimum, counts: {}});
  for (const [version, file] of Object.entries(dom)) {
    const counts = await trace(input, file);
    assert.deepEqual(await trace(input, file), counts);
    console.log(version, counts);
    data.counts[version] = counts;
  }
  for (let round = 0; round < data.rounds; round++) {
    for (const {width, version} of order(round)) {
      if (smoke && width !== 4) continue;
      const run = await trial(input, {mode: 'control', width}, data.targetNs, data.minimum,
        () => pythonClient('bridge_worker.py', [dom[version]]));
      const jobs = run.samples.flatMap(s => s.durations).length;
      console.log(round, width, version, jobs, (jobs * 1e9 / run.elapsed).toFixed(2), 'jobs/s');
      data.trials.push({round, width, version, ...run});
      save(data, 'bridge', smoke);
    }
  }
}

module.exports = {current, trace, order};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
