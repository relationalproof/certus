// Compare observable state after each turn. Only the probes below are executable.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { isDeepStrictEqual, parseArgs } = require('node:util');
const { chromium } = require('playwright');
const { readPage, sample } = require('./compatibility.cjs');

const root = path.resolve(__dirname, '..');
const origin = 'https://demo.example/';
const markup = '<main><button id="add">Add</button><p id="out" data-count="2">2</p></main>';
const read = () => document.querySelector('#out').textContent;
const click = () => {
  document.querySelector('#add').click();
  return document.querySelector('#out').textContent;
};

// Each function executes as a separate turn. Preserve closures across turns.
const cases = [
  ['dom', 'text and attribute', [() => {
    const out = document.querySelector('#out');
    out.textContent = 'A & B';
    out.className = 'ready';
    return document.querySelector('p.ready') === out;
  }, read], [true, 'A & B']],
  ['dom', 'subtree replacement', [() => {
    const main = document.querySelector('main');
    main.textContent = 'replaced';
    return document.querySelectorAll('main *').length;
  }, () => document.querySelector('main').textContent], [0, 'replaced']],
  ['dom', 'classList', [() => {
    document.querySelector('#out').classList.add('ready');
    return document.querySelector('p.ready').textContent;
  }], ['2']],
  ['events', 'bubble and once', [() => {
    const out = document.querySelector('#out');
    document.querySelector('#add').addEventListener('click', () => { out.textContent += 'A'; });
    document.querySelector('main').addEventListener('click', () => { out.textContent += 'B'; }, {once: true});
    return out.textContent;
  }, click, click], ['2', '2AB', '2ABA']],
  ['events', 'cancel custom event', [() => {
    const button = document.querySelector('#add');
    button.addEventListener('update', e => {
      document.querySelector('#out').textContent = e.detail;
      e.preventDefault();
    });
    return button.dispatchEvent(new CustomEvent('update', {detail: 'done', cancelable: true}));
  }, read], [false, 'done']],
  ['events', 'capture listener', [() => {
    const out = document.querySelector('#out');
    document.querySelector('main').addEventListener('click', () => { out.textContent = 'capture'; }, true);
    return out.textContent;
  }, click], ['2', 'capture']],
  ['fetch', 'JSON and microtask', [async () => {
    const pending = fetch('/api/item');
    let state = 'start';
    queueMicrotask(() => { state = 'ready'; });
    const response = await pending;
    const item = await response.json();
    document.querySelector('#out').textContent = item.name + ' ' + item.count;
    return [response.status, state, response.bodyUsed];
  }, read], [[200, 'ready', true], 'Certus 42'], 1],
  ['fetch', 'two promises', [async () => {
    const values = await Promise.all([fetch('/api/item'), fetch('/api/item')]);
    const items = await Promise.all(values.map(r => r.json()));
    return items[0].count + items[1].count;
  }], [84], 2],
  ['fetch', 'Request object', [async () => {
    const response = await fetch(new Request('https://demo.example/api/item'));
    return (await response.json()).count;
  }], [42], 1],
  ['hydration', 'attach to server markup', [() => {
    const out = document.getElementById('out');
    let count = Number(out.getAttribute('data-count'));
    document.getElementById('add').addEventListener('click', () => { out.textContent = ++count; });
    return out.textContent;
  }, click, click], ['2', '3', '4']],
  ['hydration', 'refresh after attachment', [async () => {
    const out = document.getElementById('out');
    document.getElementById('add').addEventListener('click', () => { out.textContent += '!'; });
    out.textContent = (await (await fetch('/api/item')).json()).count;
    return out === document.getElementById('out');
  }, read, click], [true, '42', '42!'], 1],
  ['hydration', 'replace mismatched node', [() => {
    const replacement = document.createElement('p');
    replacement.id = 'out';
    replacement.textContent = 'client';
    document.getElementById('out').replaceWith(replacement);
    return replacement === document.querySelector('#out');
  }, read], [true, 'client']],
];

function certus(html, steps, network) {
  return JSON.parse(execFileSync('python3', [path.join(__dirname, 'dynamic.py')], {
    input: JSON.stringify({html, steps, network}), encoding: 'utf8', timeout: 15000,
  }));
}

