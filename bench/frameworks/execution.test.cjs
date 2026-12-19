const {test} = require('node:test');
const assert = require('node:assert/strict');
const {trial, schedule} = require('./execution.cjs');
const {frameworks} = require('./perf.cjs');

test('each workload reverses the control and profile across rounds', () => {
  for (const item of schedule(1)) {
    const modes = round => schedule(round).filter(t => t.size === item.size &&
      t.framework === item.framework).map(t => t.mode);
    assert.deepEqual(modes(1).sort(), ['control', 'profile']);
    assert.deepEqual(modes(1), modes(2).reverse());
  }
});

for (const f of frameworks) {
  test(f + ' preserves native writes and accounts for nested DOM calls', async () => {
    const control = await trial(f, 64, 'control');
    const profile = await trial(f, 64, 'profile');
    for (const [op, s] of Object.entries(profile)) {
      assert.equal(s.writes, control[op].writes);
      assert.equal(s.bridge.calls, Object.values(s.calls).reduce((a, b) => a + b, 0));
      assert.ok(s.view > 0 && s.render > s.dom && s.dom > 0);
      assert.ok(s.elapsed >= s.bridge.wall && s.bridge.wall >= s.service && s.service >= s.page);
      assert.ok(s.page > 0 && s.bridge.cpu > 0);
      assert.equal(control[op].bridge, undefined);
    }
    if (f === 'react') assert.equal(profile.insert.methods.appendChild, 64);
  });
}
