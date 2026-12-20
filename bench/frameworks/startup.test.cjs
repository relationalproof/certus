const {test} = require('node:test');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {slot} = require('./pool.cjs');
const {pythonClient} = require('./perf.cjs');
const {modes, order, traces} = require('./startup.cjs');
const {tickets} = require('./concurrency.cjs');

async function sample(mode, input) {
  let row;
  const lane = slot('pool', 0, result => { row = result; }, () => pythonClient('startup_worker.py', [mode]));
  try {
    assert.equal(await lane.run(input), null);
    return row;
  } finally {
    await lane.close();
  }
}

test('only the benchmark binary accepts the startup profile request', () => {
  for (const worker of ['certus_js', 'certus_profile', 'certus_startup']) {
    const frame = kind => Buffer.from([kind.charCodeAt(0), 0, 0, 0, 0]);
    const {status, stdout} = spawnSync(path.join(__dirname, '../../bazel-bin/js', worker), [],
      {input: Buffer.concat(['w', 'i', 'X'].map(frame))});
    assert.equal(status, worker === 'certus_startup' ? 0 : 2);
    assert.equal(stdout.length > 0, worker === 'certus_startup');
  }
});

test('only byte-identical pinned scripts use the embedded objects', async () => {
  const input = plan(tickets);
  const {frames} = await sample('profile-cached', input);
  assert.deepEqual(frames.slice(1).map(f => f[1] > 0), [true, false, true, true, false]);
  const source = await sample('profile-source', input);
  assert.ok(source.frames.slice(1).every(f => f[1] === 0));
  // One changed byte of whitespace in React, a longer React DOM source.
  const changed = [input.loads[0].replace('\n;void 0;', ' ;void 0;'), input.loads[1] + ' '];
  assert.notEqual(changed[0], input.loads[0]);
  assert.equal(Buffer.byteLength(changed[0]), Buffer.byteLength(input.loads[0]));
  const miss = await sample('profile-cached', {...input, loads: changed});
  assert.deepEqual(miss.frames.slice(1).map(f => f[1] > 0), [true, false, false, false, false]);
});

test('ordinary and embedded code preserve the complete inbox request and state trace', async () => {
  const hashes = await traces(plan(tickets));
  assert.equal(new Set(Object.values(hashes)).size, 1);
  assert.equal(Object.keys(hashes).length, 4);
});

test('six rounds balance positions and immediate predecessors', () => {
  const orders = modes.map((_, r) => order(r));
  for (const i of modes.keys()) assert.deepEqual(new Set(orders.map(row => row[i])), new Set(modes));
  assert.equal(new Set(orders.flatMap(row => row.slice(1).map((m, i) => row[i] + '/' + m))).size, 30);
});
