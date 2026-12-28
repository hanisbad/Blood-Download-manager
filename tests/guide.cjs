// Check all offline guides with a disposable Chromium profile.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const { available } = require('../locales/languages.json');
const documentPath = path.resolve(process.argv[2] || 'dist/docs/browser-install.html');

(async function () {
  const browser = await chromium.launch({headless:true,channel:'chromium'});
  try {
    const page = await browser.newPage({offline:true});
    const errors = [];
    page.on('console',m=>{if(m.type()==='error') errors.push(m.text());});
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{ if(!r.url().startsWith('file:')) errors.push(r.url()); });
    await page.goto(pathToFileURL(documentPath).href);
    for (const {id} of available) {
      if (id !== 'en') {
        await page.locator('.languages summary').click();
        await page.locator('a[hreflang="'+id+'"]').click();
      }
      assert.equal(await page.locator('html').getAttribute('lang'),id);
      assert.equal(await page.locator('html').evaluate(el=>getComputedStyle(el).direction),id==='ar'?'rtl':'ltr');
      assert.equal(await page.locator('.languages a').count(), available.length-1);
      assert(!(await page.locator('body').textContent()).match(/undefined|\{\w+\}/));
      for (const [width,colorScheme] of [[1156,'light'],[788,'dark'],[360,'light']]) {
        await page.setViewportSize({width,height:780});
        await page.emulateMedia({colorScheme});
        await page.evaluate(()=>Promise.all(Array.from(document.images,img=>img.decode())));
        const seen = await page.evaluate(() => ({
          images: Array.from(document.images,img=>[img.getAttribute('src'),img.naturalWidth,img.alt]),
          links: Array.from(document.querySelectorAll('a[href^="#"]'),a=>!!document.querySelector(a.hash)),
          overflow: document.documentElement.scrollWidth - innerWidth
        }));
        assert.equal(seen.images.length,7,id);
        for(const [name,size,alt] of seen.images) assert(size>0 && alt.length>8,id+' '+name);
        assert(seen.links.length===4 && seen.links.every(Boolean));
        assert.equal(seen.overflow,0,id+" horizontal scroll at "+width);
        if(process.argv[3] && ['en','id','ar'].includes(id)) {
          await page.screenshot({path:path.resolve(process.argv[3],'guide-'+id+'-'+width+'.png')});
        }
      }
      for(const target of ['chrome','firefox','check','setup']) {
        await page.locator('a[href="#'+target+'"]').click();
        assert(page.url().endsWith('#'+target));
      }
    }
    await page.locator('.languages summary').click();
    await page.locator('a[hreflang=en]').click();
    assert.equal(await page.locator('html').getAttribute('lang'),'en');
    assert.deepEqual(errors,[]);
    console.log("All 12 offline guides passed at 1156, 788 and 360 px with seven images, text direction and navigation.");
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
