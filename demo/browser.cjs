// A controlled DOM fixture. Playwright reports native identity changes to Certus.
// Replaying the small prefix keeps this demo independent of a persistent server.
const { chromium } = require('playwright');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const path = require('node:path');

async function demo() {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.setContent(`
      <button id="primary">Buy</button><button id="other">Next</button>
      <script>
        window.seen = Array.from(document.querySelectorAll('button'));
        window.events = [];
        document.addEventListener('click', e => window.events.push(e.target.textContent));
      </script>`);
    const commands = ['snapshot'];
    const binary = path.resolve(__dirname, '../bazel-bin/cli/certus');
    async function attempt(epoch, slot, expected) {
      const changed = await page.evaluate(() => {
        const buttons = Array.from(document.querySelectorAll('button'));
        const changes = buttons.flatMap((b, i) => b === window.seen[i] ? [] : [i]);
        window.seen = buttons;
        return changes;
      });
      for (const i of changed) commands.push(`replace ${i}`);
      const command = `click ${epoch} ${slot}`;
      commands.push(command);
      const input = '2 3\n' + commands.join('\n');
      const output = execFileSync(binary, [], { input, encoding: 'utf8', stdio: 'pipe' });
      const decisions = output.split('\n')[0];
      assert.equal(decisions.length, commands.length);
      const decision = decisions.at(-1);
      assert.equal(decision, expected);
      console.log(command, decision, output.split('\n')[1]);
      if (decision === '+') {
        // Recheck and act on the same object within one synchronous JS turn.
        await page.evaluate(i => {
          const button = window.seen[i];
          if (!button.isConnected || document.querySelectorAll('button')[i] !== button)
            throw Error('DOM changed during authorization');
          button.click();
        }, slot);
      }
    }
    await attempt(1, 0, '+');
    await page.evaluate(() => {
      const original = document.querySelector('#primary');
      const replacement = original.cloneNode(true);
      replacement.textContent = 'Delete';
      original.replaceWith(replacement);
    });
    await attempt(1, 0, '-'); // Same id and position, different native node.
    await attempt(1, 1, '+'); // Unrelated slot remains live.
    commands.push('snapshot');
    await attempt(1, 1, '-'); // Retired listing.
    await attempt(2, 1, '+');
    await attempt(2, 1, '-'); // Out of budget.
    const events = await page.evaluate(() => window.events);
    assert.deepEqual(events, ['Buy', 'Next', 'Next']);
    console.log('DOM click events', events);
  } finally {
    await browser.close();
  }
}

demo().catch(error => { console.error(error); process.exitCode = 1; });
