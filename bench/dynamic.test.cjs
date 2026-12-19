const assert = require('node:assert/strict');
const { test } = require('node:test');
const { chromium } = require('playwright');
const { fixtures, probe } = require('./dynamic.cjs');

test('compare every application turn and resource count', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const results = await fixtures(browser);
  const byName = new Map(results.map(item => [item.name, item]));
  assert.equal(byName.size, 12);
  for (const group of ['dom', 'events', 'fetch', 'hydration']) {
    assert.ok(results.filter(r => r.group === group && r.match).length >= 2, group);
  }
  assert.deepEqual(byName.get('refresh after attachment').actual,
    {values: [true, '42', '42!'], requests: 1});
  assert.deepEqual(byName.get('bubble and once').actual.values, ['2', '2AB', '2ABA']);
  for (const result of results) {
    if (result.match) assert.deepEqual(result.actual, result.reference);
    else assert.notDeepEqual(result.actual, result.reference);
  }
});

test('captured markup stays inert and listeners do not leak across samples', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
  await page.route('**/*', route => route.abort());
  for (const headings of [2, 0]) {
    const html = '<html><head></head><body>' + '<h1>Hi</h1>'.repeat(headings) +
      '<script>document.querySelector("body").textContent = "executed"; throw Error("ran")</script>';
    const result = await probe(page, html);
    assert.equal(result.match, true);
    assert.deepEqual(result.actual.values, [headings, ['attached', true]]);
  }
});
