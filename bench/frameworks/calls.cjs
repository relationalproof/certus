// A separate untimed pass counts calls without instrumentation in the timing run.
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {frameworks, sizes, iterations} = require('./perf.cjs');

function profile(framework) {
  const input = program(framework, 'event');
  const [click, updated] = input.steps.slice(-2);
  for (let i = 0; i < iterations; i++) {
    input.steps.push({name: 'noop', source: '1', expected: 1}, click, {
      ...updated, expected: {...updated.expected, button: 'Count ' + (i + 2)},
    });
  }
  for (const size of sizes) {
    const plan = listPlan(framework, size);
    input.steps.push({name: 'setup', source: plan.setup});
    for (const {name, source, expected} of plan.operations) {
      input.steps.push({name, source, size}, {name: 'inspect', source: plan.inspect, expected});
    }
    input.steps.push({name: 'close', source: plan.close});
  }
  return count(input);
}

function count(input) {
  return JSON.parse(execFileSync('python3', [path.join(__dirname, 'calls.py')], {
    input: JSON.stringify(input), encoding: 'utf8', timeout: 30000,
  }));
}

module.exports = {profile, count};
if (require.main === module) {
  const profiles = Object.fromEntries(frameworks.map(name => [name, profile(name)]));
  console.log(JSON.stringify(profiles, null, 2));
}