async function fixtures(browser) {
  const results = [];
  for (const [group, name, functions, expected, count = 0] of cases) {
    const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
    let requests = 0;
    try {
      await page.route('**/*', route => {
        const url = route.request().url();
        if (url === origin) return route.fulfill({contentType: 'text/html', body: markup});
        if (url === origin + 'api/item') {
          requests++;
          return route.fulfill({json: {name: 'Certus', count: 42}});
        }
        return route.abort();
      });
      await page.goto(origin);
      const steps = functions.map(fn => '(' + fn.toString() + ')()');
      const values = [];
      for (const step of steps) values.push(await page.evaluate(step));
      const reference = {values, requests};
      assert.deepEqual(reference, {values: expected, requests: count}, name);
      const actual = certus(markup, steps, count > 0);
      results.push({group, name, reference, actual, match: isDeepStrictEqual(actual, reference)});
    } finally {
      await page.close();
    }
  }
  return results;
}

// Attach to existing markup and verify the listener still works on the next turn.
// DOMParser keeps captured scripts inert. No captured string becomes program text.
function attach(doc) {
  const body = doc.querySelector('body');
  const headings = doc.querySelectorAll('h1');
  const target = headings[0] || body;
  body.addEventListener('certus-update', event => {
    if (event.target === target) target.setAttribute('title', event.detail);
  });
  return headings.length;
}

async function interact(doc) {
  const target = doc.querySelector('h1') || doc.querySelector('body');
  target.dispatchEvent(new CustomEvent('certus-update', {bubbles: true, detail: 'attached'}));
  await Promise.resolve();
  target.className = 'certus-updated';
  return [target.getAttribute('title'), doc.querySelector('.certus-updated') === target];
}

async function probe(page, html) {
  await page.evaluate(source => {
    globalThis.inert = new DOMParser().parseFromString(source, 'text/html');
  }, html);
  const values = [];
  const steps = [];
  for (const fn of [attach, interact]) {
    const expression = '(' + fn.toString() + ')';
    values.push(await page.evaluate(expression + '(globalThis.inert)'));
    steps.push(expression + '(document)');
  }
  assert.deepEqual(values[1], ['attached', true]);
  const actual = certus(html, steps, false);
  const reference = {values, requests: 0};
  return {reference, actual, match: isDeepStrictEqual(actual, reference)};
}

async function snapshots(browser) {
  const {cache, report} = sample(true);
  const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
  const results = {};
  try {
    await page.route('**/*', route => route.abort());
    for (const [name, record] of Object.entries(report.pages)) {
      if (record.error) {
        results[name] = {error: record.error};
        continue;
      }
      const input = readPage(cache, name, record);
      results[name] = {sha256: record.sha256, ...await probe(page, input.toString('utf8'))};
    }
  } finally {
    await page.close();
  }
  return results;
}

async function main() {
  const {values: {holdout}} = parseArgs({options: {holdout: {type: 'boolean'}}});
  const browser = await chromium.launch();
  try {
    const digest = file => createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex');
    const report = {
      utc: new Date().toISOString(), node: process.version,
      chromium: browser.version(), playwright: require('playwright/package.json').version,
      parser_sha256: digest('bazel-bin/parse/certus_html'), worker_sha256: digest('bazel-bin/js/certus_js'),
      runtime_sha256: Object.fromEntries(['js/dom.js', 'js/network.js', 'transport/javascript.py']
        .map(file => [file, digest(file)])),
      fixtures: await fixtures(browser),
    };
    if (holdout) report.pages = await snapshots(browser);
    const out = path.join(root, '.work/dynamic-results.json');
    fs.mkdirSync(path.dirname(out), {recursive: true});
    fs.writeFileSync(out, JSON.stringify(report, null, 2) + '\n');
    for (const item of report.fixtures) console.log(item.group, item.name, item.match);
    if (holdout) {
      const pages = Object.values(report.pages).filter(p => p.sha256);
      console.log('Snapshot matches', pages.filter(p => p.match).length, 'of', pages.length);
    }
    console.log('Wrote', out);
  } finally {
    await browser.close();
  }
}

module.exports = { certus, fixtures, probe };
if (require.main === module) main().catch(err => { console.error(err); process.exitCode = 1; });
