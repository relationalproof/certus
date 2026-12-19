// Attribute synchronous CPU time and nested request intervals independently.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {certusPage, frameworks, metadata} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {verify} = require('./scale.cjs');

async function trial(framework, size, mode, plan = listPlan(framework, size)) {
  const {html, steps} = program(framework, 'event');
  const {evaluate, close} = await certusPage(html, '--' + mode);
  try {
    for (const step of steps) {
      if (step.name.startsWith('load ')) await evaluate(step.source);
    }
    // Keep the original view and renderer. Insert one phase boundary after h().
    let setup = plan.setup;
    if (mode === 'profile') {
      const marker = 'if (root) ReactDOM.flushSync';
      assert.equal(plan.setup.split(marker).length, 2);
      setup = setup.replace(marker, '__stages.viewReady(); ' + marker);
    }
    await evaluate(setup);
    const samples = {};
    for (const op of plan.operations) {
      samples[op.name] = await evaluate(op.source);
      await verify(evaluate, op.expected);
    }
    return samples;
  } finally {
    await close();
  }
}

const sizes = [128, 512, 1024];
function schedule(round) {
  const items = [];
  for (let i = 0; i < sizes.length; i++) {
    const size = sizes[(round + i) % sizes.length];
    for (let j = 0; j < frameworks.length; j++) {
      const framework = frameworks[(j + round + i) % frameworks.length];
      const flip = (round + sizes.indexOf(size) + frameworks.indexOf(framework)) % 2;
      for (const mode of flip ? ['profile', 'control'] : ['control', 'profile']) {
        items.push({framework, size, mode});
      }
    }
  }
  return items;
}

function reportBase(smoke, files) {
  const data = metadata(smoke ? 1 : 21, files);
  assert.match(data.affinity, /^\d+$/, 'Use taskset -c with one available logical CPU');
  data.sizes = sizes;
  delete data.iterations;
  for (const file of ['bazel-bin/js/certus_profile', 'js/worker.c', 'js/profile.h']) {
    const content = fs.readFileSync(path.resolve(__dirname, '../..', file));
    data.runtime[file] = require('node:crypto').createHash('sha256').update(content).digest('hex');
  }
  return data;
}

function save(data, name, smoke) {
  const folder = path.resolve(__dirname, '../../.work');
  fs.mkdirSync(folder, {recursive: true});
  fs.writeFileSync(path.join(folder, name + (smoke ? '-smoke' : '') + '.json'),
    JSON.stringify(data, null, 2) + '\n');
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = reportBase(smoke, ['execution.cjs', 'execution_worker.py', 'dom-probes.js', 'scale.cjs']);
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const samples = await trial(item.framework, item.size, item.mode);
      if (round) data.trials.push({round, ...item, samples});
    }
    console.log('Round', round);
  }
  save(data, 'execution', smoke);
}

module.exports = {trial, sizes, schedule, reportBase, save};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
