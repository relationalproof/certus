// Fresh sessions match scale.cjs. Count operations without a timer.
const {count} = require('./calls.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {frameworks} = require('./perf.cjs');
const {sizes} = require('./scale.cjs');

function traceEdits(framework, size, mountOnly = false) {
  const input = program(framework, 'event');
  const plan = listPlan(framework, size);
  input.steps = input.steps.filter(step => step.name.startsWith('load '));
  input.steps.push({name: 'setup', source: plan.setup});
  for (const {name, source} of plan.operations) {
    input.steps.push({name, size, source});
    if (mountOnly) break;
  }
  return count(input).map(row => ({framework, ...row}));
}

function trace(framework, size) {
  return traceEdits(framework, size, true)[0];
}

module.exports = {trace, traceEdits};
if (require.main === module) {
  const mountOnly = process.argv[2] !== '--edits';
  const rows = frameworks.flatMap(f => sizes.flatMap(size => traceEdits(f, size, mountOnly)));
  console.log(JSON.stringify(rows, null, 2));
}
