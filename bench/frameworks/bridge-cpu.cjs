const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {metadata, pythonClient} = require('./perf.cjs');
const {slot, all} = require('./pool.cjs');
const {save} = require('./execution.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {current} = require('./bridge.cjs');

const rounds = 40;
async function pairs(input, before, count, worker = 'bridge_cpu.py') {
  const trials = [], lanes = {}, sample = {};
  for (const [version, file] of Object.entries({before, after: current})) {
    lanes[version] = slot('pool', 0, row => { sample[version] = row; },
      () => pythonClient(worker, [file]));
  }
  try {
    for (let i = 0; i <= count; i++) {
      const order = i % 2 ? ['before', 'after'] : ['after', 'before'];
      const row = {first: order[0]};
      for (const version of order) {
        sample[version] = undefined;
        assert.equal(await lanes[version].run(input), null);
        const {adapter, children} = sample[version];
        assert.ok(adapter > 0 && children > 0);
        row[version] = sample[version];
      }
      if (i) trials.push(row);
    }
    return trials;
  } finally {
    await all(Object.values(lanes).map(lane => lane.close()));
  }
}

async function main() {
  const input = plan(tickets);
  const before = path.resolve(process.argv[2]);
  const data = metadata(rounds, ['bridge_cpu.py', 'bridge-cpu.cjs', 'bridge.cjs', 'pool.cjs',
    'pool_worker.py', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  assert.match(data.affinity, /^\d+$/, 'pin to a single logical CPU');
  delete data.iterations;
  delete data.sizes;
  data.before = createHash('sha256').update(fs.readFileSync(before)).digest('hex');
  assert.notEqual(data.before, data.runtime['js/dom.js']);
  Object.assign(data, {tickets, fixture: digest(input), trials: await pairs(input, before, rounds)});
  save(data, process.argv.includes('--edits') ? 'edits-cpu' : 'bridge-cpu', false);
}

module.exports = {pairs, rounds};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
