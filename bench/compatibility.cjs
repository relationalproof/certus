// Offline comparison against Chromium's inert HTML parser. No page scripts run.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium } = require('playwright');
const { parseArgs } = require('node:util');

const root = path.resolve(__dirname, '..');
const parser = path.join(root, 'bazel-bin/parse/certus_html');
const selectors = [
  '*', 'html', 'body', 'head > title', 'body > div', 'main', 'article', 'section',
  'h1', 'h2', 'p', 'li', 'pre code', 'table > tbody > tr', 'form', 'button',
  'a[href]', 'nav a', 'main a[href]', 'li > a', 'img[alt]', 'input[type=hidden]',
  'link[rel="stylesheet"]', 'meta[name=viewport]', 'script[src]', 'body script',
  '[id]', '[class]', '#main', '#content', '.container', 'DIV[class] a[href]',
];

function command(input, ...args) {
  return execFileSync(parser, args, { input, encoding: 'utf8', timeout: 15000, maxBuffer: 64 << 20 });
}

// Execute only this function in the isolated browser context.
function reference({ html, selectors }) {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const elements = Array.from(doc.querySelectorAll('*'));
  const order = new Map(elements.map((node, i) => [node, i + 1]));
  const tree = elements.map(node => [order.get(node.parentElement) || 0, node.localName.toLowerCase()]);
  const queries = selectors.map(css => Array.from(doc.querySelectorAll(css), node => order.get(node)));
  const hrefs = Array.from(doc.querySelectorAll('a[href]'), a => a.getAttribute('href'));

  // Reconstruct the documented plain-text projection independently on Chromium's DOM.
  const block = new Set(('h1 h2 h3 h4 h5 h6 p br li div main section article pre tr blockquote ' +
    'header footer nav hr ul ol').split(' '));
  const skip = new Set(['head', 'script', 'style', 'template', 'iframe']);
  const parts = [];
  function visit(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      parts.push(node.data);
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const tag = node.localName.toLowerCase();
    if (skip.has(tag) || node.hasAttribute('hidden') ||
        node.getAttribute('aria-hidden')?.toLowerCase() === 'true') return;
    if (block.has(tag)) parts.push(' ');
    if (tag === 'img') parts.push(node.getAttribute('alt') || '');
    for (const child of node.childNodes) visit(child);
    if (block.has(tag) || tag === 'td' || tag === 'th') parts.push(' ');
  }
  visit(doc.documentElement);
  return { tree, queries, hrefs, text: parts.join('') };
}

function arena(input) {
  const ids = new Map([[0, 0]]);
  const tree = [];
  const dump = command(input, 'dump').trim();
  for (const [index, row] of (dump ? dump.split('\n') : []).entries()) {
    const [parent, kind, lo, hi] = row.split(' ');
    if (kind === 'T') continue;
    assert.ok(ids.has(+parent) && +lo < +hi && +hi <= input.length, 'Invalid node span or parent');
    const tag = kind === 'B' ? 'tbody' : kind === 'D' ? 'body' : kind === 'H' ? 'head' :
      input.subarray(+lo, +hi).toString().toLowerCase();
    tree.push([ids.get(+parent), tag]);
    ids.set(index + 1, tree.length);
  }
  function query(mode, css) {
    const raw = command(input, mode, css).trim();
    return raw ? raw.split('\n').map(id => {
      assert.ok(+id > 0 && ids.has(+id), 'Unknown element ID');
      return ids.get(+id);
    }) : [];
  }
  return { tree, query };
}

function normalize(text) {
  return text.replace(/\s+/gu, ' ').trim();
}

async function compare(page, input) {
  const ref = await page.evaluate(reference, { html: input.toString('utf8'), selectors });
  return score(input, ref);
}

function score(input, ref) {
  const { tree, query } = arena(input);
  const mismatch = [];
  const bothEmpty = [];
  const firstMismatch = [];
  const countMismatch = [];
  const counts = [];
  const actualCounts = [];
  for (const [i, css] of selectors.entries()) {
    const actual = query('query-all', css);
    const first = query('query', css);
    const expected = ref.queries[i];
    const same = (id, index) => id === expected[index] && tree[id - 1][1] === ref.tree[id - 1][1];
    if (!expected.length && !actual.length) bothEmpty.push(i);
    if (expected.length !== actual.length) countMismatch.push(i);
    if (expected.length !== actual.length || !actual.every(same)) mismatch.push(i);
    if (first.length !== Math.min(expected.length, 1) || !first.every(same)) firstMismatch.push(i);
    counts.push(expected.length);
    actualCounts.push(actual.length);
  }
  const diff = tree.findIndex(([parent, tag], i) => ref.tree[i]?.[0] !== parent || ref.tree[i]?.[1] !== tag);
  const firstDiff = diff < 0 ? Math.min(tree.length, ref.tree.length) : diff;
  const sameTree = diff < 0 && tree.length === ref.tree.length;
  const text = normalize(command(input, 'text'));
  const expectedText = normalize(ref.text);
  const hrefs = command(input, 'matches-attr', 'a[href]', 'href');
  const sameHrefs = actualCounts[selectors.indexOf('a[href]')] === ref.hrefs.length &&
    hrefs === ref.hrefs.map(h => h + '\n').join('');
  return {
    elements: tree.length, chromium_elements: ref.tree.length, same_tree: sameTree,
    first_tree_diff: sameTree ? null : {
      index: firstDiff + 1, certus: tree[firstDiff] || null, chromium: ref.tree[firstDiff] || null,
    },
    certus_counts: actualCounts, chromium_counts: counts, both_empty: bothEmpty, count_mismatch: countMismatch,
    first_mismatch: firstMismatch, all_mismatch: mismatch,
    links: ref.hrefs.length, same_hrefs: sameHrefs,
    text_bytes: Buffer.byteLength(text), chromium_text_bytes: Buffer.byteLength(expectedText),
    same_text: text === expectedText,
    same_nonspace: text.replace(/\s/g, '') === expectedText.replace(/\s/g, ''),
  };
}

