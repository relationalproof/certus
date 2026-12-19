// Local production distributions only. Every scenario starts with a clean page.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {isDeepStrictEqual} = require('node:util');
const {chromium} = require('playwright');
const {bundles, scenarios, plan} = require('./app.cjs');
const root = path.resolve(__dirname, '../..');
const digest = data => createHash('sha256').update(data).digest('hex');
const read = file => fs.readFileSync(path.join(__dirname, 'node_modules', file), 'utf8');

function program(framework, scenario) {
  const {html, steps} = plan(framework, scenario);
  const load = bundles[framework].map(file => ({
    name: 'load ' + file.split('/')[0], source: read(file) + '\n;void 0;',
  }));
  return {html, steps: [...load, ...steps]};
}

async function reference(browser, {html, steps}) {
  const page = await browser.newPage({offline: true, serviceWorkers: 'block'});
  const errors = [];
  const observations = {};
  try {
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/*', route => route.abort());
    await page.setContent(html);
    for (const step of steps) {
      const value = await page.evaluate(step.source);
      if (step.expected) {
        observations[step.name] = value;
        assert.deepEqual(value, step.expected, step.name);
      } else {
        await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 0)));
      }
      assert.deepEqual(errors, [], step.name);
    }
    return observations;
  } finally {
    await page.close();
  }
}

function certus(input) {
  return JSON.parse(execFileSync('python3', [path.join(__dirname, 'run.py')], {
    input: JSON.stringify(input), encoding: 'utf8', timeout: 30000,
  }));
}

function score(expected, actual) {
  return !actual.failed_at && isDeepStrictEqual(actual.observations, expected);
}

async function run() {
  const browser = await chromium.launch();
  try {
    const report = {
      utc: new Date().toISOString(), node: process.version, chromium: browser.version(),
      playwright: require('playwright/package.json').version,
      versions: require('./package.json').dependencies,
      bundles: Object.fromEntries(Object.values(bundles).flat().map(file => [file, digest(read(file))])),
      runtime: Object.fromEntries(['bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js',
        'js/dom.js', 'transport/javascript.py', 'bench/frameworks/app.cjs', 'bench/frameworks/run.py',
        'bench/frameworks/run.cjs'].map(file => [file, digest(fs.readFileSync(path.join(root, file)))])),
      cases: [],
    };
    for (const framework of Object.keys(bundles)) {
      for (const scenario of scenarios) {
        const input = program(framework, scenario);
        const expected = await reference(browser, input);
        const actual = certus(input);
        const match = score(expected, actual);
        report.cases.push({framework, scenario, expected, actual, match});
        console.log(framework, scenario, match ? 'pass' : [actual.failed_at, actual.error].join(' '));
      }
    }
    const out = path.join(root, '.work/framework-results.json');
    fs.mkdirSync(path.dirname(out), {recursive: true});
    fs.writeFileSync(out, JSON.stringify(report, null, 2) + '\n');
    console.log('Matched', report.cases.filter(r => r.match).length, 'of', report.cases.length);
    console.log('Wrote', out);
  } finally {
    await browser.close();
  }
}

module.exports = {reference, program, certus, score};
if (require.main === module) run().catch(error => { console.error(error); process.exitCode = 1; });
