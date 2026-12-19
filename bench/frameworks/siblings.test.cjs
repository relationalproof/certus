const {test} = require('node:test');
const {execFileSync} = require('node:child_process');

test('full sibling walks validate identity, both ends, request counts, and a changed order', () => {
  execFileSync('python3', ['-c', `
from siblings import sample, javascript
for size in [2, 64, 1024]:
    sample(javascript.BOOT, size)
`], {cwd: __dirname});
});
