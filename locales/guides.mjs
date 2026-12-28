// Generate script-free, offline browser guides. English supplies the stylesheet.
import { readFileSync, writeFileSync } from 'node:fs';
import { deepStrictEqual, ok } from 'node:assert';
const file = name => new URL(name, import.meta.url);
const read = name => readFileSync(file(name),'utf8').replaceAll('\r\n','\n');
const json = name => JSON.parse(read(name));
const { available } = json('languages.json');
const copy = json('guide.json');
const installer = json('../installer/strings.json');
const browser = json('browser.json');
const base = read('../docs/browser-install.html');
const head = base.slice(0,base.indexOf('<header>'));
const escape = s => s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const filename = id => id === 'en' ? 'browser-install.html' : 'browser-install-' + id + '.html';
const tags = {portable:['help'], chrome:['chrome'], firefox:['manifest'], connected:['connected','enabled'], save:['save'], remember:['remember']};
const ordered = available.map(l=>l.id).filter(id=>id!=='en');
deepStrictEqual(Object.keys(copy).sort(), [...ordered].sort());
function languages(id,desktop) {
  const links = available.map(l => l.id === id
    ? '<bdi lang="'+id+'" aria-current="page">'+escape(l.nativeName)+'</bdi>'
    : '<a dir="auto" lang="'+l.id+'" hreflang="'+l.id+'" href="'+filename(l.id)+'">'+escape(l.nativeName)+'</a>');
  return '<details class="languages"><summary>'+escape(desktop.settings.language)+' · '+escape(desktop.language)+'</summary><div>'+links.join('')+'</div></details>';
}
function translated(id, desktop, picker) {
  const raw = copy[id], b = browser[id], i = installer[id], app = desktop.interface;
  deepStrictEqual(Object.keys(raw), Object.keys(copy.id), id);
  const vars = {help:app.Help,chrome:'chrome',manifest:'manifest.json',connected:b.connected,
                enabled:b.enabled,save:desktop.destination.saveHere,remember:desktop.destination.rememberUntilExit};
  const t = {};
  for (const [k,v] of Object.entries(raw)) {
    ok(v.trim(), id+' '+k);
    deepStrictEqual([...v.matchAll(/{(\w+)}/g)].map(m=>m[1]).sort(),tags[k]||[],id+' '+k);
    t[k] = escape(v).replace(/{(\w+)}/g, (_,name)=>'<strong><bdi>'+escape(vars[name])+'</bdi></strong>');
  }
  const screenshot = (name,alt,caption='') => '<figure><img src="'+name+'.png" alt="'+escape(alt)+'">'+
    (caption ? '<figcaption>'+escape(caption)+'</figcaption>' : '')+'</figure>';
  const intro = head.replace('lang="en"','lang="'+id+'" dir="'+(id==='ar'?'rtl':'ltr')+'"')
                    .replace(/<title>.*<\/title>/,'<title>'+t.title+' · Blood Download Manager</title>');
  const help = escape(app.Help);
  const folder = '%LOCALAPPDATA%\\Programs\\Blood Download Manager\\';
  return intro + `<header><bdi>Blood Download Manager</bdi><nav aria-label="${t.title}"><a href="#setup">${t.setup}</a><a href="#chrome">Chrome</a><a href="#firefox">Firefox</a><a href="#check">${t.check}</a></nav></header>
${picker}
<main>
<h1>${t.title}</h1>
<p class="dim"><bdi>Windows 64-bit</bdi> · ${escape(i.Manual)}</p>
<section id="setup">
<h2><span>1</span> ${escape(i.Integration)}</h2>
<p>${t.choose}</p><p>${t.switch}</p>
<div class="pair setup">
${screenshot('setup-language','Blood · '+desktop.settings.language,app.View+' → '+desktop.settings.language)}
${screenshot('setup-layout',i.LayoutTitle+' · '+i.Classic+' / '+i.Modern,i.ThemeNeutral+' / '+i.ThemeBlood+' · '+i.LayoutHint)}
${screenshot('setup-browsers',i.Integration+' · Chrome, Firefox',i.Choose)}
</div>
<aside>${t.portable}<br><strong>${help} → ${escape(app['Connect Chrome'])}</strong><br><strong>${help} → ${escape(app['Connect Firefox'])}</strong></aside>
</section>
<section id="chrome">
<h2><span>2</span> Chrome</h2>
<p><kbd dir="ltr">Ctrl + L</kbd> → <code>chrome://extensions</code> → <kbd>Enter</kbd></p>
<p>${t.chrome}</p><p><code>${folder}chrome</code></p>
${screenshot('chrome-install',raw.chrome.replace('{chrome}','chrome'))}
</section>
<section id="firefox">
<h2><span>2</span> Firefox</h2>
<p><kbd dir="ltr">Ctrl + L</kbd> → <code>about:debugging#/runtime/this-firefox</code> → <kbd>Enter</kbd></p>
<p>${t.firefox}</p><p><code>${folder}firefox\\manifest.json</code></p>
<aside>${t.restart} <a href="https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/">Mozilla</a></aside>
${screenshot('firefox-install',raw.firefox.replace('{manifest}','manifest.json'))}
</section>
<section id="check">
<h2><span>3</span> ${t.check}</h2>
<div class="pair">
<div><p>${t.connected}</p><p><strong>${escape(b.video)}</strong> · ${t.video} ${escape(b.videoOn)}</p>
<p><strong>${escape(b.exceptions)}</strong> · ${escape(b.skip)}</p></div>
<figure class="small"><img src="firefox-popup.png" alt="${escape(b.connected+' · '+b.video)}"></figure>
</div>
</section>
<section>
<h2><span>4</span> ${escape(desktop.common.download)}</h2>
<p>${t.save}</p><p>${t.remember}</p>
${screenshot('browser-folder',desktop.destination.title+' · '+desktop.destination.rememberUntilExit)}
</section>
<section>
<h2>${help}</h2>
<p>${t.trouble} ${escape(b.help)}</p>
<p>${t.uninstall}</p>
<p><code>BloodDM.exe --disconnect-chrome</code><br><code>BloodDM.exe --disconnect-firefox</code></p>
</section>
</main>
<footer>Blood Download Manager · ${escape(desktop.language)}</footer>
</body>
</html>
`;
}
for(const {id} of available) {
  ok(/^[a-z]{2}(-[A-Z]{2})?$/.test(id));
  const desktop = json(id+'.json');
  const picker = languages(id,desktop);
  const html = id === 'en'
    ? base.replace(/<!--language-switch-->[\s\S]*?<!--\/language-switch-->/, '<!--language-switch-->'+picker+'<!--/language-switch-->')
    : translated(id,desktop,picker);
  ok(html.includes(picker));
  const dest = '../docs/'+filename(id);
  if(process.argv.includes('--check')) deepStrictEqual(read(dest),html,id+' guide needs regeneration');
  else writeFileSync(file(dest),html);
}
console.log('Verified offline guides in '+available.length+' languages');
