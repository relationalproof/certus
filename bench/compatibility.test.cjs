const assert = require('node:assert/strict');
const { test } = require('node:test');
const { chromium } = require('playwright');
const { compare, reference, score, selectors } = require('./compatibility.cjs');

const html = '<!doctype html><html><head><title>Example</title></head><body>' +
  '<main><p>One <img alt="icon"></p><a href="/x?a=1&amp;b=2">Two</a>' +
  '<span hidden>hidden</span><span aria-hidden="true">hidden</span></main>' +
  '<script>document.querySelector("main").remove()</script></body></html>';
const input = Buffer.from(html);

test('static DOM metrics', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ offline: true, serviceWorkers: 'block' });
  const ref = await page.evaluate(reference, { html, selectors });
  assert.equal(ref.text.replace(/\s+/g, ' ').trim(), 'One icon Two');
  assert.deepEqual(ref.hrefs, ['/x?a=1&b=2']);
  const exact = await compare(page, input);
  assert.ok(exact.same_tree && exact.same_text && exact.same_hrefs);
  assert.deepEqual(exact.all_mismatch, []);
  assert.deepEqual(exact.first_mismatch, []);
  assert.ok(exact.both_empty.includes(selectors.indexOf('li')));

  // Perturb only the reference so the test does not depend on any known parser bug.
  const links = selectors.indexOf('a[href]');
  const all = selectors.indexOf('*');
  ref.queries[links] = [];
  ref.queries[all].reverse();
  ref.tree[2][0] = 0;
  ref.hrefs[0] = '/different';
  ref.text += ' More';
  const changed = score(input, ref);
  assert.deepEqual(changed.count_mismatch, [links]);
  assert.deepEqual(changed.all_mismatch, [all, links]);
  assert.deepEqual(changed.first_mismatch, [all, links]);
  assert.equal(changed.both_empty.includes(links), false);
  assert.equal(changed.first_tree_diff.index, 3);
  assert.equal(changed.same_tree, false);
  assert.equal(changed.same_text, false);
  assert.equal(changed.same_hrefs, false);
});
