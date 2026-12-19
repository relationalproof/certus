// Reuse the CLI demos. Only --network adds a live PyPI request.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { Client } = require('@modelcontextprotocol/sdk/client/index.js');
const { StdioClientTransport } = require('@modelcontextprotocol/sdk/client/stdio.js');

async function demo() {
  const network = process.argv.includes('--network');
  const client = new Client({ name: 'certus-js', version: '0.1.0' });
  const transport = new StdioClientTransport({
    command: path.resolve(__dirname, '../certus'),
    args: ['mcp', '--session', '--js', ...(network ? ['--js-network'] : [])]
  });
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    const tool = tools.find(item => item.name === 'certus_session');
    assert.ok(tool.inputSchema.properties.action.enum.includes('runScripts'));
    assert.ok(tool.inputSchema.properties.action.enum.includes('tick'));
    async function play(file) {
      const requests = fs.readFileSync(path.join(__dirname, file), 'utf8').trim().split('\n');
      const results = [];
      let ref;
      for (const request of requests) {
        const args = JSON.parse(request);
        if (args.action === 'click') Object.assign(args, ref);
        const reply = await client.callTool({ name: tool.name, arguments: args });
        if (args.action === 'query') {
          const { epoch, ids } = reply.structuredContent;
          ref = { epoch, id: ids[0] };
        }
        results.push(reply.isError ? reply.content[0].text : reply.structuredContent);
      }
      return results;
    }
    const results = await play('javascript.jsonl');
    assert.equal(results[1].markdown, '[Version 1](/v1)\n');
    assert.equal(results[3].writes, 2);
    assert.equal(results[4].markdown, '[Version 2](/v2)\n');
    assert.match(results[5], /stale-snapshot/);
    assert.deepEqual(results[6].value, ['Version 2', '/v2']);
    assert.match(results[7], /rollback/);
    assert.equal(results[8].markdown, results[4].markdown);
    console.log('MCP QuickJS edits, stale snapshot and rollback passed');
    const events = await play('events.jsonl');
    assert.equal(events[4].budget, 31);
    assert.deepEqual(events[5].value, [1, '1']);
    assert.equal(events[6].timers, 0);
    assert.equal(events[7].timers, 1);
    assert.match(events[9], /stale-snapshot/);
    assert.equal(events[10].value, 'done 1');
    console.log('MCP persistent button handler, virtual timer and Promise passed');
    if (network) {
      const live = await play('fetch.jsonl');
      assert.equal(live[1].resources, 1);
      assert.equal(live[1].value.status, 200);
      assert.match(live[1].value.heading, /^six /);
      assert.equal(live[2].value, live[1].value.heading);
      console.log('MCP HTTPS fetch and DOM update passed');
    }
  } finally {
    await client.close();
  }
}

demo().catch(error => { console.error(error); process.exitCode = 1; });
