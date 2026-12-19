const assert = require('node:assert/strict');
const {test} = require('node:test');
const {bundles} = require('./app.cjs');
const {program, certus} = require('./run.cjs');
const {listPlan} = require('./list.cjs');

test('the last key moves, insertion adds one key and removal drops the moved key', () => {
  const {operations} = listPlan('react', 4);
  assert.deepEqual(operations.map(o => o.expected.labels), [
    ['0', '1', '2', '3'], ['3', 'new', '0', '1', '2'], ['new', '0', '1', '2'],
  ]);
});

for (const framework of Object.keys(bundles)) {
  test(framework + ' preserves keyed rows across list edits and a second mount', () => {
    const input = program(framework, 'event');
    const observations = Object.fromEntries(input.steps.filter(s => s.expected).map(s => [s.name, s.expected]));
    for (const size of [2, 8]) {
      const list = listPlan(framework, size);
      input.steps.push({name: 'setup', source: list.setup});
      for (const op of list.operations) {
        const name = size + ' ' + op.name;
        observations[name] = op.expected;
        input.steps.push({name: op.name, source: op.source}, {name, source: list.inspect, expected: op.expected});
      }
      input.steps.push({name: 'close', source: list.close});
    }
    assert.deepEqual(certus(input), {observations});
  });
}
