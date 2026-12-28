// Run from browser.py. This profile never opens the user's personal Chrome.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const [root, url, extension, binary] = process.argv.slice(2);
const pause = ms => new Promise(r => setTimeout(r,ms));

async function test() {
  const context = await chromium.launchPersistentContext(path.join(root, 'browser'), {
    executablePath: binary || undefined,
    headless: true,
    ignoreDefaultArgs: ['--disable-extensions'],
    channel: 'chromium',
    acceptDownloads: true,
    downloadsPath: path.join(root, 'browser-files'),
    args: ['--disable-extensions-except=' + extension, '--load-extension=' + extension, '--no-first-run'],
    env: {...process.env, BLOOD_DM_HOME: root}
  });
  try {
    const popup = await context.newPage();
    await popup.goto('chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/popup.html');
    const capturePopup = async name => {
      // The saved switches arrive before the native status and Open button.
      // Size the capture only when the connected popup has finished expanding.
      await popup.locator('#link[data-state=connected]').waitFor({timeout:5000});
      await popup.locator('#open:visible').waitFor({timeout:5000});
      await popup.evaluate(() => document.fonts.ready);
      const bytes = await popup.locator('body').screenshot({path:path.join(root,name),animations:'disabled'});
      const bottom = await popup.locator('#open').evaluate(el=>el.getBoundingClientRect().bottom);
      assert(bytes.readUInt32BE(20) >= Math.ceil(bottom), 'Cropped popup '+name);
    };
    console.log('Browser', context.browser().version(), 'extension', popup.url());
    const ping = await popup.evaluate(() => chrome.runtime.sendNativeMessage('org.blooddm.bridge', { op: 'ping' }));
    assert(ping.accepted && ping.neutral);
    await popup.getByText('Desktop app connected').waitFor({timeout:5000});
    const currentMark = () => popup.locator('#brand').evaluate(el => getComputedStyle(el,'::before').backgroundImage);
    assert.match(await currentMark(), /icon32\.png/);
    const profile = path.join(root,'queue.json');
    const original = fs.existsSync(profile) ? fs.readFileSync(profile) : null;
    try {
      fs.writeFileSync(profile, JSON.stringify({chosen:true,neutral:false,folder:root,jobs:[]}));
      await popup.reload();
      await popup.locator('#link[data-state=connected]').waitFor({timeout:5000});
      assert.match(await currentMark(), /red32\.png/);
      assert.equal(await popup.locator('#brand img').getAttribute('src'), 'wordmark.svg');
    } finally {
      if (original) fs.writeFileSync(profile,original);
      else fs.unlinkSync(profile);
    }
    await popup.reload();
    await popup.locator('#link[data-state=connected]').waitFor({timeout:5000});
    assert.match(await currentMark(), /icon32\.png/);
    assert(await popup.getByRole('switch', {name:'Send downloads to Blood'}).isChecked());
    assert(!await popup.locator('#videoEnabled').isChecked());
    // Read via the actual native bridge in our temporary profile, including RTL.
    const copy = require('../locales/browser.json');
    for (const language of [...Object.keys(copy).filter(id => id !== 'en'), 'en']) {
      fs.writeFileSync(path.join(root,'language.txt'),language);
      await popup.reload();
      await popup.locator('#link[data-state=connected]').waitFor({timeout:5000});
      const entry = copy[language];
      assert.equal(await popup.locator('html').getAttribute('lang'),language);
      assert.equal(await popup.locator('html').getAttribute('dir'),language === 'ar' ? 'rtl' : 'ltr');
      assert.equal(await popup.locator('#link').textContent(),entry.connected);
      assert.equal(await popup.locator('#videoTitle').textContent(),entry.video);
      assert.equal(await popup.locator('#open').textContent(),entry.open);
      await popup.locator('#exceptions summary').click();
      assert(await popup.evaluate(() => document.body.scrollWidth <= document.body.offsetWidth));
    }
    console.log('All 12 popup languages passed through the native host.');
    const page = context.pages()[0];
    await page.goto(url+'/page');
    await pause(300);
    const file = path.join(root,'Downloads','sample.bin');
    if (process.env.BLOOD_TEST_MINIMIZED === '1') {
      fs.writeFileSync(path.join(root, 'click-ready'), '');
      const minimized = path.join(root, 'minimized');
      for (let i=0; i<500 && !fs.existsSync(minimized); i++) await pause(20);
      assert(fs.existsSync(minimized), 'Blood did not minimize before the browser click');
    }
    const start = performance.now();
    await page.locator('#auto').click();
    for (let i=0;i<800 && !fs.existsSync(file);i++) await pause(10);
    assert(fs.existsSync(file), 'Native download missing');
    console.log('Chrome click through first saved file', Math.round(performance.now()-start), 'ms');
    const get = () => popup.evaluate(async () => ({
      status: await chrome.storage.local.get(null),
      downloads: (await chrome.downloads.search({})).map(d=>({url:d.url, paused:d.paused, state:d.state, danger:d.danger, error:d.error}))
    }));
    let state;
    for(let i=0;i<100;i++) {
      await pause(120);
      state = await get();
      if (state.status.last) break;
    }
    console.log('Automatic handoff',state);
    assert.match(state.status.last || '', /^Sent/);
    assert.equal(state.downloads[0].state,'interrupted');
    const entry = JSON.parse(fs.readFileSync(path.join(root, 'queue.json'))).jobs[0];
    assert.equal(entry.name, 'sample.bin');
    assert.equal(Buffer.from(entry.favicon || '', 'base64').length, 1024);
    assert(!JSON.stringify(entry).includes(url + '/page'));
    await popup.reload();
    await popup.locator('html[data-art=on] #brand img').waitFor({timeout:4000});
    await pause(280);
    await popup.locator('#videoEnabled').check();
    await popup.locator('#videoEnabled:enabled').waitFor();
    await popup.reload();
    await popup.locator('#videoEnabled:enabled').waitFor();
    assert(await popup.locator('#videoEnabled').isChecked());
    const burst = ['Workshop.mp4', 'Photos.zip', 'Itinerary.pdf', 'Notes.txt'];
    for (let i=0;i<burst.length;i++) {
      await page.locator('#b'+i).click();
      await pause(85);
    }
    const finished = () => burst.every(name => fs.existsSync(path.join(root,'Downloads',name)));
    for (let i=0;i<160 && !finished();i++) await pause(100);
    state = await get();
    console.log('Burst',state.downloads.map(d => [d.url, d.state]));
    assert(finished(), 'A file did not reach Blood');
    assert.equal(state.downloads.filter(d=>d.state==='interrupted').length,5);
    await capturePopup('extension.png');
    await page.locator('#fallback').click();
    for(let i=0;i<100;i++) {
      await pause(100);
      state=await get();
      if (state.downloads.some(d=>d.url.includes('/login/') && d.state==='complete')) break;
    }
    console.log('Fallback', state.status);
    assert(state.downloads.some(d=>d.url.includes('/login/') && d.state==='complete'));
    assert.match(state.status.last, /^Chrome kept/);
    await popup.reload();
    await popup.getByText('Desktop app connected').waitFor({timeout:5000});
    const excluded = async (selector, name) => {
      await page.locator(selector).click();
      for (let i = 0; i < 70; i++) {
        if ((await get()).downloads.some(d => d.url.includes(name) && d.state === 'complete')) return;
        await pause(100);
      }
      throw Error('Chrome did not keep ' + name);
    };
    const exceptions = async (site, type) => {
      await popup.locator('#sites').fill(site);
      await popup.locator('#extensions').fill(type);
      await popup.locator('#saveExceptions').click();
      await popup.getByText('Exceptions saved.').waitFor({timeout:3000});
    };
    await popup.locator('#exceptions summary').click();
    await exceptions('127.0.0.1', '');
    await excluded('#site', 'exempt.dat');
    await exceptions('', '.Pdf, zip');
    await popup.reload();
    await popup.locator('#exceptions summary').click();
    await popup.locator('#extensions:enabled').waitFor();
    assert.equal(await popup.locator('#extensions').inputValue(), 'pdf, zip');
    await excluded('#type', 'skip.PDF');
    await exceptions('', '');
    console.log('Website and extension exclusions passed, including reload and clear.');
    await popup.locator('#videoEnabled').uncheck();
    await popup.locator('#videoEnabled:enabled').waitFor();
    await excluded('#video-off','browser-video.mp4');
    assert.equal(JSON.parse(fs.readFileSync(path.join(root, 'queue.json'))).jobs.length,5);
    console.log('Video capture enabled, persisted, disabled and browser fallback passed.');
    await popup.locator('#enabled').uncheck();
    await popup.locator('#enabled:enabled').waitFor();
    await popup.reload();
    await popup.locator('#enabled:enabled').waitFor();
    assert(!await popup.locator('#enabled').isChecked());
    await popup.getByText(/Chrome handles new downloads/).waitFor({timeout:3000});
    await capturePopup('disabled.png');
    await page.locator('#off').click();
    for(let i=0;i<80;i++){
      await pause(100);
      state=await get();
      if (state.downloads.some(d=>d.url.includes('browser-only') && d.state==='complete')) break;
    }
    assert(state.downloads.some(d=>d.url.includes('browser-only') && d.state==='complete'));
    assert.equal(JSON.parse(fs.readFileSync(path.join(root, 'queue.json'))).jobs.length,5);
    await popup.locator('#open').click();
    await pause(300);
    console.log('Browser fallback and saved off switch passed');
  } finally { await context.close(); }
}
test().catch(e=>{ console.error(e);process.exitCode=1; });
