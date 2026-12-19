const {test} = require('node:test');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const {trial} = require('./scale.cjs');

test('the QuickJS loops and real DOM moves check the 32-child boundary', () => {
  execFileSync('python3', ['-c', `
from cache import LOOPS, javascript, sample
for size in (32, 33, 34):
    for case in [*LOOPS, 'before', 'after']:
        sample(javascript.BOOT, size, case)
`], {cwd: __dirname});
});

test('the baseline adapter loads the requested script in an isolated worker', async () => {
  const dom = path.resolve(__dirname, '../../js/dom.js');
  const result = await trial('before', 'react', 64, '--dom=' + dom);
  assert.deepEqual(Object.keys(result.ns), ['mount', 'insert', 'remove']);
  await assert.rejects(trial('before', 'react', 64, '--dom=' + __filename), /reset|stopped|error/i);
});
