// Linux-only follow-up for the largest list, with both scripts on one CPU.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {metadata} = require('./perf.cjs');
const {trial, schedule} = require('./scale.cjs');

function order(round) {
  return schedule(round).filter(t => t.size === 1024 && t.engine !== 'chromium');
}

async function main() {
  const before = process.argv[2];
  if (!before) throw Error('Supply the old DOM script');
  const smoke = process.argv[3] === '--smoke';
  const data = metadata(smoke ? 1 : 21, ['scale.cjs', 'cache-cpu.cjs']);
  assert.match(data.affinity, /^\d+$/, 'Run with taskset -c <one CPU>');
  data.before = createHash('sha256').update(fs.readFileSync(before)).digest('hex');
  assert.notEqual(data.before, data.runtime['js/dom.js']);
  data.sizes = [1024];
  delete data.iterations;
  const dir = path.resolve(__dirname, '../../.work');
  fs.mkdirSync(dir, {recursive: true});
  const log = path.join(dir, 'worker-cpu-' + process.pid + '.json');
  process.env.CERTUS_BENCH_CPU_LOG = log;
  try {
    for (let round = 0; round <= data.rounds; round++) {
      for (const {engine, framework, size} of order(round)) {
        const row = await trial(engine, framework, size, '--dom=' + before);
        assert.equal(row.blocked, undefined);
        const samples = JSON.parse(fs.readFileSync(log, 'utf8'));
        fs.unlinkSync(log);
        const cpu = {};
        for (const op of ['mount', 'insert', 'remove']) {
          cpu[op] = samples['listBench.' + op + '()'];
          assert.ok(Number.isSafeInteger(cpu[op]) && cpu[op] > 0);
        }
        if (round) data.trials.push({round, ...row, cpu});
      }
      console.log('Round', round);
    }
  } finally {
    fs.rmSync(log, {force: true});
  }
  const name = smoke ? 'cache-cpu-smoke.json' : 'cache-cpu.json';
  fs.writeFileSync(path.join(dir, name), JSON.stringify(data, null, 2) + '\n');
}

module.exports = {order};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
