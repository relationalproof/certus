const {test} = require('node:test');
const assert = require('node:assert/strict');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {run} = require('./batch-cache.cjs');

test('both transports account for all four decoded objects per live job', () => {
  const input = plan(tickets);
  let sizes;
  for (const mode of ['cached', 'memfd']) {
    const t = run(input, mode, 2, 'profile', 4);
    assert.equal(t.profile.length, 4);
    const frames = t.profile.flatMap(([, frames]) => frames);
    assert.equal(frames.filter(f => f[2] === 'compile').length, 4);
    assert.equal(frames.filter(f => f[2] === 'wait').length, t.cache.waits);
    for (const [elapsed, records] of t.profile) {
      assert.equal(records.length, 4);
      sizes ??= records.map(f => f.slice(0, 2));
      assert.deepEqual(records.map(f => f.slice(0, 2)), sizes);
      let total = 0;
      for (const [, , , request, lookup, nested, reply, forward, map, decode, cpu, release] of records) {
        assert.ok(lookup >= nested && cpu >= 0 && decode > 0);
        assert.equal(map > 0 && release > 0, mode === 'memfd');
        total += request + lookup + reply + forward + map + decode + release;
      }
      assert.ok(total > 0 && total <= elapsed);
    }
    const memory = run(input, mode, 2, 'memory', 2);
    const page = memory.cache.pageSize;
    const sealed = sizes.reduce((sum, [, bytes]) => sum + page * Math.ceil(bytes / page), 0);
    assert.equal(memory.cache.sealedBytes, mode === 'memfd' ? sealed : 0);
  }
});
