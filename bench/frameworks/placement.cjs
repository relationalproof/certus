// Inspect the pinned production bundle in memory only. Count traversals in
// separate sessions so the inner loop stays untouched during CPU profiling.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {program} = require('./run.cjs');
const {certusPage} = require('./perf.cjs');
const {verify} = require('./scale.cjs');
const {plan} = require('./rotation.cjs');
const {listPlan} = require('./list.cjs');
const {reportBase, save, sizes} = require('./execution.cjs');

const digest = '35f4f974f4b2bcd44da73963347f8952e341f83909e4498227d4e26b98f66f0d';
const cases = ['front', 'back', 'insert'];

function instrument(source, mode) {
  const suffix = '\n;void 0;';
  assert.ok(source.endsWith(suffix));
  assert.equal(createHash('sha256').update(source.slice(0, -suffix.length)).digest('hex'), digest);
  if (mode === 'control') return source;
  const entry = 'function Ci(a){';
  const exit = '}function Mf(';
  const start = source.indexOf(entry) + entry.length;
  const end = source.indexOf(exit, start);
  assert.ok(start >= entry.length && end > start);
  let body = source.slice(start, end);
  if (mode === 'count') {
    const step = 'a.sibling.return=a.return;';
    assert.equal(body.split(step).length, 2);
    body = body.replace(step, 'placement.visits++;' + step);
    body = 'placement.calls++; __readBridge(); try {' + body +
      '} finally {placement.requests+=__readBridge().calls;}';
  } else {
    assert.equal(mode, 'timed');
    body = 'var placementStart=__cpuNs();try {' + body +
      '} finally {placement.ns+=__cpuNs()-placementStart;placement.calls++;}';
  }
  return source.slice(0, start) + body + source.slice(end);
}

async function trial(size, edit, mode) {
  const {html, steps} = program('react', 'event');
  const {evaluate, close} = await certusPage(html, '--pure');
  try {
    await evaluate('globalThis.placement={calls:0,visits:0,requests:0,ns:0};void 0');
    for (const step of steps.filter(s => s.name.startsWith('load '))) {
      await evaluate(step.name === 'load react-dom' ? instrument(step.source, mode) : step.source);
    }
    const list = edit === 'insert' ? listPlan('react', size) : plan(size, edit);
    const [mount, update] = list.operations;
    await evaluate(list.setup);
    await evaluate(mount.source);
    await verify(evaluate, mount.expected);
    await evaluate('placement={calls:0,visits:0,requests:0,ns:0}; __readBridge()');
    const cpu = await evaluate('const start=__cpuNs();' + update.source + ';__cpuNs()-start');
    const measured = await evaluate('placement');
    const bridge = await evaluate('__readBridge().calls');
    await verify(evaluate, update.expected);
    if (mode === 'count') {
      const {calls, visits, requests} = measured;
      return {calls, visits, requests};
    }
    assert.ok(Number.isSafeInteger(cpu) && cpu > 0);
    if (mode === 'control') return {cpu, bridge};
    return {cpu, bridge, calls: measured.calls, search: measured.ns};
  } finally {
    await close();
  }
}

function schedule(round) {
  const rows = [];
  for (let i = 0; i < sizes.length; i++) {
    const size = sizes[(i + round) % sizes.length];
    for (let j = 0; j < cases.length; j++) {
      const edit = cases[(round + i + j) % cases.length];
      const flip = (round + sizes.indexOf(size) + cases.indexOf(edit)) % 2;
      for (const mode of flip ? ['timed', 'control'] : ['control', 'timed']) rows.push({size, edit, mode});
    }
  }
  return rows;
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = reportBase(smoke, ['placement.cjs', 'execution.cjs', 'execution_worker.py', 'rotation.cjs', 'scale.cjs']);
  data.counts = [];
  for (const size of sizes) for (const edit of cases) {
    const counts = await trial(size, edit, 'count');
    data.counts.push({size, edit, ...counts});
    console.log(size, edit, counts);
  }
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const sample = await trial(item.size, item.edit, item.mode);
      if (round) data.trials.push({round, ...item, ...sample});
    }
    console.log('Round', round);
  }
  save(data, 'placement', smoke);
}

module.exports = {cases, instrument, trial, schedule};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
