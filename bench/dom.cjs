// Compare selected element positions, independent of how text nodes are split.
const { chromium } = require('playwright');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

process.chdir(path.join(__dirname, '..'));
const pages = require('./html-results.json').pages;
const selectors = [
  '*', 'body', 'head > title', 'a[href]', 'p', 'main a', '[id]', '[class]',
  'link[rel="stylesheet"]', 'input[type=hidden]', 'body > div', 'table > tbody > tr',
  'td.title a', '.athing', '.titleline > a', '#hnmain', 'pre code', '[data-lang]',
  'template > *', 'body script', 'DIV[class] a[href]', 'meta[name=viewport]',
];

async function check() {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.route('**/*', route => route.abort());
    const page = await context.newPage();
    for (const name of Object.keys(pages)) {
      const input = fs.readFileSync(`.work/pages/${name}.html`);
      const reference = await page.evaluate(({ html, selectors }) => {
        const doc = new DOMParser().parseFromString(html, 'text/html');
        const order = new Map(Array.from(doc.querySelectorAll('*'), (node, i) => [node, i + 1]));
        return selectors.map(css => Array.from(doc.querySelectorAll(css), node => order.get(node)));
      }, { html: input.toString(), selectors });

      function run(...args) {
        return execFileSync('bazel-bin/parse/certus_html', args, { input, encoding: 'utf8' }).trim();
      }
      const ids = new Map();
      run('dump').split('\n').forEach((line, i) => {
        if (line.split(' ')[1] !== 'T') ids.set(i + 1, ids.size + 1);
      });
      for (const [index, css] of selectors.entries()) {
        const raw = run('query-all', css);
        const result = raw ? raw.split('\n').map(id => ids.get(Number(id))) : [];
        assert.deepEqual(result, reference[index], `${name} query-all ${css}`);
        assert.equal(run('query', css), raw.split('\n')[0], `${name} query ${css}`);
      }
      console.log(name, ids.size, 'elements,', selectors.length, 'selectors passed');
    }
    console.log('Chromium', browser.version());
  } finally {
    await browser.close();
  }
}

check().catch(err => { console.error(err); process.exitCode = 1; });
