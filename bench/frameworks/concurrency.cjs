const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const os = require('node:os');
const {certusPage, browserPage, memory, metadata} = require('./perf.cjs');
const {plan} = require('./spa.cjs');
const {digest} = require('./spa-bench.cjs');
const {save} = require('./execution.cjs');
const {burst} = require('./burst.cjs');

const widths = [1, 4, 8, 16, 32];
const engines = ['quickjs', 'chromium'];
const tickets = 4800;

function schedule(round) {
  return widths.flatMap((_, i) => {
    const index = (round + i) % widths.length;
    const order = (round + index) % 2 ? [...engines].reverse() : engines;
    return order.map(engine => ({width: widths[index], engine}));
  });
}

async function trial(input, {engine, width}) {
  assert.ok(engines.includes(engine));
  const shared = engine === 'chromium';
  return burst(input, width, async () => {
    if (!shared) return {open: () => certusPage(input.html)};
    const browser = await chromium.launch();
    return {
      version: browser.version(),
      open: () => browserPage(input.html, browser),
      close: () => browser.close(),
    };
  }, () => memory(shared ? 1 : width));
}

async function main() {
  const smoke = process.argv[2] === '--smoke';
  const input = plan(tickets);
  const data = metadata(smoke ? 1 : 21, ['concurrency.cjs', 'burst.cjs', 'spa.cjs', 'spa-bench.cjs', 'execution.cjs']);
  delete data.iterations;
  delete data.sizes;
  Object.assign(data, {widths, tickets, fixture: digest(input), cpus: os.availableParallelism()});
  for (let round = 0; round <= data.rounds; round++) {
    for (const item of schedule(round)) {
      const load = os.loadavg()[0];
      const result = await trial(input, item);
      const failed = result.sessions.filter(t => t.failure).length;
      if (round) data.trials.push({round, ...item, load, ...result});
      console.log(round, item.engine, item.width, failed, 'failed', result.tree?.pssKiB, 'KiB');
    }
  }
  save(data, 'concurrency', smoke);
}

module.exports = {trial, schedule, widths, engines, tickets};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
