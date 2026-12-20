// Limit only the existing sibling queue in private benchmark bootstraps.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {createHash} = require('node:crypto');
const {metadata, pythonClient} = require('./perf.cjs');
const {plan} = require('./spa.cjs');
const {tickets} = require('./concurrency.cjs');
const {digest} = require('./spa-bench.cjs');
const {traceJob, expand} = require('./bridge.cjs');
const {trial, files} = require('./pool-profile.cjs');

const root = path.resolve(__dirname, '../..');
const variants = ['prior', '4', '8', '32'];
const rounds = 4, width = 16, minimum = 64, targetNs = 3e9;
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const keys = ['open', 'evaluate', 'finish', 'exchange', 'host', 'bridge', 'bridgeCpu',
  'service', 'page', 'jsCpu', 'jsWait', 'pythonCpu', 'pythonWait', 'pageCpu', 'pageWait', 'calls', 'edits'];

function cap(source, size) {
  const marker = 'edits.length === 33';
  assert.equal(source.split(marker).length, 2);
  return source.replace(marker, 'edits.length === ' + (size + 1));
}

function schedule(round) {
  const modes = round % 2 ? ['profile', 'control'] : ['control', 'profile'];
  // Balanced Latin square. Each variant has every other predecessor once.
  return modes.flatMap(mode => [0, 1, 3, 2].map(offset => ({
    mode, variant: variants[(offset + round) % variants.length],
  })));
}

function editSizes(turns, parent) {
  const sizes = {};
  for (const {requests} of turns) for (const [op, id, ...args] of requests) {
    if (id !== parent || !['append', 'remove', 'append-many', 'edit-many'].includes(op)) continue;
    const size = args.length - Number(op === 'edit-many');
    sizes[size] = (sizes[size] || 0) + 1;
  }
  return sizes;
}

function assignments(round, lanes) {
  return Array.from({length: lanes}, (_, i) => variants[(i + round) % variants.length]);
}

async function measure(input, file, parent, mode, lanes, ns, count) {
  let next = 0;
  const boot = () => Array.isArray(file) ? file[next++] : file;
  return trial(input, {width: lanes, mode}, ns, count, () =>
    mode === 'control' ? pythonClient('bridge_worker.py', [boot()]) :
      pythonClient('edit_profile.py', [boot(), String(parent)]));
}

async function main() {
  const smoke = process.argv.includes('--smoke');
  const mixed = process.argv.includes('--mixed');
  const input = plan(tickets);
  const sources = {prior: fs.readFileSync(process.argv[2], 'utf8')};
  const grouped = fs.readFileSync(process.argv[3], 'utf8');
  for (const size of variants.slice(1)) sources[size] = cap(grouped, Number(size));
  const data = metadata(smoke ? 1 : rounds, ['pool.cjs', 'pool_worker.py', 'pool_profile.py',
    'pool-profile.cjs', 'edit-profile.cjs', 'edit_profile.py', 'engine_worker.py',
    'bridge.cjs', 'bridge_worker.py', 'spa.cjs', 'spa-bench.cjs', 'concurrency.cjs']);
  delete data.iterations;
  delete data.sizes;
  for (const file of files) data.runtime[file] = hash(fs.readFileSync(path.join(root, file)));
  Object.assign(data, {tickets, fixture: digest(input), width: smoke ? (mixed ? 4 : 2) : width,
    minimum: smoke ? 3 : minimum, targetNs: smoke ? 1 : targetNs, keys, versionsDOM: {}});
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'certus-edits-'));
  const out = path.join(root, '.work', 'edit-' + (mixed ? 'mixed' : 'profile') + (smoke ? '-smoke' : '') + '.json');
  fs.mkdirSync(path.dirname(out), {recursive: true});
  try {
    const boots = {};
    let expected;
    for (const v of variants) {
      boots[v] = path.join(dir, v + '.js');
      fs.writeFileSync(boots[v], sources[v]);
      const {turns} = await traceJob(input, boots[v]);
      if (!expected) {
        expected = expand(turns);
        const edits = turns.flatMap(t => t.requests).filter(r => ['append', 'remove'].includes(r[0]));
        assert.equal(edits.length, 80);
        assert.equal(new Set(edits.map(r => r[1])).size, 1);
        data.parent = edits[0][1];
      }
      assert.deepEqual(expand(turns), expected);
      data.versionsDOM[v] = {sha256: hash(sources[v]), sizes: editSizes(turns, data.parent),
        calls: turns.flatMap(t => t.requests).length, effects: digest(expected)};
    }
    for (let round = 0; round < data.rounds; round++) for (const {mode, variant} of schedule(round)) {
      if (mixed && variant !== 'prior') continue;
      const group = mixed ? {variants: assignments(round, data.width)} : {variant};
      const files = mixed ? group.variants.map(v => boots[v]) : boots[variant];
      const run = await measure(input, files, data.parent, mode, data.width, data.targetNs, data.minimum);
      for (const lane of run.samples) if (lane.profiles) {
        lane.profiles = lane.profiles.map(p => keys.map(k => p[k]));
      }
      const jobs = run.samples.flatMap(s => s.durations).length;
      console.log(round, mode, mixed ? 'mixed' : variant, jobs, (jobs * 1e9 / run.elapsed).toFixed(2));
      data.trials.push({round, mode, ...group, ...run});
      fs.writeFileSync(out, JSON.stringify(data) + '\n');
    }
  } finally {
    fs.rmSync(dir, {recursive: true, force: true});
  }
}

module.exports = {assignments, variants, keys, rounds, width, minimum, targetNs, measure, editSizes, cap, schedule};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
