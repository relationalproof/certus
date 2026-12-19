// Count slot rewrites in a private bootstrap. Never time the counting copy.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {certusPage} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const {verify} = require('./scale.cjs');
const current = path.resolve(__dirname, '../../js/dom.js');

async function trace(file = current, size = 1024) {
  const source = fs.readFileSync(file, 'utf8');
  const loop = 'for (let i = 0; i < siblings.length; i++) siblings[i].#slot = i;';
  assert.equal(source.split(loop).length, 2, 'sibling index loop changed');
  const instrumented = source.replace(loop, `
    globalThis.indexStats.rebuilds++;
    globalThis.indexStats.slots += siblings.length;
    if (siblings[siblings.length - 1] === this) globalThis.indexStats.tail++;
    ${loop}`);
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'certus-slots-'));
  const boot = path.join(folder, 'dom.js');
  const {html, steps} = program('preact', 'event');
  const stats = {sha256: createHash('sha256').update(source).digest('hex'), size};
  try {
    fs.writeFileSync(boot, instrumented);
    const {evaluate, close} = await certusPage(html, '--dom=' + boot);
    try {
      const reset = 'globalThis.indexStats={rebuilds:0, slots:0, tail:0};void 0';
      await evaluate(reset);
      for (const step of steps.filter(s => s.name.startsWith('load '))) await evaluate(step.source);
      const list = listPlan('preact', size);
      await evaluate(list.setup);
      for (const op of list.operations) {
        await evaluate(reset);
        await evaluate(op.source);
        stats[op.name] = await evaluate('indexStats');
        await verify(evaluate, op.expected);
      }
    } finally {
      await close();
    }
  } finally {
    fs.rmSync(folder, {recursive: true, force: true});
  }
  return stats;
}

module.exports = {trace};
if (require.main === module) {
  (async () => {
    const first = await trace(process.argv[2]);
    const final = await trace();
    assert.notEqual(first.sha256, final.sha256);
    console.log(JSON.stringify({first, final}, null, 2));
  })().catch(error => { console.error(error); process.exitCode = 1; });
}
