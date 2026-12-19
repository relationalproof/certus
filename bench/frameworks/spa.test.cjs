const assert = require('node:assert/strict');
const {test} = require('node:test');
const {pythonPage} = require('./perf.cjs');
const {plan, sizes, replay} = require('./spa.cjs');

test('the inbox starts with server markup and has independent expectations for each transition', () => {
  for (const size of sizes) {
    const {html, steps} = plan(size);
    assert.equal(html.match(/<li>/g).length, 8);
    assert.match(html, /Invoice #4/);
    assert.ok(!html.includes('<script'));
    assert.equal(steps.length, 12);
    const state = Object.fromEntries(steps.map(s => [s.name, s.expected]));
    assert.equal(state.star.rows.filter((label, i) => label !== state.next.rows[i]).length, 1);
    assert.deepEqual(state.submit.rows, state.return.rows);
    assert.equal(state.empty.rows.length, 0);
    assert.equal(state.clear.rows.length, 8);
  }
});

for (const engine of ['quickjs', 'v8']) {
  test(engine + ' hydrates the inbox and handles all edits on both datasets', async () => {
    for (const size of sizes) {
      const input = plan(size);
      const {evaluate, close} = await pythonPage(input.html, 'engine_worker.py', [engine, process.execPath]);
      try {
        const actual = await replay(input, evaluate);
        assert.equal(actual.return.rows[0], '★ Invoice #52 — Call Ana ✓');
        assert.equal(actual.submit.draft, '');
      } finally {
        await close();
      }
    }
  });
}

test('identity checks detect replacement even when a row has identical text', async () => {
  const input = plan(sizes[0]);
  const {evaluate, close} = await pythonPage(input.html, 'engine_worker.py', ['quickjs', process.execPath]);
  try {
    await replay(input, evaluate);
    assert.equal(await evaluate(`const oldRow=document.querySelector('li');
      const replacement=document.createElement('li');
      replacement.textContent=oldRow.textContent;
      oldRow.replaceWith(replacement);
      inspectInbox().retained`), false);
  } finally {
    await close();
  }
});
