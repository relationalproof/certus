// Measure the production source worker and three embedded variants separately
// from the two builds of the same workload with per-frame instrumentation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {metadata, pythonClient} = require('./perf.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {tickets} = require('./concurrency.cjs');
const {slot, all} = require('./pool.cjs');

const root = path.resolve(__dirname, '../..');
const rounds = 48;
const modes = ['source', 'dom', 'bundles', 'cached', 'profile-source', 'profile-cached'];
const files = ['bazel-bin/js/certus_startup', 'js/precompile.c', 'js/worker.c', 'js/startup.h',
  'js/BUILD.bazel', 'js/quickjs.BUILD', 'MODULE.bazel', 'bench/frameworks/BUILD.bazel'];
const scripts = ['startup.cjs', 'startup_worker.py', 'bridge_cpu.py', 'bridge_worker.py', 'pool.cjs',
  'pool_worker.py', 'spa.cjs', 'spa-bench.cjs', 'engine_worker.py', 'concurrency.cjs'];

function order(round) {
  return [0, 1, 5, 2, 4, 3].map(i => modes[(i + round) % modes.length]);
}

function worker(mode, onResult, trace = false) {
  return slot('pool', 0, onResult, () => pythonClient('startup_worker.py',
    trace ? [mode, '--trace'] : [mode]));
}

async function traces(input) {
  const hashes = {};
  let expected;
  for (const mode of modes.filter(m => !m.startsWith('profile-'))) {
    let trace;
    const lane = worker(mode, result => { trace = result; }, true);
    try {
      assert.equal(await lane.run(input), null);
      assert.equal(trace.turns.length, 29);
      expected ??= trace;
      assert.deepEqual(trace, expected);
      hashes[mode] = digest(trace.turns);
    } finally {
      await lane.close();
    }
  }
  return hashes;
}

async function measure(input, count) {
  const trials = [], lanes = {}, rows = {};
  for (const mode of modes) lanes[mode] = worker(mode, result => { rows[mode] = result; });
  try {
    for (let round = -1; round < count; round++) {
      for (const mode of order(round + (round < 0 ? modes.length : 0))) {
        rows[mode] = undefined;
        const start = process.hrtime.bigint();
        const error = await lanes[mode].run(input);
        const elapsed = Number(process.hrtime.bigint() - start);
        assert.equal(error, null, mode + ' failed');
        assert.ok(rows[mode]);
        if (round >= 0) trials.push({round, mode, elapsed, ...rows[mode]});
      }
    }
    return trials;
  } finally {
    await all(Object.values(lanes).map(lane => lane.close()));
  }
}

async function main() {
  const smoke = process.argv.includes('--smoke');
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : rounds, scripts);
  assert.match(data.affinity, /^\d+$/, 'pin to a single logical CPU');
  delete data.iterations;
  delete data.sizes;
  const read = name => fs.readFileSync(path.join(root, name));
  for (const name of files) data.runtime[name] = createHash('sha256').update(read(name)).digest('hex');
  data.bytes = ['certus_js', 'certus_startup'].map(name => read('bazel-bin/js/' + name).length);
  data.sourceBytes = [read('js/dom.js').length, ...input.loads.map(s => Buffer.byteLength(s)), Buffer.byteLength(input.setup)];
  Object.assign(data, {tickets, fixture: digest(input), traces: await traces(input)});
  data.trials = await measure(input, data.rounds);
  const out = path.join(root, '.work', smoke ? 'startup-smoke.json' : 'startup.json');
  fs.mkdirSync(path.dirname(out), {recursive: true});
  fs.writeFileSync(out, JSON.stringify(data).replaceAll('{"round":', '\n{"round":') + '\n');
  console.log(data.trials.length, 'verified jobs in', out);
}

module.exports = {rounds, modes, files, scripts, order, traces, measure};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
