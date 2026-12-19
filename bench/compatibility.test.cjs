const assert = require('node:assert/strict');
const { test } = require('node:test');
const { chromium } = require('playwright');
const { compare, measure, readPage, reference, sample, score, selectors } = require('./compatibility.cjs');
const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const { createHash } = require('node:crypto');

const html = '<!doctype html><html><head><title>Example</title></head><body>' +
  '<main><p>One <img alt="icon"></p><a href="/x?a=1&amp;b=2">Two</a>' +
  '<span hidden>hidden</span><span aria-hidden="true">hidden</span></main>' +
  '<script>document.querySelector("main").remove()</script></body></html>';
const input = Buffer.from(html);

test('single and paired timings use the recorded batch size and median', () => {
  const parser = path.resolve(__dirname, '../bazel-bin/parse/certus_html');
  for (const baseline of [undefined, parser]) {
    const result = measure(input, baseline);
    assert.deepEqual(Object.keys(result), ['bench', 'bench-query', 'bench-markdown']);
    for (const t of Object.values(result)) {
      assert.ok(t.iterations > 0);
      assert.equal(t.batches_ns.length, baseline ? 12 : 9);
      const batches = [...t.batches_ns].sort((a, b) => a - b);
      const median = baseline ? (batches[5] + batches[6]) / 2 : batches[4];
      assert.equal(t.median_ns, Math.round(median / t.iterations));
      if (baseline) {
        assert.equal(t.baseline_batches_ns.length, 12);
        const old = [...t.baseline_batches_ns].sort((a, b) => a - b);
        assert.equal(t.baseline_median_ns, Math.round((old[5] + old[6]) / 2 / t.iterations));
      } else {
        assert.equal(t.baseline_batches_ns, undefined);
      }
    }
  }
});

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

test('recover malformed documents like inert Chromium', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ offline: true, serviceWorkers: 'block' });
  const prefix = '<html><head></head><body>';
  const cases = {
    'repeated html': '<html><html class="app"><head></head><body>Content',
    'bare break end tags': prefix + '<p>One</br></br>Two</p>',
    'legacy entities': prefix + '<p>&copy 2026 &notin &notin;</p><a href="/?a&copy=1">ok</a>',
    'early metadata': '<html><meta/><head><title>Page</title></head><body>Ok',
    'body inside head': '<html><head><meta><body>Content',
    'embedded document': prefix + '<section><html><head></head><body>Inside</body></html><p>After',
    'early svg': '<html><head><svg></svg></head><body id="main">Page',
    'nested link in a card': prefix +
      '<a href="/one"><div><img></div><div><h2><a href="/two">More</a></h2></div></a>',
    'form with open descendants': prefix +
      '<form><div><section><input></form><p>Inside</p></section></div><button>Next</button>',
    'implied body': '<html><head><noscript><img alt="logo"></noscript>',
    'late body attributes': '<html><head><noscript><img alt="logo"></noscript>' +
      '<script>ignored()</script></head><body class="late"><main>Page</main>',
    'reconstructed links': prefix +
      '<ul><li><a href="/one">One</li>\n<li> <a href="/two">Two</a></li></ul>',
    'empty reconstructed link': prefix +
      '<ol><li><a href="/one">One</li>\n<li><a href="/two">Two</a></li></ol>',
    'no intervening text': prefix +
      '<ul><li><a href="/one">One</li><li><a href="/two">Two</a></li></ul>',
  };
  for (const [name, markup] of Object.entries(cases)) {
    await t.test(name, async () => {
      const result = await compare(page, Buffer.from(markup));
      assert.equal(result.same_tree, true, JSON.stringify(result.first_tree_diff));
      assert.equal(result.same_hrefs, true);
      assert.equal(result.same_text, true);
      assert.deepEqual(result.all_mismatch, []);
      assert.deepEqual(result.first_mismatch, []);
    });
  }
});

test('holdout replay checks the list, manifest and input bytes in its own cache', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'certus-replay-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const sha = data => createHash('sha256').update(data).digest('hex');
  fs.mkdirSync(path.join(root, 'bench'));
  const url = 'https://example.com/';
  const list = JSON.stringify({ group: { example: url } });
  const record = { group: 'group', url, sha256: sha(input) };
  for (const holdout of [false, true]) {
    const name = holdout ? 'holdout' : 'compatibility';
    const cache = path.join(root, '.work', name);
    fs.mkdirSync(cache, { recursive: true });
    const manifest = path.join(cache, 'manifest.json');
    fs.writeFileSync(path.join(root, 'bench', holdout ? 'holdout.json' : 'sites.json'), list);
    const report = { pages: { example: record } };
    fs.writeFileSync(manifest, JSON.stringify(report));
    if (holdout) {
      assert.throws(() => sample(true, root), /Site list changed/);
      report.sites_sha256 = sha(list);
      fs.writeFileSync(manifest, JSON.stringify(report));
    }
    const result = sample(holdout, root);
    assert.equal(result.cache, cache);
    assert.equal(result.out, path.join(root, '.work', name + '-results.json'));
    const page = path.join(cache, 'example.html');
    fs.writeFileSync(page, input);
    assert.deepEqual(readPage(cache, 'example', record), input);
    fs.writeFileSync(page, 'changed');
    assert.throws(() => readPage(cache, 'example', record), /example changed/);
    fs.writeFileSync(manifest, JSON.stringify({ ...report, pages: {} }));
    assert.throws(() => sample(holdout, root), assert.AssertionError);
  }
});