function measure(input, baseline) {
  const modes = ['bench', 'bench-query', 'bench-markdown'];
  const timing = {};
  const batch = (binary, mode, n) => {
    const ns = Number(execFileSync(binary, [mode, String(n)], { input, timeout: 15000 }));
    assert.ok(Number.isSafeInteger(ns) && ns > 0);
    return ns;
  };
  for (const mode of modes) {
    const probe = Math.max(1, Math.floor(524288 / input.length));
    const ns = batch(parser, mode, probe);
    const iterations = Math.max(1, Math.min(100000, Math.round(10000000 * probe / ns)));
    timing[mode] = { iterations, batches_ns: [] };
    if (baseline) {
      batch(baseline, mode, probe);
      timing[mode].baseline_batches_ns = [];
    }
  }
  // Rotate the three workloads and alternate which binary goes first.
  for (let i = 0; i < (baseline ? 12 : 9); i++) {
    for (const mode of modes) {
      const t = timing[mode];
      if (baseline && i % 2 === 0) t.baseline_batches_ns.push(batch(baseline, mode, t.iterations));
      t.batches_ns.push(batch(parser, mode, t.iterations));
      if (baseline && i % 2 === 1) t.baseline_batches_ns.push(batch(baseline, mode, t.iterations));
    }
    modes.push(modes.shift());
  }
  for (const t of Object.values(timing)) {
    const perPage = samples => {
      const sorted = [...samples].sort((a, b) => a - b);
      const mid = Math.floor(sorted.length / 2);
      const median = sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
      return Math.round(median / t.iterations);
    };
    t.median_ns = perPage(t.batches_ns);
    if (baseline) t.baseline_median_ns = perPage(t.baseline_batches_ns);
  }
  return timing;
}

function readPage(cache, name, record) {
  const data = fs.readFileSync(path.join(cache, name + '.html'));
  assert.equal(createHash('sha256').update(data).digest('hex'), record.sha256, name + ' changed');
  return data;
}

function sample(holdout, dir = root) {
  const name = holdout ? 'holdout' : 'compatibility';
  const cache = path.join(dir, '.work', name);
  const out = path.join(dir, '.work', name + '-results.json');
  const report = JSON.parse(fs.readFileSync(path.join(cache, 'manifest.json')));
  const raw = fs.readFileSync(path.join(dir, 'bench', holdout ? 'holdout.json' : 'sites.json'));
  // Older development captures predate the list digest.
  if (holdout || report.sites_sha256 !== undefined) {
    assert.equal(report.sites_sha256, createHash('sha256').update(raw).digest('hex'), 'Site list changed');
  }
  const sites = JSON.parse(raw);
  const entries = Object.entries(sites).flatMap(([group, items]) =>
    Object.entries(items).map(([name, url]) => [name, group, url]));
  assert.deepEqual(Object.entries(report.pages).map(([name, p]) => [name, p.group, p.url]), entries);
  return { cache, out, report };
}

async function main() {
  const { values: { baseline, holdout } } = parseArgs({
    options: { baseline: { type: 'string' }, holdout: { type: 'boolean' } },
  });
  const { cache, out, report } = sample(holdout);
  const pages = Object.entries(report.pages).filter(([, p]) => !p.error);
  assert.ok(pages.length, 'No HTML captured');
  report.replay_utc = new Date().toISOString();
  if (baseline) report.baseline_sha256 = createHash('sha256').update(fs.readFileSync(baseline)).digest('hex');
  report.selectors = selectors;
  report.cpu = os.cpus()[0].model;
  report.affinity = fs.readFileSync('/proc/self/status', 'utf8').match(/Cpus_allowed_list:\s*(.*)/)[1];
  report.parser_sha256 = createHash('sha256').update(fs.readFileSync(parser)).digest('hex');
  report.rattle = execFileSync('git', ['-C', path.join(root, '../rattle'), 'rev-parse', 'HEAD'],
    { encoding: 'utf8' }).trim();
  report.node = process.version;
  report.playwright = require('playwright/package.json').version;
  const browser = await chromium.launch({ headless: true });
  try {
    report.chromium = browser.version();
    const context = await browser.newContext({ offline: true, serviceWorkers: 'block' });
    await context.route('**/*', route => route.abort());
    const page = await context.newPage();
    for (const [name, p] of pages) {
      const result = await compare(page, readPage(cache, name, p));
      p.comparison = result;
      console.log(name, result.same_tree, result.all_mismatch.length, result.same_hrefs,
        result.same_text, JSON.stringify(result.first_tree_diff));
    }
  } finally {
    await browser.close();
  }
  for (const [name, p] of pages) p.timing = measure(readPage(cache, name, p), baseline);
  fs.writeFileSync(out, JSON.stringify(report, null, 2) + '\n');
  console.log('Wrote', out);
}

module.exports = { compare, measure, readPage, reference, sample, score, selectors };
if (require.main === module) main().catch(err => { console.error(err); process.exitCode = 1; });
