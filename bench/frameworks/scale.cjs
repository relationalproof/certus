// A fresh page per size lets later sizes run even after a QuickJS reset.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {browserPage, certusPage, frameworks, metadata, timed} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const sizes = [64, 128, 256, 512, 1024];

// Keep validation outside the timed render. Read labels in groups of 64 so
// the observer never consumes the render's request budget.
async function verify(evaluate, expected) {
  const count = await evaluate(`globalThis.scaleRows = Array.from(
    document.querySelectorAll('#list-bench > ul > li'));
    globalThis.scaleRefs ??= new Map();
    scaleRows.length`);
  assert.equal(count, expected.labels.length);
  for (let start = 0; start < count; start += 64) {
    const values = await evaluate(`scaleRows.slice(${start}, ${start + 64}).map(node => {
      const label = node.textContent;
      const same = !scaleRefs.has(label) || scaleRefs.get(label) === node;
      scaleRefs.set(label, node);
      return [label, same];
    })`);
    assert.deepEqual(values, expected.labels.slice(start, start + 64).map(label => [label, true]));
  }
}

async function measure(evaluate, plan) {
  await evaluate(plan.setup);
  const ns = {};
  for (const op of plan.operations) {
    let result;
    try {
      result = await timed(evaluate, op.source);
    } catch (error) {
      if (error.message !== 'DOM call limit exceeded (JS context reset)') throw error;
      return {ns, blocked: op.name, error: error.message};
    }
    await verify(evaluate, op.expected);
    ns[op.name] = result.ns;
  }
  return {ns};
}

async function trial(engine, framework, size, before) {
  const {html, steps} = program(framework, 'event');
  const page = engine === 'chromium' ? await browserPage(html) :
    await certusPage(html, engine === 'before' ? before : undefined);
  try {
    for (const step of steps) {
      if (step.name.startsWith('load ')) await page.evaluate(step.source);
    }
    const result = await measure(page.evaluate, listPlan(framework, size));
    if (engine === 'chromium') assert.ok(!result.blocked);
    return {engine, framework, size, version: page.version, ...result};
  } finally {
    await page.close();
  }
}

function schedule(round) {
  const rows = [];
  for (let i = 0; i < sizes.length; i++) {
    const size = sizes[(i + round) % sizes.length];
    for (let j = 0; j < frameworks.length; j++) {
      const framework = frameworks[(j + round) % frameworks.length];
      const pair = (round + frameworks.indexOf(framework) + sizes.indexOf(size)) % 2 ? ['after', 'before'] : ['before', 'after'];
      for (const engine of [...pair, 'chromium']) rows.push({engine, framework, size});
    }
  }
  return rows;
}

async function main() {
  const before = process.argv[2];
  if (!before) throw Error('Supply the path to the baseline certus_html executable');
  const smoke = process.argv[3] === '--smoke';
  const report = metadata(smoke ? 1 : 21, ['scale.cjs']);
  report.sizes = sizes;
  delete report.iterations;
  report.before = createHash('sha256').update(fs.readFileSync(before)).digest('hex');
  assert.notEqual(report.before, report.runtime['bazel-bin/parse/certus_html']);
  for (let round = 0; round <= report.rounds; round++) {
    const counts = {};
    for (const {engine, framework, size} of schedule(round)) {
      const row = await trial(engine, framework, size, before);
      if (round) report.trials.push({round, ...row});
      if (row.blocked) counts[engine] = (counts[engine] || 0) + 1;
    }
    console.log(round, 'blocked', counts);
  }
  const dest = path.resolve(__dirname, '../../.work', smoke ? 'scale-smoke.json' : 'scale.json');
  fs.mkdirSync(path.dirname(dest), {recursive: true});
  fs.writeFileSync(dest, JSON.stringify(report, null, 2) + '\n');
  console.log('Wrote', dest);
}

module.exports = {verify, measure, trial, schedule, sizes};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
