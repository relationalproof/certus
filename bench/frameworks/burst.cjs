// Keep every successful page alive through a single process-tree snapshot.
// A startup failure counts as an arrival so it cannot strand healthy peers.
const assert = require('node:assert/strict');
const {replay} = require('./spa.cjs');

function cause(error) {
  if (error.code === 'ERR_ASSERTION') return 'mismatch';
  if (/timeout|timed out/i.test(error.message)) return 'timeout';
  if (/limit exceeded/i.test(error.message)) return 'limit';
  return 'runtime';
}

async function burst(input, width, initialize, sample) {
  assert.ok(Number.isSafeInteger(width) && width > 0);
  const pages = [];
  const sessions = Array.from({length: width}, () => ({}));
  const start = process.hrtime.bigint();
  const elapsed = () => Number(process.hrtime.bigint() - start);
  let host, released, release, arrived = 0;
  const gate = new Promise(resolve => { release = resolve; });
  function arrive() {
    if (++arrived === width) {
      released = elapsed();
      release();
    }
  }

  async function job(row, index) {
    let stage = 'open';
    try {
      const page = await host.open(index);
      pages[index] = page;
      assert.equal(await page.evaluate('1'), 1);
      await replay(input, page.evaluate, async (name, source) => {
        stage = name;
        // replay has already verified the hydrated DOM at this point.
        if (name === 'search') {
          row.ready = elapsed();
          arrive();
          await gate;
        }
        await page.evaluate(source);
      });
    } catch (error) {
      row.failure = {stage, cause: cause(error)};
    } finally {
      row.done = elapsed();
      if (row.ready === undefined) arrive();
    }
  }

  try {
    try {
      host = await initialize();
    } catch (error) {
      const done = elapsed();
      for (const row of sessions) {
        row.done = done;
        row.failure = {stage: 'launch', cause: cause(error)};
      }
      return {sessions, released: done, tree: null};
    }
    await Promise.all(sessions.map(job));
    assert.equal(arrived, width);
    const tree = sessions.some(t => t.failure) ? null : sample();
    return {sessions, released, tree, chromium: host.version};
  } finally {
    // Fail the experiment on a cleanup error rather than pollute later waves.
    const closed = await Promise.allSettled(pages.map(page => page.close()));
    if (host?.close) await host.close();
    const failed = closed.find(item => item.status === 'rejected');
    if (failed) throw failed.reason;
  }
}

module.exports = {burst};
