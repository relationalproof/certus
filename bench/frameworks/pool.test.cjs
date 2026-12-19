const assert = require('node:assert/strict');
const {test} = require('node:test');
const {execFileSync} = require('node:child_process');
const {pythonClient} = require('./perf.cjs');

test('real Rattle sessions enforce lease, cookie, budget, snapshot and document boundaries', () => {
  execFileSync('python3', ['pool_isolation.py'], {cwd: __dirname});
});

test('a warm worker rejects stale calls after switching owners', async () => {
  const {request, close} = pythonClient('pool_worker.py', ['pool']);
  const a = {owner: 'alpha', token: 'one'};
  const b = {owner: 'beta', token: 'two'};
  try {
    assert.equal(await request({action: 'ready'}), true);
    await request({...a, action: 'open', html: '<p>alpha</p>'});
    await request({...a, action: 'evaluate', source: 'globalThis.secret = 1'});
    await request({...a, action: 'finish'});
    await request({...b, action: 'open', html: '<p>beta</p>'});
    await assert.rejects(request({...a, action: 'evaluate', source: '1'}), /owner mismatch/);
    assert.deepEqual(await request({...b, action: 'evaluate',
      source: "[typeof secret,document.querySelector('p').textContent]"}), ['undefined', 'beta']);
  } finally {
    await close();
  }
});

const {slot, modes, sustain, trial} = require('./pool.cjs');
const {plan} = require('./spa.cjs');

test('failed jobs retire their worker and the next job starts with a clean document', async () => {
  const input = plan(240);
  for (const mode of modes) {
    const lane = slot(mode, 0);
    try {
      const broken = structuredClone(input);
      broken.steps[1].source = "throw Error('failed work')";
      assert.deepEqual(await lane.run(broken), {stage: 'search', cause: 'runtime'});
      assert.equal(await lane.run(input), null);
      assert.equal(await lane.run(input), null);
    } finally {
      await lane.close();
    }
  }
});

test('all modes account for a full process tree per active job before and after timing', async () => {
  for (const mode of modes) {
    const sample = await trial(plan(240), {mode, width: 2}, 1, 4);
    assert.equal(sample.prepare === 0, mode === 'fresh');
    assert.ok(sample.before > 0 && sample.after > 0);
    assert.equal(sample.samples.length, 2);
    assert.equal(sample.samples.flatMap(s => s.durations).length, 4);
    assert.deepEqual(sample.samples.flatMap(s => s.failures), []);
  }
});

test('a fast lane accepts more jobs while a slow lane is still running', async () => {
  let unblock;
  const blocked = new Promise(resolve => { unblock = resolve; });
  let fast = 0;
  const a = {run: () => blocked};
  const b = {run: async () => {
    if (++fast === 5) unblock(null);
    return fast === 2 ? {stage: 'open', cause: 'timeout'} : null;
  }};
  const {samples} = await sustain([a, b], {}, 1, 6);
  assert.deepEqual(samples.map(s => s.durations.length), [1, 5]);
  assert.deepEqual(samples[1].failures, [{job: 1, stage: 'open', cause: 'timeout'}]);
});
