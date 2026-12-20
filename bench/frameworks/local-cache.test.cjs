const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {run} = require('./batch-cache.cjs');
const {widths, modes, rounds, schedule} = require('./local-cache.cjs');

test('each width sees all six orders of the local and shared controls', () => {
  const trials = [...schedule()];
  assert.equal(trials.length, 42);
  for (const width of widths) {
    const orders = Array.from({length: rounds}, (_, round) => trials
      .filter(t => t.kind === 'timed' && t.width === width && t.round === round).map(t => t.mode));
    for (const order of orders) assert.deepEqual(new Set(order), new Set(modes));
    assert.equal(new Set(orders.map(order => order.join())).size, rounds);
  }
});

test('each occupied local worker compiles four times and reuses its own objects', () => {
  const input = plan(tickets);
  const timed = run(input, 'local', 2, 'timed', 6);
  assert.equal(timed.durations.length, 6);
  assert.equal(timed.laneJobs[0] + timed.laneJobs[1], 6);
  assert.deepEqual(timed.lanes.map(c => c.misses), [4, 4]);
  assert.equal(timed.lanes[0].hits + timed.lanes[1].hits, 16);
  const held = run(input, 'local', 2, 'memory', 2);
  assert.equal(held.processes, 7);
  assert.ok(held.lanes.every(c => c.sealedBytes > 0 && c.sealedBytes === timed.lanes[0].sealedBytes));
  assert.equal(held.cache, undefined);
});

test('cold and repeated local and hybrid CLI jobs match every source-mode reply', () => {
  const {execFileSync} = require('node:child_process');
  const path = require('node:path');
  const {batch, verify} = require('./batch.cjs');
  const input = plan(tickets);
  const payload = batch(input, 3);
  function replies(mode) {
    const args = ['batch', '--js', '--workers', '1'];
    if (mode) args.push('--bytecode-cache', mode);
    const lines = mode ? payload.trimEnd().split('\n').map(line =>
      JSON.stringify({origin: 'https://inbox.test', ...JSON.parse(line)}) + '\n').join('') : payload;
    const output = execFileSync(path.join(__dirname, '../../certus'), args,
      {input: lines, encoding: 'utf8', timeout: 30000});
    verify(input, 3, output);
    return output.trimEnd().split('\n').map(line => JSON.parse(line));
  }
  const expected = replies();
  for (const mode of ['local', 'hybrid']) assert.deepEqual(replies(mode), expected);
});
