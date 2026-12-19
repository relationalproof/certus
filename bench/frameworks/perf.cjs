// One Node driver, one live engine type at a time. All durations use its monotonic clock.
const assert = require('node:assert/strict');
const {spawn, execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const {once} = require('node:events');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');
const {bundles} = require('./app.cjs');
const {program} = require('./run.cjs');
const {listPlan} = require('./list.cjs');
const root = path.resolve(__dirname, '../..');
const sizes = [2, 8, 16, 24, 32, 64];
const frameworks = Object.keys(bundles);
const engines = ['certus', 'chromium'];
const iterations = 10;
const clock = process.hrtime.bigint;

async function certusPage(html, binary) {
  return pythonPage(html, 'worker.py', binary ? [binary] : []);
}

function pythonClient(adapter, args) {
  const proc = spawn('python3', [path.join(__dirname, adapter), ...args], {stdio: ['pipe', 'pipe', 'inherit']});
  const exit = once(proc, 'exit');
  const lines = createInterface({input: proc.stdout})[Symbol.asyncIterator]();
  async function request(message) {
    proc.stdin.write(JSON.stringify(message) + '\n');
    const line = await lines.next();
    if (line.done) throw new Error('Certus stopped before replying');
    const reply = JSON.parse(line.value);
    if (reply.error) throw new Error(reply.error);
    return reply.value;
  }
  async function close() {
    proc.stdin.end();
    assert.deepEqual(await exit, [0, null]);
  }
  return {request, close};
}

async function pythonPage(html, adapter, args) {
  const {request, close} = pythonClient(adapter, args);
  try {
    await request({action: 'load', html});
    return {evaluate: source => request({action: 'evaluate', source}), close};
  } catch (err) {
    await close();
    throw err;
  }
}

async function browserPage(html, sharedBrowser) {
  const browser = sharedBrowser ?? await chromium.launch();
  let page;
  // browser.newPage owns a fresh context. Closing the page closes it too.
  const dispose = () => sharedBrowser ? page?.close() : browser.close();
  try {
    page = await browser.newPage({offline: true, serviceWorkers: 'block'});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.setContent(html);
    return {
      version: browser.version(),
      evaluate: async source => {
        const value = await page.evaluate(source);
        assert.deepEqual(errors.splice(0), []);
        return value;
      },
      close: async () => {
        await dispose();
        assert.deepEqual(errors.splice(0), []);
      },
    };
  } catch (err) {
    await dispose();
    throw err;
  }
}

// Include children created by non-main threads. A missing process or unreadable
// accounting file invalidates the run rather than silently losing its memory.
function children(pid) {
  const dir = '/proc/' + pid + '/task';
  for (let attempt = 0; ; attempt++) {
    try {
      return fs.readdirSync(dir).flatMap(tid =>
        fs.readFileSync(dir + '/' + tid + '/children', 'utf8').split(/\s+/).filter(Boolean));
    } catch (err) {
      // A thread can exit between listing the tasks and reading its children.
      if (err.code !== 'ENOENT' || attempt >= 2) throw err;
    }
  }
}
function memory(roots = 1) {
  const pids = children(process.pid);
  assert.equal(pids.length, roots, 'unexpected number of engine process trees');
  let pssKiB = 0;
  for (const pid of pids) {
    const data = fs.readFileSync('/proc/' + pid + '/smaps_rollup', 'utf8');
    pssKiB += Number(data.match(/^Pss:\s+(\d+) kB$/m)[1]);
    pids.push(...children(pid));
  }
  assert.equal(new Set(pids).size, pids.length);
  return {processes: pids.length, pssKiB};
}

async function timed(evaluate, source) {
  const start = clock();
  const value = await evaluate(source);
  return {ns: Number(clock() - start), value};
}

async function measureList(evaluate, framework, size) {
  const plan = listPlan(framework, size);
  await evaluate(plan.setup);
  const ns = {};
  for (const op of plan.operations) {
    let result;
    try {
      result = await timed(evaluate, op.source);
    } catch (err) {
      if (err.message !== 'DOM call limit exceeded (JS context reset)') throw err;
      return {size, ns, blocked: op.name, error: err.message};
    }
    assert.deepEqual(await evaluate(plan.inspect), op.expected, framework + ' ' + size + ' ' + op.name);
    ns[op.name] = result.ns;
  }
  await evaluate(plan.close);
  return {size, ns};
}

async function trial(engine, framework) {
  const {html, steps} = program(framework, 'event');
  const mount = steps.findIndex(step => step.name === 'mount');
  const loads = steps.slice(0, mount);
  const [render, initial, click, updated] = steps.slice(mount);
  const ns = {};
  assert.equal(children(process.pid).length, 0);
  const start = clock();
  const page = await (engine === 'certus' ? certusPage(html) : browserPage(html));
  const {evaluate} = page;
  try {
    assert.equal(await evaluate('1'), 1);
    ns.start = Number(clock() - start);
    const ready = memory();
    const load = clock();
    for (const step of loads) await evaluate(step.source);
    ns.load = Number(clock() - load);
    ns.mount = (await timed(evaluate, render.source)).ns;
    assert.deepEqual(await evaluate(initial.source), initial.expected);
    const mounted = memory();
    ns.firstClick = (await timed(evaluate, click.source)).ns;
    assert.deepEqual(await evaluate(updated.source), updated.expected);
    ns.clicks = [];
    ns.noops = [];
    for (let i = 0; i < iterations; i++) {
      const noop = await timed(evaluate, '1');
      assert.equal(noop.value, 1);
      ns.noops.push(noop.ns);
      ns.clicks.push((await timed(evaluate, click.source)).ns);
      assert.deepEqual(await evaluate(updated.source), {...updated.expected, button: 'Count ' + (i + 2)});
    }
    const lists = [];
    for (const size of sizes) {
      const row = await measureList(evaluate, framework, size);
      lists.push(row);
      if (row.blocked) break; // A failed transaction discards the QuickJS heap.
    }
    return {engine, framework, version: page.version, ns, ready, mounted, lists};
  } finally {
    await page.close();
  }
}

function order(round) {
  const result = [];
  for (let i = 0; i < frameworks.length; i++) {
    const framework = frameworks[(round + i) % frameworks.length];
    const pair = (round + frameworks.indexOf(framework)) % 2 ? [...engines].reverse() : engines;
    for (const engine of pair) result.push({framework, engine});
  }
  return result;
}

function metadata(rounds, extra = []) {
  const read = file => fs.readFileSync(path.join(root, file));
  const digest = file => createHash('sha256').update(read(file)).digest('hex');
  const command = (bin, ...args) => execFileSync(bin, args, {cwd: root, encoding: 'utf8'}).trim();
  const files = ['bazel-bin/parse/certus_html', 'bazel-bin/js/certus_js', 'js/dom.js',
    'transport/javascript.py', 'transport/session.py', ...['app.cjs', 'run.cjs', 'list.cjs',
    'perf.cjs', 'worker.py', 'package-lock.json', ...extra].map(f => 'bench/frameworks/' + f)];
  return {
    utc: new Date().toISOString(), commit: command('git', 'rev-parse', 'HEAD'),
    linux: os.release(), cpu: os.cpus()[0].model,
    affinity: fs.readFileSync('/proc/self/status', 'utf8').match(/^Cpus_allowed_list:\s*(.*)$/m)[1],
    node: process.version, python: command('python3', '--version'),
    playwright: require('playwright/package.json').version,
    versions: require('./package.json').dependencies,
    bundles: Object.fromEntries(Object.values(bundles).flat().map(f =>
      [f, digest('bench/frameworks/node_modules/' + f)])),
    runtime: Object.fromEntries(files.map(f => [f, digest(f)])),
    rounds, warmups: 1, iterations, sizes, trials: [],
  };
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const report = metadata(smoke ? 1 : 21);
  const dir = path.join(root, '.work');
  fs.mkdirSync(dir, {recursive: true});
  const out = path.join(dir, smoke ? 'framework-smoke.json' : 'framework-perf.json');
  for (let round = 0; round <= report.rounds; round++) {
    for (const {framework, engine} of order(round)) {
      const row = await trial(engine, framework);
      if (round) report.trials.push({round, ...row});
      const last = row.lists.at(-1);
      console.log(round, framework, engine, last.size, last.blocked || 'complete');
    }
  }
  fs.writeFileSync(out, JSON.stringify(report, null, 2) + '\n');
  console.log('Wrote', out);
}

module.exports = {browserPage, certusPage, pythonPage, pythonClient, metadata, timed, memory, measureList, order, sizes, iterations, frameworks, engines};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
