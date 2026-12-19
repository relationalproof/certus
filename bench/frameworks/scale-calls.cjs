// Fresh sessions match scale.cjs. Observe the mount only, without a timer.
const {count} = require('./calls.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {frameworks} = require('./perf.cjs');
const {sizes} = require('./scale.cjs');

function trace(framework, size) {
  const input = program(framework, 'event');
  const plan = listPlan(framework, size);
  input.steps = input.steps.filter(step => step.name.startsWith('load '));
  input.steps.push({name: 'setup', source: plan.setup},
    {name: 'mount', size, source: plan.operations[0].source});
  const [mount] = count(input);
  return {framework, ...mount};
}

module.exports = {trace};
if (require.main === module) {
  const rows = frameworks.flatMap(f => sizes.map(size => trace(f, size)));
  console.log(JSON.stringify(rows, null, 2));
}
