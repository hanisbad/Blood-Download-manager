// Both unpacked extensions ship this file. No page scripts or cookie access.
if (typeof importScripts === 'function' && typeof messages === 'undefined') importScripts('messages.js');
const firefox = !!globalThis.browser?.menus;
const api = firefox ? browser : chrome;
const browserName = firefox ? 'Firefox' : 'Chrome';
const menus = firefox ? api.menus : api.contextMenus;
const HOST = 'org.blooddm.bridge';
const MENU = 'send-to-blood';
const VIDEO_MENU = 'send-video-to-blood';
const VIDEO = /\.(?:mp4|m4v|webm|mkv|mov|avi|wmv|flv|mpeg|mpg|3gp|ogv)$/i;
const UNSUPPORTED = /\.(?:crx|xpi|user\.js|m3u8?|mpd|ism|isml)$/i;
const defaults = { enabled: true, videoEnabled: false, excludedSites: [], excludedExtensions: [] };

function pathOf(url) {
  try { return decodeURIComponent(url.pathname); }
  catch { return url.pathname; }
}

function direct(value) {
  try {
    const url = new URL(value);
    return /^(http|https):$/.test(url.protocol) && !url.username && !url.password &&
      url.href.length <= 16384 && !UNSUPPORTED.test(pathOf(url));
  } catch { return false; }
}

async function status(code, ok) {
  const label = messages.en[code].replaceAll('{browser}', browserName);
  await Promise.all([
    api.action.setBadgeBackgroundColor({ color: '#3068b6' }),
    api.action.setBadgeText({ text: ok ? '' : '!' }),
    api.storage.local.set({ last: label, lastCode: code })
  ]);
}

// Chrome's local icon cache is the only lookup. Never forward the referring page.
async function readIcon(page, signal) {
  const endpoint = new URL(api.runtime.getURL('/_favicon/'));
  endpoint.searchParams.set('pageUrl', page);
  endpoint.searchParams.set('size', '16');
  const response = await fetch(endpoint, { signal, redirect: 'error' });
  if (!response.ok) return;
  const bitmap = await createImageBitmap(await response.blob());
  try {
    if (signal.aborted) return;
    const ctx = new OffscreenCanvas(16, 16).getContext('2d');
    ctx.drawImage(bitmap, 0, 0, 16, 16);
    const pixels = ctx.getImageData(0, 0, 16, 16).data;
    // The desktop renderer expects premultiplied BGRA instead of canvas RGBA.
    let visible = false;
    for (let i = 0; i < pixels.length; i += 4) {
      const alpha = pixels[i + 3] / 255;
      if (alpha) visible = true;
      const red = pixels[i];
      pixels[i] = Math.round(pixels[i + 2] * alpha);
      pixels[i + 1] = Math.round(pixels[i + 1] * alpha);
      pixels[i + 2] = Math.round(red * alpha);
    }
    if (visible) return btoa(String.fromCharCode(...pixels));
  } finally { bitmap.close(); }
}

function iconPage(url, referrer) {
  return direct(referrer) ? referrer : new URL(url).origin + '/';
}

function startIcon(url, referrer) {
  if (firefox) return;
  const page = iconPage(url, referrer);
  const controller = new AbortController();
  let timer;
  const abort = () => {
    if (controller.signal.aborted) return;
    clearTimeout(timer);
    controller.abort();
  };
  // The budget starts at lookup, including time spent pausing the download.
  const result = Promise.race([
    readIcon(page, controller.signal),
    new Promise(resolve => { timer = setTimeout(resolve, 100); })
  ]).catch(() => undefined).finally(abort);
  return { page, result, abort };
}

async function send(url, name, size, favicon) {
  const message = { op: 'download', url, name, size };
  if (favicon) message.favicon = favicon;
  const answer = await api.runtime.sendNativeMessage(HOST, message);
  return answer?.accepted === true;
}

