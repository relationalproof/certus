const {test} = require('node:test');
const assert = require('node:assert/strict');
const {validateFiles} = require('./hybrid-cache-report.cjs');
const {memory} = require('./local-cache-report.cjs');

test('memory counts each hybrid backing file once even with many holders', () => {
  const cache = {pageSize: 4096, sealedBytes: 20480};
  const t = {width: 2, mode: 'hybrid', pssKiB: {dispatcher: 10, python: 20, children: 40},
    cache, lanes: [cache, cache], descriptors: 12, objectSizes: [11, 12, 4096, 4097]};
  validateFiles(t, t.objectSizes);
  assert.deepEqual(memory(t), {pss: 71680, sealed: 20480, total: 92160});
  for (const change of [
    {descriptors: 4}, {objectSizes: [...t.objectSizes, 4097]},
    {cache: {...cache, sealedBytes: 40960}},
  ]) assert.throws(() => validateFiles({...t, ...change}, t.objectSizes), assert.AssertionError);
});
