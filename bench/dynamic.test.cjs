const assert = require('node:assert/strict');
const { test } = require('node:test');
const { chromium } = require('playwright');
const { certus, fixtures, probe } = require('./dynamic.cjs');

test('compare every application turn and resource count', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const results = await fixtures(browser);
  const byName = new Map(results.map(item => [item.name, item]));
  assert.equal(byName.size, 12);
  for (const group of ['dom', 'events', 'fetch', 'hydration']) {
    assert.equal(results.filter(r => r.group === group && r.match).length, 3, group);
  }
  assert.deepEqual(byName.get('refresh after attachment').actual,
    {values: [true, '42', '42!'], requests: 1});
  assert.deepEqual(byName.get('bubble and once').actual.values, ['2', '2AB', '2ABA']);
  for (const result of results) {
    assert.deepEqual(result.actual, result.reference, result.name);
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

test('seeded moves preserve preorder, parents, text and identity across turns', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
  const html = '<main><div>0</div><div>1</div><div>2</div><div>3</div></main>';
  await page.setContent(html);
  const steps = [`globalThis.pool = [document.querySelector('main'), ...document.querySelectorAll('div')];
    for (let i = 4; i < 8; i++) {
      const node = document.createElement('div');
      node.textContent = i;
      pool.push(node);
    }
    pool.length`];
  let seed = 171;
  function choose(count) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return Math.floor(seed * count / 4294967296);
  }
  // Generate only legal moves. Rollback on rejected cycles is tested in Python.
  const parents = [-1, 0, 0, 0, 0, -1, -1, -1, -1];
  for (let i = 0; i < 96;) {
    const replace = choose(2) === 1;
    const target = choose(parents.length);
    const child = 1 + choose(parents.length - 1);
    const parent = replace ? parents[target] : target;
    if (target === child || parent === -1) continue;
    let ancestor = parent;
    while (ancestor !== -1 && ancestor !== child) ancestor = parents[ancestor];
    if (ancestor === child) continue;
    parents[child] = parent;
    if (replace) parents[target] = -1;
    steps.push(`pool[${target}].${replace ? 'replaceWith' : 'appendChild'}(pool[${child}]);
      [Array.from(document.querySelectorAll('main *'), el => pool.indexOf(el)),
       pool.slice(1).map(el => [pool.indexOf(el.parentElement), el.isConnected, el.textContent])]`);
    i++;
  }
  const actual = certus(html, steps, false);
  assert.equal(actual.error, undefined);
  assert.equal(actual.values.length, steps.length);
  for (const [i, step] of steps.entries()) {
    assert.deepEqual(actual.values[i], await page.evaluate(step), 'turn ' + i);
  }
});
