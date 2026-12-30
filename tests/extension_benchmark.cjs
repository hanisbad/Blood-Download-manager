// Load a temporary instrumented copy. The worker times its own calls.
const { chromium } = require('playwright');
const path = require('node:path');
const fs = require('node:fs/promises');
const [root, extension, executablePath] = process.argv.slice(2);

async function main() {
  const context = await chromium.launchPersistentContext(path.join(root, 'profile'), {
    executablePath, headless: true, channel: 'chromium',
    ignoreDefaultArgs: ['--disable-extensions'],
    args: ['--enable-unsafe-extension-debugging', '--disable-background-networking',
      '--no-first-run', '--no-default-browser-check', '--disable-sync']
  });
  try {
    const cdp = await context.browser().newBrowserCDPSession();
    const { id } = await cdp.send('Extensions.loadUnpacked', { path: extension });
    if (id !== 'macpeeljecjfhgmoalgpfckgnjemkdfb') throw Error('Unexpected extension ID');
    await fs.writeFile(path.join(root, 'version'), context.browser().version());
    for (let i=0; i<1200; i++) {
      if (await fs.stat(path.join(root, 'done')).catch(() => null)) return;
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    throw Error('Worker timed out');
  } finally {
    await context.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
