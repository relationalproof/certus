// Keep Python in control for all turns from startup through the last return.
const assert = require('node:assert/strict');
const {pythonPage, metadata} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {plan} = require('./rotation.cjs');
const {verify} = require('./scale.cjs');
const {effects, cycles, schedule} = require('./engines.cjs');
const {save} = require('./execution.cjs');

function order(round) {
  return schedule(round).filter(item => item.edit === 'rotate');
}

async function trial({engine, size}) {
  const {html, steps} = program('react', 'event');
  const sequence = {start: 'void 0'};
  for (const step of steps.filter(s => s.name.startsWith('load '))) {
    sequence[step.name.slice(5)] = step.source;
  }
  const {setup, operations: [mount, front]} = plan(size, 'front');
  Object.assign(sequence, {setup, mount: mount.source});
  for (let i = 1; i <= cycles; i++) {
    sequence['front' + i] = front.source;
    sequence['back' + i] = mount.source;
  }
  const {evaluate, close} = await pythonPage(html, 'engine_worker.py', [engine, process.execPath]);
  try {
    const samples = await evaluate({sequence});
    await verify(evaluate, mount.expected);
    return samples;
  } finally {
    await close();
  }
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = metadata(smoke ? 1 : 21, ['engines.cjs', 'engine_worker.py', 'v8-worker.cjs',
    'scale.cjs', 'rotation.cjs', 'execution.cjs', 'continuous.cjs']);
  assert.match(data.affinity, /^\d+$/, 'Pin the driver to one logical CPU');
  delete data.iterations;
  Object.assign(data, {sizes: [1024], cycles, v8: process.versions.v8, cumulative: true});
  for (let round = 0; round <= data.rounds; round++) {
    const rows = [];
    for (const item of order(round)) rows.push({round, ...item, samples: await trial(item)});
    assert.deepEqual(effects(rows[0].samples), effects(rows[1].samples));
    if (round) data.trials.push(...rows);
    console.log('Round', round);
  }
  save(data, 'continuous', smoke);
}

module.exports = {order, trial};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
