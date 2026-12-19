// Compare fresh workers on the same offline Rattle session protocol.
const assert = require('node:assert/strict');
const {pythonPage, metadata} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {plan} = require('./rotation.cjs');
const {verify} = require('./scale.cjs');
const {sizes, save} = require('./execution.cjs');

const cycles = 5;
const cases = [...sizes.map(size => ({size, edit: 'list'})), {size: 1024, edit: 'rotate'}];

function schedule(round) {
  return cases.flatMap((_, i) => {
    const index = (round + i) % cases.length;
    const engines = (round + index) % 2 ? ['v8', 'quickjs'] : ['quickjs', 'v8'];
    return engines.map(engine => ({...cases[index], engine}));
  });
}

async function trial({size, edit, engine}) {
  const {html, steps} = program('react', 'event');
  const {evaluate, close} = await pythonPage(html, 'engine_worker.py', [engine, process.execPath]);
  try {
    const samples = {};
    async function record(name, measure, memory = false) {
      const sample = await evaluate({measure, memory});
      assert.ok(sample.ns > 0 && sample.cpu > 0, name + ' clock did not advance');
      if (memory) assert.ok(sample.pssKiB > 0 && sample.rssKiB >= sample.pssKiB);
      samples[name] = sample;
    }
    await record('start', 'void 0', true);
    for (const step of steps.filter(s => s.name.startsWith('load '))) {
      await record(step.name.slice(5), step.source);
    }
    const list = edit === 'list' ? listPlan('react', size) : plan(size, 'front');
    await record('setup', list.setup);
    const [mount, update, remove] = list.operations;
    async function render(label, op, memory = false) {
      await record(label, op.source, memory);
      await verify(evaluate, op.expected);
    }
    await render('mount', mount, true);
    if (edit === 'list') {
      await render('insert', update);
      await render('remove', remove, true);
    } else {
      for (let i = 1; i <= cycles; i++) {
        await render('front' + i, update);
        await render('back' + i, mount, i === cycles);
      }
    }
    return samples;
  } finally {
    await close();
  }
}

function effects(samples) {
  return Object.entries(samples).map(([key, {calls, writes}]) => [key, calls, writes]);
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = metadata(smoke ? 1 : 21, ['engines.cjs', 'engine_worker.py', 'v8-worker.cjs',
    'scale.cjs', 'rotation.cjs', 'execution.cjs']);
  assert.match(data.affinity, /^\d+$/, 'Pin the driver to one logical CPU');
  delete data.iterations;
  Object.assign(data, {sizes, cycles, v8: process.versions.v8});
  for (let round = 0; round <= data.rounds; round++) {
    let previous;
    for (const [i, item] of schedule(round).entries()) {
      const samples = await trial(item);
      if (i % 2) assert.deepEqual(effects(samples), effects(previous));
      previous = samples;
      if (round) data.trials.push({round, ...item, samples});
    }
    console.log('Round', round);
  }
  save(data, 'engines', smoke);
}

module.exports = {schedule, trial, effects, cycles};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
