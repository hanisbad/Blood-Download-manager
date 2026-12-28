// Capture real Chrome for Testing controls without using a personal profile.
const {chromium}=require('playwright');
const fs=require('node:fs/promises');
const os=require('node:os'), path=require('node:path');
const out=path.resolve(process.argv[2]||'docs');
(async function() {
  const root=await fs.mkdtemp(path.join(os.tmpdir(),'blood-setup-chrome-'));
  let context;
  try {
    const extension=path.resolve(process.argv[3]||'chrome');
    context=await chromium.launchPersistentContext(root,{
      headless:true, colorScheme:'dark', channel:'chromium', ignoreDefaultArgs:['--disable-extensions'],
      args:['--disable-extensions-except='+extension,'--load-extension='+extension,'--no-first-run'],
      viewport:{width:991,height:532}, locale:'en-US'
    });
    const tab=context.pages()[0];
    await tab.goto('chrome://extensions/');
    const dev=tab.locator('#devMode');
    await dev.waitFor({timeout:8000});
    if(await dev.getAttribute('aria-checked')!=='true') await dev.click();
    await tab.locator('#loadUnpacked').waitFor({timeout:6000});
    await tab.getByText('Blood Download Manager',{exact:true}).first().waitFor({timeout:6000});
    await tab.waitForTimeout(500);
    await tab.screenshot({path:path.join(out,'chrome-install.png')});
    console.log('Captured Chrome extension page',context.browser().version());
  } finally {
    if(context) await context.close();
    await fs.rm(root,{recursive:true,force:true,maxRetries:5});
  }
})().catch(err=>{console.error(err);process.exitCode=1});
