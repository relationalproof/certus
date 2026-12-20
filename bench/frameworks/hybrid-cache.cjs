const {widths} = require('./local-cache.cjs');
const {counts, collect} = require('./cache-throughput.cjs');

const modes = ['source', 'memfd', 'local', 'hybrid'];
const rounds = modes.length;

function* schedule(smoke = false) {
  const sizes = smoke ? [8, 32] : counts;
  const lanes = smoke ? [2] : widths;
  for (let round = 0; round < (smoke ? 1 : rounds); round++) {
    for (const i of sizes.keys()) {
      const count = sizes[(round + i) % sizes.length];
      for (const width of (round + i) % 2 ? [...lanes].reverse() : lanes) {
        // Williams design. Each mode follows each other mode once per size and width.
        const offset = round + sizes.indexOf(count) + lanes.indexOf(width);
        for (const n of [0, 1, 3, 2]) {
          yield {round, count, width, mode: modes[(offset + n) % rounds], kind: 'sustained'};
        }
      }
    }
  }
  for (const width of lanes) for (const mode of modes) {
    yield {round: 0, count: width, width, mode, kind: 'memory'};
  }
}

module.exports = {schedule, modes, rounds};
if (require.main === module) collect('hybrid-cache', rounds, schedule, ['hybrid-cache.cjs']);
