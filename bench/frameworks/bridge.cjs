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

async function traceJob(input, dom) {
  let job;
  const lane = slot('pool', 0, result => { job = result; },
    () => pythonClient('bridge_worker.py', [dom, '--trace']));
  try {
    assert.equal(await lane.run(input), null);
    const {counts} = job;
    assert.ok(counts.application && counts.checks && counts.isolation);
    return job;
  } finally {
    await lane.close();
  }
}

async function trace(input, dom) {
  return (await traceJob(input, dom)).counts;
}

// Normalize only the framing of sibling edits. Keep every other operation,
// argument, transaction boundary, epoch, and write count intact.
function expand(turns) {
  return turns.map(({requests, ...state}) => ({...state, requests: requests.flatMap(request => {
    const [op, parent, ...args] = request;
    if (op !== 'append-many' && op !== 'edit-many') return [request];
    const n = op === 'edit-many' ? args.shift() : 0;
    assert.ok(Number.isInteger(n) && n >= (op === 'edit-many' ? 1 : 0) && n <= args.length);
    assert.ok(args.length >= 1 && args.length <= 32);
    for (const id of [parent, ...args]) assert.ok(Number.isInteger(id) && id > 0 && id <= 1048576);
    return args.map((id, i) => [i < n ? 'remove' : 'append', parent, id]);
  })}));
}

function order(round) {
  return schedule(round).map(({width, mode}) => ({width, version: mode === 'control' ? 'before' : 'after'}));
}

const repeatRounds = 8;
function repeatOrder(round) {
  return order(round).filter(item => item.width === 16);
}

async function main() {
  const smoke = process.argv.includes('--smoke');
  const repeat = process.argv.includes('--repeat-16');
  const edits = repeat || process.argv.includes('--edits');
  const runOrder = repeat ? repeatOrder : order;
  const name = repeat ? 'edits-repeat' : edits ? 'edits' : 'bridge';
  const input = plan(tickets);
  const dom = {before: path.resolve(process.argv[2]), after: current};
  const data = metadata(smoke ? 1 : repeat ? repeatRounds : rounds, ['pool_worker.py', 'pool.cjs', 'pool-profile.cjs',
    'bridge.cjs', 'bridge_worker.py', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  data.before = createHash('sha256').update(fs.readFileSync(dom.before)).digest('hex');
  assert.notEqual(data.before, data.runtime['js/dom.js']);
  Object.assign(data, {tickets, fixture: digest(input), targetNs: smoke ? 1 : targetNs,
    minimum: smoke ? 8 : minimum, counts: {}});
  if (edits) data.turns = {};
  for (const [version, file] of Object.entries(dom)) {
    const {counts, turns} = await traceJob(input, file);
    assert.deepEqual(await traceJob(input, file), {counts, turns});
    if (edits) data.turns[version] = turns;
    console.log(version, counts);
    data.counts[version] = counts;
  }
  if (edits) assert.deepEqual(expand(data.turns.before), expand(data.turns.after));
  for (let round = 0; round < data.rounds; round++) {
    for (const {width, version} of runOrder(round)) {
      if (smoke && !repeat && width !== 4) continue;
      const run = await trial(input, {mode: 'control', width}, data.targetNs, data.minimum,
        () => pythonClient('bridge_worker.py', [dom[version]]));
      const jobs = run.samples.flatMap(s => s.durations).length;
      console.log(round, width, version, jobs, (jobs * 1e9 / run.elapsed).toFixed(2), 'jobs/s');
      data.trials.push({round, width, version, ...run});
      save(data, name, smoke);
    }
  }
}

module.exports = {current, trace, traceJob, expand, order, repeatRounds, repeatOrder};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
