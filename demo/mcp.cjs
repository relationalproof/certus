// Live smoke test using the official MCP client.
const assert = require('node:assert/strict');
const path = require('node:path');
const { Client } = require('@modelcontextprotocol/sdk/client/index.js');
const { StdioClientTransport } = require('@modelcontextprotocol/sdk/client/stdio.js');

async function demo() {
  const client = new Client({ name: 'certus-smoke', version: '0.1.0' });
  const session = process.argv.includes('--session');
  const args = session ? ['mcp', '--session'] : ['mcp'];
  const transport = new StdioClientTransport({ command: path.resolve(__dirname, '../certus'), args });
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    assert.deepEqual(tools.map(tool => tool.name),
      session ? ['certus_fetch', 'certus_session'] : ['certus_fetch']);
    const result = await client.callTool({
      name: 'certus_fetch', arguments: { url: 'https://example.com/', format: 'markdown', selector: 'body' }
    });
    assert.ok(!result.isError, result.content[0].text);
    assert.equal(result.structuredContent.status, 200);
    assert.ok(result.content[0].text.length > 0);
    console.log(client.getServerVersion(), result.structuredContent);
    const denied = await client.callTool({
      name: 'certus_fetch', arguments: { url: 'http://127.0.0.1/' }
    });
    assert.equal(denied.isError, true);
    assert.match(denied.content[0].text, /denied/);
    console.log('Loopback rejected');
    if (session) {
      async function run(action, fields = {}) {
        const reply = await client.callTool({ name: 'certus_session', arguments: { action, ...fields } });
        assert.ok(!reply.isError, reply.content[0].text);
        return reply.structuredContent;
      }
      const home = await run('navigate', { url: 'https://www.python.org/' });
      const snapshot = await run('snapshot');
      const query = await run('query', { selector: 'a[href="/about/"]' });
      assert.equal(snapshot.epoch, query.epoch);
      assert.ok(query.total > 0);
      const target = { epoch: query.epoch, id: query.ids[0] };
      const page = await run('click', target);
      assert.equal(page.url, 'https://www.python.org/about/');
      assert.equal(page.budget, home.budget - 1);
      await run('snapshot');
      const stale = await client.callTool({ name: 'certus_session', arguments: { action: 'click', ...target } });
      assert.ok(stale.isError);
      assert.match(stale.content[0].text, /stale-snapshot/);
      console.log('Navigation and stale handle check passed', page);
    }
  } finally {
    await client.close();
  }
}

demo().catch(error => { console.error(error); process.exitCode = 1; });
