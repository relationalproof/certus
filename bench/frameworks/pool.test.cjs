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
