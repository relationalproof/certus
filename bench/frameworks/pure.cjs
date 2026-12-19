// Run this exact closure in both engines. No DOM, framework or host call
// participates in a timed loop. The two searches implement the same model.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {execFileSync} = require('node:child_process');
const {certusPage} = require('./perf.cjs');
const {sizes, reportBase, save} = require('./execution.cjs');

function prepare(size, clock) {
  const keys = Array.from({length: size}, (_, i) => String(i));
  const labels = [keys.at(-1), 'new', ...keys.slice(0, -1)];
  const create = () => labels.map(key => ({type: 'li', key, props: {children: key}}));
  const nodes = create();
  function match() {
    const prior = new Map();
    for (let i = 0; i < keys.length; i++) prior.set(keys[i], i);
    let high = -1;
    return nodes.map(node => {
      const index = prior.get(node.key);
      const move = index === undefined || index < high;
      if (!move) high = index;
      return {index, move};
    });
  }
  const changes = match();
  // For each placement, locate the next sibling that will stay put.
  const forward = () => {
    const result = [];
    for (let i = 0; i < changes.length; i++) {
      if (!changes[i].move) continue;
      let next = i + 1;
      while (next < changes.length && changes[next].move) next++;
      result.push(next);
    }
    return result;
  };
  const backward = () => {
    const result = [];
    let next = changes.length;
    for (let i = changes.length - 1; i >= 0; i--) {
      if (changes[i].move) result.push(next);
      else next = i;
    }
    return result.reverse();
  };
  const tasks = {create, match, forward, backward};
  function valid(name, out) {
    if (name === 'create') return out.length === labels.length && out.every((node, i) =>
      node.type === 'li' && node.key === labels[i] && node.props.children === labels[i]);
    if (name === 'match') return out.length === labels.length && out.every((entry, i) =>
      entry.index === (i === 0 ? size - 1 : i === 1 ? undefined : i - 2) && entry.move === (i !== 0));
    return out.length === size && out.every(index => index === size + 1);
  }
  globalThis.measurePure = (name, count) => {
    const task = tasks[name];
    if (!valid(name, task())) throw Error('invalid warm-up');
    let out, length = 0;
    const start = clock();
    for (let i = 0; i < count; i++) {
      out = task();
      length += out.length;
    }
    const ns = clock() - start;
    if (!valid(name, out) || length !== count * out.length) throw Error('invalid result');
    return ns;
  };
}

const loops = {create: 32, match: 32, forward: 3, backward: 32};

let v8Clock;
function threadClock() {
  if (v8Clock) return v8Clock;
  const include = [path.resolve(process.execPath, '../../include/node'), '/usr/include/node']
    .find(dir => fs.existsSync(path.join(dir, 'node_api.h')));
  if (!include) throw Error('Install the Node.js development headers');
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'certus-clock-'));
  try {
    const file = path.join(temp, 'clock.node');
    execFileSync('cc', ['-O2', '-Wall', '-fPIC', '-shared', '-I', include,
      path.join(__dirname, 'thread-clock.c'), '-o', file]);
    v8Clock = require(file);
    return v8Clock;
  } finally {
    fs.rmSync(temp, {recursive: true, force: true});
  }
}

async function pureTrial(engine, size) {
  const quick = engine === 'quickjs';
  const context = quick ? null : vm.createContext({__cpuNs: threadClock()});
  const page = quick ? await certusPage('<main></main>', '--pure') : null;
  const evaluate = quick ? page.evaluate : source => vm.runInContext(source, context);
  try {
    await evaluate('(' + prepare.toString() + ')(' + size + ', __cpuNs)');
    if (quick) await evaluate('__readBridge()');
    const ns = {};
    for (const [name, count] of Object.entries(loops)) {
      ns[name] = await evaluate('measurePure("' + name + '",' + count + ')');
      assert.ok(Number.isSafeInteger(ns[name]) && ns[name] > 0);
    }
    if (quick) assert.equal(await evaluate('__readBridge().calls'), 0);
    return ns;
  } finally {
    if (page) await page.close();
  }
}

function schedule(round) {
  return sizes.flatMap((_, i) => {
    const size = sizes[(round + i) % sizes.length];
    const pair = (round + sizes.indexOf(size)) % 2 ? ['quickjs', 'v8'] : ['v8', 'quickjs'];
    return pair.map(engine => ({size, engine}));
  });
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const data = reportBase(smoke, ['pure.cjs', 'execution.cjs', 'execution_worker.py', 'thread-clock.c']);
  data.v8 = process.versions.v8;
  data.clock = 'CLOCK_THREAD_CPUTIME_ID';
  data.loops = loops;
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const ns = await pureTrial(item.engine, item.size);
      if (round) data.trials.push({round, ...item, ns});
    }
    console.log('Round', round);
  }
  save(data, 'pure', smoke);
}

module.exports = {loops, pureTrial, schedule};
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
