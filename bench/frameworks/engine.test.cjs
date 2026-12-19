const assert = require('node:assert/strict');
const {test} = require('node:test');
const {pythonPage, frameworks} = require('./perf.cjs');
const {program} = require('./run.cjs');
const {scenarios} = require('./app.cjs');

function page(html, name = 'v8') {
  return pythonPage(html, 'engine_worker.py', [name, process.execPath]);
}

for (const framework of frameworks) {
  test(framework + ' handles offline rendering, events, lists, and hydration on V8', async () => {
    for (const scenario of scenarios) {
      const {html, steps} = program(framework, scenario);
      const {evaluate, close} = await page(html);
      try {
        for (const step of steps) {
          const value = await evaluate(step.source);
          if (step.expected) assert.deepEqual(value, step.expected, scenario + ' ' + step.name);
        }
      } finally {
        await close();
      }
    }
  });
}

for (const engine of ['quickjs', 'v8']) {
  test(engine + ' flushes serialized writes and rolls back a failed transaction', async () => {
    const {evaluate, close} = await page('<main>initial</main>', engine);
    try {
      assert.deepEqual(await evaluate("['process','require','__certus'].map(k=>typeof globalThis[k])"),
        ['undefined', 'undefined', 'undefined']);
      assert.deepEqual(await evaluate(`const box = document.querySelector('main');
        ({get label() { const b = document.createElement('b'); b.textContent='東京';
          box.appendChild(b); return 'ok'; }})`), {label: 'ok'});
      assert.equal(await evaluate("document.querySelector('main > b').textContent"), '東京');
      await assert.rejects(evaluate("box.textContent='changed'; throw Error('rollback')"), /rollback.*reset/);
      assert.deepEqual(await evaluate("[typeof box,document.querySelector('main').textContent]"),
        ['undefined', 'initial東京']);
      await assert.rejects(evaluate("'a'.repeat(65535)"), /exceeds 64 KiB/);
    } finally {
      await close();
    }
  });
}
