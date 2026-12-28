// Use a separate temporary Chrome for Testing profile for each native menu state.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const crypto = require('node:crypto');
const {execFileSync} = require('node:child_process');
const [root, url, extension, binary] = process.argv.slice(2);
const token = 'blood-menu-' + crypto.randomBytes(8).toString('hex');

async function run(mode) {
  const browser = await chromium.launchPersistentContext(path.join(root,'chrome-' + mode),{
    headless: false,
    executablePath: binary,
    ignoreDefaultArgs: ['--disable-extensions'],
    channel:'chromium', locale:'en-US', viewport:{width:780,height:570},
    args:['--disable-extensions-except='+extension, '--load-extension='+extension,
          '--no-first-run','--force-renderer-accessibility','--lang=en-US'],
    env:{...process.env,BLOOD_DM_HOME:root}
  });
  try {
    const popup = browser.pages()[0];
    await popup.goto('chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/popup.html');
    await popup.getByText('Desktop app connected').waitFor({timeout:5000});
    const check = popup.locator('#videoEnabled');
    assert(!await check.isChecked());
    if (mode === 'on') {
      await check.check();
      await popup.locator('#videoEnabled:enabled').waitFor();
      await popup.reload();
      await popup.getByText('Desktop app connected').waitFor({timeout:5000});
      assert(await check.isChecked());
    }
    const tab = await browser.newPage();
    await tab.goto(url + '/video/' + token);
    await tab.bringToFront();
    const video = tab.locator('video');
    await tab.waitForFunction(() => document.querySelector('video').readyState >= 2,null,{timeout:10000});
    await video.click({button:'right'});
    await tab.waitForTimeout(480);
    const out = execFileSync('pwsh',['-NoProfile','-NonInteractive','-File',path.join(__dirname,'chrome_menu.ps1'),
                                    '-Token',token,'-Mode',mode],{windowsHide:true, timeout:12000});
    process.stdout.write(out);
    const clip = path.join(root,'Downloads','manual.webm');
    if (mode==='on') {
      for(let i=0; i<120 && !fs.existsSync(clip); i++) await tab.waitForTimeout(100);
      assert(fs.existsSync(clip),'Missing downloaded clip');
    } else {
      assert(!fs.existsSync(clip));
    }
  } finally {
    await browser.close();
  }
}
run('off').then(()=>run('on')).catch(err=>{console.error(err.message);process.exitCode=1;});