function eligible(item, prefs) {
  if (!prefs.enabled || item.incognito || item.byExtensionId ||
      (item.danger !== 'safe' && !(firefox && item.danger === undefined))) return false;
  const mime = item.mime || '';
  if (/^(?:application\/dash\+xml|(?:application|audio)\/(?:vnd\.apple\.|x-)?mpegurl)\b/i.test(mime)) return false;
  if (!prefs.videoEnabled && /^video\//i.test(mime)) return false;

  const skipFile = path => UNSUPPORTED.test(path) || (!prefs.videoEnabled && VIDEO.test(path)) ||
    prefs.excludedExtensions.some(ext => path.toLowerCase().endsWith('.' + ext));
  if (skipFile(item.filename || '')) return false;
  for (const value of new Set([item.url, item.finalUrl || item.url])) {
    if (!direct(value)) return false;
    const url = new URL(value);
    const hostname = url.hostname.replace(/\.$/, '');
    if (prefs.excludedSites.some(site => hostname === site || hostname.endsWith('.' + site)) ||
        skipFile(pathOf(url))) return false;
  }
  return true;
}

async function handoff(item) {
  if (item.state !== 'in_progress' || item.paused || item.incognito) return;
  const prefs = await api.storage.local.get(defaults);
  if (!eligible(item, prefs)) return;
  const id = item.id;
  // Firefox pauses by interrupting the transfer. Without partial data it may
  // be impossible to resume, so let very small or slow-starting files finish.
  if (firefox && item.bytesReceived === 0) {
    const deadline = performance.now() + 1000;
    let delay = 10;
    for (;;) {
      const [current] = await api.downloads.search({ id });
      if (!current || current.state !== 'in_progress' || current.paused) return;
      if (current.bytesReceived) {
        if (!eligible(current, prefs)) return;
        break;
      }
      const remaining = deadline - performance.now();
      if (remaining <= 0) return;
      await new Promise(resolve => setTimeout(resolve, Math.min(delay, remaining)));
      delay = Math.min(delay * 2, 80);
    }
  }

  const icon = startIcon(item.finalUrl || item.url, item.referrer);
  let paused = false;
  try {
    await api.downloads.pause(id);
    paused = true;
    const [current] = await api.downloads.search({ id });
    if (!current || !current.paused ||
        !(current.state === 'in_progress' || (firefox && current.state === 'interrupted')) ||
        !eligible(current, prefs)) return;
    let name = (current.filename || '').split(/[\\/]/).pop();
    // Chromium can report a temporary UUID before assigning a filename.
    if (/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(name)) name = '';
    const size = Math.max(0, current.totalBytes || 0);
    const url = current.finalUrl || current.url;
    let favicon;
    if (icon) {
      if (icon.page === iconPage(url, current.referrer || item.referrer)) favicon = await icon.result;
      else icon.abort();
    }
    // A user can disable capture or add exceptions while the handoff is pending.
    if (!eligible(current, await api.storage.local.get(defaults))) return;
    const accepted = await send(url, name, size, favicon);
    if (!accepted) throw new Error('Unavailable direct link');
    // The desktop has persisted the job. Never resume a second copy now.
    paused = false;
    try {
      await api.downloads.cancel(id);
      if (!firefox) {
        const [after] = await api.downloads.search({ id });
        if (after?.state === 'complete') return status('duplicate', false);
      }
    } catch {
      return status('duplicate', false);
    }
    await status('sent', true);
  } catch {
    if (paused) await status('kept', false);
  } finally {
    icon?.abort();
    if (paused) {
      try { await api.downloads.resume(id); }
      catch { await status('resumeFailed', false); }
    }
  }
}

api.downloads.onCreated.addListener(item => handoff(item).catch(console.error));

async function installMenus() {
  const { videoEnabled, uiLanguage } = await api.storage.local.get({videoEnabled:false, uiLanguage:'en'});
  const labels = Object.hasOwn(messages,uiLanguage) ? messages[uiLanguage] : messages.en;
  await menus.removeAll();
  const targetUrlPatterns = ['http://*/*', 'https://*/*'];
  menus.create({ id: MENU, title: labels.downloadMenu, contexts: ['link'], targetUrlPatterns });
  menus.create({
    id: VIDEO_MENU, title: labels.videoMenu, contexts: ['video'],
    targetUrlPatterns, visible: videoEnabled
  });
}

api.runtime.onInstalled.addListener(installMenus);
api.runtime.onStartup.addListener(installMenus);
api.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && changes.uiLanguage && changes.uiLanguage.newValue !== changes.uiLanguage.oldValue) {
    return installMenus();
  }
  if (area === 'local' && changes.videoEnabled) {
    // Recreate a missing menu if a preference changes during installation.
    return menus.update(VIDEO_MENU, { visible: changes.videoEnabled.newValue === true }).catch(installMenus);
  }
});

menus.onClicked.addListener(async (info, tab) => {
  if (tab?.incognito || ![MENU, VIDEO_MENU].includes(info.menuItemId)) return;
  const video = info.menuItemId === VIDEO_MENU;
  if (video && !(await api.storage.local.get({ videoEnabled: false })).videoEnabled) return;
  const url = video ? info.srcUrl : info.linkUrl;
  if (!direct(url)) return status('directOnly', false);
  const favicon = await startIcon(url, info.pageUrl)?.result;
  const ok = await send(url, '', 0, favicon).catch(() => false);
  await status(ok ? 'sent' : 'sendFailed', ok);
});
