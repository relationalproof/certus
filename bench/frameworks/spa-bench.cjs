// One fresh process tree at a time. All engines use the Node driver's clock.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {browserPage, pythonPage, metadata, timed, memory} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {plan, replay, sizes} = require('./spa.cjs');

const engines = ['quickjs', 'v8', 'chromium'];
const digest = data => createHash('sha256').update(JSON.stringify(data)).digest('hex');
function schedule(round) {
  return sizes.flatMap((_, i) => {
    const index = (round + i) % sizes.length;
    const k = round + index;
    const stride = Math.floor((round - 1) / 3) % 2 ? 2 : 1;
    return engines.map((_, j) => ({size: sizes[index], engine: engines[(k + j * stride) % 3]}));
  });
}

const certus = (html, engine) => pythonPage(html, 'engine_worker.py', [engine, process.execPath]);

// Collect bridge counts in separate sessions to keep both timing paths free
// of CPU probes and return only ordinary evaluation results during a trial.
async function trace(input, engine) {
  const {evaluate, close} = await certus(input.html, engine);
  const counts = {};
  try {
    await evaluate('1');
    await replay(input, evaluate, async (name, source) => {
      const {calls, writes} = await evaluate({measure: source, memory: false});
      counts[name] = {calls, writes};
    });
    return counts;
  } finally {
    await close();
  }
}

async function trial(input, engine) {
  assert.ok(engines.includes(engine));
  const start = process.hrtime.bigint();
  const page = engine === 'chromium' ? await browserPage(input.html) : await certus(input.html, engine);
  const {evaluate, close} = page;
  try {
    assert.equal(await evaluate('1'), 1);
    const ns = {start: Number(process.hrtime.bigint() - start)};
    ns.noop = (await timed(evaluate, '1')).ns;
    const observations = await replay(input, evaluate, async (name, source) => {
      ns[name] = (await timed(evaluate, source)).ns;
    });
    const tree = memory();
    return {ns, tree, observed: digest(observations), chromium: page.version};
  } finally {
    await close();
  }
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = metadata(smoke ? 1 : 21, ['spa.cjs', 'spa-bench.cjs', 'engine_worker.py',
    'v8-worker.cjs', 'execution.cjs']);
  assert.match(data.affinity, /^\d+$/, 'Use taskset to select one logical CPU');
  delete data.iterations;
  Object.assign(data, {sizes, v8: process.versions.v8, fixtures: []});
  const inputs = new Map();
  for (const size of sizes) {
    const input = plan(size);
    inputs.set(size, input);
    const counts = await trace(input, 'quickjs');
    assert.deepEqual(await trace(input, 'v8'), counts);
    data.fixtures.push({size, sha256: digest(input), counts});
  }
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const row = await trial(inputs.get(item.size), item.engine);
      if (round) data.trials.push({round, ...item, ...row});
    }
    console.log('Round', round);
  }
  save(data, 'spa', smoke);
}

module.exports = {schedule, engines, trace, trial, digest};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
