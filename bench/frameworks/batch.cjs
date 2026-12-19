// Whole CLI invocations. Include process startup, transfer, and teardown.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {metadata} = require('./perf.cjs');
const {save} = require('./execution.cjs');
const {tickets} = require('./concurrency.cjs');

const root = path.resolve(__dirname, '../..');
const widths = [4, 16, 32];
const jobs = 96;

function batch(input, count) {
  const sources = [...input.loads, input.setup,
    ...input.steps.flatMap(step => [step.source, step.inspect]), 'globalThis.jobNumber'];
  const commands = sources.map(source => ({action: 'evaluate', source}));
  return Array.from({length: count}, (_, i) => JSON.stringify({
    html: input.html,
    steps: [{action: 'evaluate', source: "('jobNumber' in globalThis) ? -1 : (globalThis.jobNumber = " + (i + 1) + ')'},
      ...commands],
  }) + '\n').join('');
}

function verify(input, count, output) {
  const replies = output.trimEnd().split('\n').map(line => JSON.parse(line));
  assert.equal(replies.length, count);
  replies.sort((a, b) => a.line - b.line);
  for (const [i, {line, results, error}] of replies.entries()) {
    assert.equal(line, i + 1);
    assert.equal(error, undefined);
    assert.equal(results.length, input.loads.length + 3 + input.steps.length * 2);
    assert.ok(results.every(r => r.budget === 0 && !r.promisePending));
    assert.equal(results[0].value, line);
    assert.equal(results.at(-1).value, line);
    for (const [j, step] of input.steps.entries()) {
      assert.deepEqual(results[input.loads.length + 3 + 2 * j].value, step.expected, step.name);
    }
  }
}

function run(input, count, payload, width) {
  const start = process.hrtime.bigint();
  const output = execFileSync(path.join(root, 'certus'), ['batch', '--js', '--workers', String(width)],
    {input: payload, maxBuffer: 16 * 1024 * 1024, timeout: 120000});
  const elapsed = Number(process.hrtime.bigint() - start);
  verify(input, count, output.toString('utf8'));
  return elapsed;
}

function main() {
  const input = plan(tickets);
  const payload = batch(input, jobs);
  const data = metadata(3, ['batch.cjs', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs', 'execution.cjs']);
  delete data.sizes;
  delete data.iterations;
  Object.assign(data, {warmups: 0, tickets, fixture: digest(input), jobs, bytes: Buffer.byteLength(payload)});
  for (const file of ['certus', 'transport/batch.py', 'transport/batch_worker.py']) {
    data.runtime[file] = createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex');
  }
  for (let round = 0; round < data.rounds; round++) {
    for (let i = 0; i < widths.length; i++) {
      const width = widths[(i + round) % widths.length];
      const load = os.loadavg()[0];
      const elapsed = run(input, jobs, payload, width);
      console.log(round, width, (jobs * 1e9 / elapsed).toFixed(2), 'jobs/s');
      data.trials.push({round, width, load, elapsed});
    }
  }
  save(data, 'batch', false);
}

module.exports = {batch, verify, run};
if (require.main === module) main();
