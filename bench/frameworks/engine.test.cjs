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

test('V8 rejects Promise results and resets after the host request limit', async () => {
  const {evaluate, close} = await page('<main>ok</main>');
  try {
    await assert.rejects(evaluate('Promise.resolve(1)'), /unsupported Promise result.*reset/);
    await assert.rejects(evaluate(`document.querySelector('main').textContent='changed';
      for(let i=0;i<129;i++) document.querySelector('#missing'+i)`), /DOM call limit exceeded.*reset/);
    assert.equal(await evaluate("document.querySelector('main').textContent"), 'ok');
  } finally {
    await close();
  }
});

test('paired workers preserve writes, request counts, and retained keys through both workloads', async () => {
  const {trial, effects, cycles} = require('./engines.cjs');
  for (const edit of ['list', 'rotate']) {
    const options = {size: 64, edit};
    const quick = await trial({...options, engine: 'quickjs'});
    const v8 = await trial({...options, engine: 'v8'});
    assert.deepEqual(effects(quick), effects(v8));
    for (const samples of [quick, v8]) {
      assert.equal(samples.start.calls, 0);
      assert.ok(samples.start.pssKiB > 0 && samples.mount.pssKiB > 0);
      if (edit === 'list') {
        assert.equal(samples.insert.writes, 64);
        assert.equal(samples.remove.writes, 1);
      } else {
        for (let i = 1; i <= cycles; i++) {
          assert.equal(samples['front' + i].writes, 63);
          assert.equal(samples['back' + i].writes, 1);
        }
      }
    }
  }
});

test('CPU probes can start after normal evaluation and resume on a new worker', async () => {
  const {evaluate, close} = await page('<main></main>', 'quickjs');
  try {
    for (let attempt = 0; attempt < 2; attempt++) {
      await evaluate("const box = document.querySelector('main')");
      const sample = await evaluate({measure: "box.textContent='ok'; void 0", memory: false});
      assert.ok(sample.cpu > 0 && sample.ns > 0);
      assert.equal(sample.writes, 1);
      await assert.rejects(evaluate("throw Error('reset')"), /context reset/);
    }
  } finally {
    await close();
  }
});
