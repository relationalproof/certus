const {test} = require('node:test');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const {trace} = require('./sibling-trace.cjs');

test('full sibling walks validate identity, both ends, request counts, and a changed order', () => {
  execFileSync('python3', ['-c', `
from siblings import sample, javascript
for size in [2, 64, 1024]:
    sample(javascript.BOOT, size)
`], {cwd: __dirname});
});

test('Preact can inspect each newly appended tail without indexing the growing list', async () => {
  const result = await trace(undefined, 128);
  assert.deepEqual(result.mount, {rebuilds: 0, slots: 0, tail: 0});
  for (const phase of [result.insert, result.remove]) {
    assert.ok(phase.rebuilds <= 2 && phase.slots <= 258);
  }
});
