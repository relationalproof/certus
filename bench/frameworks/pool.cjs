// A fixed number of sequential workers. Each lane immediately accepts the
// next job on completion. There is no timed barrier between jobs.
const assert = require('node:assert/strict');
const {pythonClient, memory} = require('./perf.cjs');
const {replay} = require('./spa.cjs');
const modes = ['fresh', 'pool', 'reuse'];
const clock = process.hrtime.bigint;

function slot(mode, index, onProfile, startClient) {
  if (onProfile) assert.equal(mode, 'pool');
  assert.ok(modes.includes(mode));
  let client, serial = 0, busy = false;
  async function close() {
    const prior = client;
    client = undefined;
    if (prior) await prior.close();
  }
  async function prepare() {
    if (!client) {
      client = startClient ? startClient() : onProfile ? pythonClient('pool_profile.py', []) :
        pythonClient('pool_worker.py', [mode]);
      assert.equal(await client.request({action: 'ready'}), true);
    }
  }
  async function run(input, hold) {
    assert.ok(!busy, 'overlapping jobs on one worker');
    busy = true;
    const token = index + '-' + (++serial);
    const owner = mode === 'reuse' ? 'owner-' + index : 'owner-' + token;
    let stage = 'prepare';
    try {
      await prepare();
      const send = (action, fields) => client.request({owner, token, action, ...fields});
      const evaluate = source => send('evaluate', {source});
      stage = 'open';
      const budget = await send('open', {html: input.html});
      stage = 'isolation';
      assert.equal(budget, 32);
      const key = JSON.stringify(token);
      assert.equal(await evaluate(`(() => {
        const root = document.getElementById('app');
        if ('poolJob' in globalThis || root.hasAttribute('data-job')) return false;
        globalThis.poolJob = ${key};
        root.setAttribute('data-job', poolJob);
        return true;
      })()`), true);
      await replay(input, evaluate, async (name, source) => {
        stage = name;
        await evaluate(source);
      });
      stage = 'isolation';
      assert.deepEqual(await evaluate("[poolJob, document.getElementById('app').getAttribute('data-job')]"),
        [token, token]);
      if (hold) {
        stage = 'sample';
        await hold();
      }
      stage = 'finish';
      const result = await send('finish');
      if (onProfile) onProfile(result);
      else assert.equal(result, true);
      if (mode === 'fresh') await close();
      return null;
    } catch (error) {
      // Never offer a failed worker to another job. Isolation and accounting
      // errors invalidate the run, including during the warm-up.
      await close();
      if (stage === 'isolation' || stage === 'sample') throw error;
      const cause = error.code === 'ERR_ASSERTION' ? 'mismatch' :
        /timeout|timed out/i.test(error.message) ? 'timeout' :
        /limit exceeded/i.test(error.message) ? 'limit' : 'runtime';
      return {stage, cause};
    } finally {
      busy = false;
    }
  }
  return {prepare, run, close};
}

// Drain sibling operations before closing their pipes, including on errors.
async function all(tasks) {
  const settled = await Promise.allSettled(tasks);
  const error = settled.find(t => t.status === 'rejected');
  if (error) throw error.reason;
  return settled.map(t => t.value);
}

async function checkpoint(lanes, input) {
  let release, arrivals = 0, tree;
  const gate = new Promise(resolve => { release = resolve; });
  function hold() {
    if (++arrivals === lanes.length) {
      tree = memory(lanes.length);
      release();
    }
    return gate;
  }
  await all(lanes.map(async lane => {
    try {
      assert.equal(await lane.run(input, hold), null, 'checkpoint job failed');
    } finally {
      // A failed job must not strand another lane in hold().
      release();
    }
  }));
  assert.equal(tree.processes, 3 * lanes.length);
  return tree.pssKiB;
}

async function sustain(lanes, input, targetNs, minimum) {
  const start = clock();
  let issued = 0, stopped = false;
  const samples = await all(lanes.map(async lane => {
    const durations = [], failures = [];
    do {
      issued++;
      const begin = clock();
      let failure;
      try {
        failure = await lane.run(input);
      } catch (error) {
        stopped = true;
        throw error;
      }
      const end = clock();
      if (failure) failures.push({job: durations.length, ...failure});
      durations.push(Number(end - begin));
    } while (!stopped && (issued < minimum || Number(clock() - start) < targetNs));
    return {durations, failures};
  }));
  return {elapsed: Number(clock() - start), samples};
}

async function trial(input, {mode, width}, targetNs, minimum) {
  const lanes = Array.from({length: width}, (_, i) => slot(mode, i));
  try {
    const start = clock();
    if (mode !== 'fresh') await all(lanes.map(lane => lane.prepare()));
    const prepare = mode === 'fresh' ? 0 : Number(clock() - start);
    const before = await checkpoint(lanes, input);
    const run = await sustain(lanes, input, targetNs, minimum);
    const after = await checkpoint(lanes, input);
    return {prepare, before, after, ...run};
  } finally {
    await all(lanes.map(lane => lane.close()));
  }
}

module.exports = {slot, all, checkpoint, sustain, trial, modes};
