const assert = require('node:assert/strict');
const {test} = require('node:test');
const {burst} = require('./burst.cjs');

const input = {loads: ['react', 'dom'], setup: 'setup', steps: ['hydrate', 'search', 'submit'].map(name =>
  ({name, source: name, inspect: 'read-' + name, expected: {name}}))};

function harness(fail = () => {}) {
  const log = [];
  const initialize = async () => ({
    async open(i) {
      fail(i, 'open');
      return {
        async evaluate(source) {
          if (i === 0 && source === 'hydrate') await new Promise(resolve => setImmediate(resolve));
          fail(i, source);
          log.push(source);
          if (source === '1') return 1;
          if (source.startsWith('read-')) return {name: source.slice(5)};
        },
        async close() { log.push('close'); },
      };
    },
    async close() { log.push('shutdown'); },
  });
  const sample = () => { log.push('sample'); return {processes: 4, pssKiB: 1024}; };
  return {initialize, sample, log};
}

test('every page verifies hydration before anyone searches and stays alive for sampling', async () => {
  const {initialize, sample, log} = harness();
  const wave = await burst(input, 3, initialize, sample);
  assert.ok(log.lastIndexOf('read-hydrate') < log.indexOf('search'));
  assert.deepEqual(log.slice(-5), ['sample', 'close', 'close', 'close', 'shutdown']);
  for (const row of wave.sessions) {
    assert.ok(row.ready <= wave.released && wave.released < row.done);
    assert.equal(row.failure, undefined);
  }
});

test('early and late failures count once and never block surviving sessions', async () => {
  const {initialize, sample, log} = harness((i, stage) => {
    if (!i && stage === 'open') throw Error('launch timed out');
    if (i === 1 && stage === 'read-hydrate') assert.fail('wrong nodes');
    if (i === 3 && stage === 'submit') throw Error('DOM call limit exceeded');
  });
  const wave = await burst(input, 4, initialize, sample);
  assert.deepEqual(wave.sessions.map(t => t.failure), [
    {stage: 'open', cause: 'timeout'}, {stage: 'hydrate', cause: 'mismatch'},
    undefined, {stage: 'submit', cause: 'limit'},
  ]);
  assert.equal(wave.tree, null);
  assert.deepEqual(log.slice(-4), ['close', 'close', 'close', 'shutdown']);
});

test('a shared launch failure counts every attempt and measurement failures still clean up', async () => {
  const wave = await burst(input, 3, async () => { throw Error('launch'); });
  assert.equal(wave.sessions.length, 3);
  assert.ok(wave.sessions.every(t => t.failure.stage === 'launch' && t.done === wave.released));
  const {initialize, log} = harness();
  await assert.rejects(burst(input, 2, initialize, () => { throw Error('missing memory'); }), /missing memory/);
  assert.deepEqual(log.slice(-3), ['close', 'close', 'shutdown']);
});
