// Two one-position rotations with no new or removed keys. Reuse the same
// update entry point so both directions get the same instrumentation.
const assert = require('node:assert/strict');
const {listPlan} = require('./list.cjs');
const {trial, reportBase, save} = require('./execution.cjs');

function plan(size, direction) {
  const list = listPlan('react', size);
  const keys = list.operations[0].expected.labels;
  const labels = keys.slice();
  const original = "[keys.at(-1), 'new', ...keys.slice(0, -1)]";
  assert.equal(list.setup.split(original).length, 2);
  if (direction === 'front') {
    list.setup = list.setup.replace(original, '[keys.at(-1), ...keys.slice(0, -1)]');
    labels.unshift(labels.pop());
  } else {
    assert.equal(direction, 'back');
    list.setup = list.setup.replace(original, '[...keys.slice(1), keys[0]]');
    labels.push(labels.shift());
  }
  list.operations[1].expected.labels = labels;
  list.operations.pop();
  return list;
}

function schedule(round) {
  const items = [];
  for (const mode of round % 2 ? ['control', 'profile'] : ['profile', 'control']) {
    const directions = (round + Number(mode === 'profile')) % 2 ? ['front', 'back'] : ['back', 'front'];
    for (const direction of directions) items.push({direction, mode});
  }
  return items;
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = reportBase(smoke, ['rotation.cjs', 'execution.cjs', 'execution_worker.py', 'dom-probes.js', 'scale.cjs']);
  data.sizes = [1024];
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const {insert} = await trial('react', 1024, item.mode, plan(1024, item.direction));
      if (round) data.trials.push({round, ...item, sample: insert});
    }
    console.log('Round', round);
  }
  save(data, 'rotation', smoke);
}

module.exports = {plan, schedule};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
