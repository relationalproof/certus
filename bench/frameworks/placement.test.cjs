const assert = require('node:assert/strict');
const {test} = require('node:test');
const {program} = require('./run.cjs');
const {instrument, trial} = require('./placement.cjs');

test('placement instrumentation only accepts the pinned React DOM source', () => {
  const {source} = program('react', 'event').steps.find(s => s.name === 'load react-dom');
  assert.equal(instrument(source, 'control'), source);
  assert.throws(() => instrument(' ' + source, 'count'));
  assert.throws(() => instrument(source, 'unknown'));
  assert.ok(!instrument(source, 'timed').includes('placement.visits'));
});

test('React placement walks fibers without issuing host requests during the search', async () => {
  const size = 32;
  for (const [edit, calls, visits] of [['front', 31, 465], ['back', 1, 0], ['insert', 32, 496]]) {
    assert.deepEqual(await trial(size, edit, 'count'), {calls, visits, requests: 0});
    const timed = await trial(size, edit, 'timed');
    const control = await trial(size, edit, 'control');
    assert.equal(timed.calls, calls);
    assert.ok(timed.search >= 0 && timed.search <= timed.cpu);
    assert.ok(timed.bridge > 0);
    assert.equal(timed.bridge, control.bridge);
  }
});
