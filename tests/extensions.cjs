// Run with node --test tests/extensions.cjs. No desktop app, host, or network.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');

const read = (browser, file) => readFileSync(join(__dirname, '..', browser, file), 'utf8');
const origin = 'https://files.example.org/';
const tick = () => new Promise(resolve => setImmediate(resolve));

function event() {
  const listeners = [];
  return {
    addListener: fn => listeners.push(fn),
    removeListener(fn) {
      const i = listeners.indexOf(fn);
      if (i >= 0) listeners.splice(i, 1);
    },
    emit: (...args) => Promise.all(listeners.map(fn => fn(...args)))
  };
}

function fixture(browser, overrides = {}) {
  const firefox = browser === 'firefox';
  const prefs = {};
  const items = new Map();
  const messages = [];
  const actions = [];
  const menus = {
    onClicked: event(),
    async removeAll() { items.clear(); },
    create(menu) { items.set(menu.id, { ...menu }); },
    async update(id, changes) { Object.assign(items.get(id), changes); }
  };
  const storage = {
    onChanged: event(),
    local: {
      async get(defaults) { return { ...defaults, ...prefs }; },
      async set(values) {
        Object.assign(prefs, structuredClone(values));
        const changes = Object.entries(values).map(([k, newValue]) => [k, { newValue }]);
        await storage.onChanged.emit(Object.fromEntries(changes), 'local');
      }
    }
  };
  const runtime = {
    onInstalled: event(), onStartup: event(),
    reply: { accepted: true, dark: false, neutral: false },
    sessions: 0, legacy: 0,
    connectNative(host) {
      assert.equal(host, 'org.blooddm.bridge');
      const onMessage = event(), onDisconnect = event();
      const decode = vm.runInContext('JSON.parse', this.context);
      return {
        onMessage, onDisconnect, disconnect() {},
        postMessage(request) {
          assert.equal(request.v, 1);
          const { op, payload, id, idempotency_key } = request;
          const hello = op === 'bridge.session';
          if (hello) {
            runtime.sessions++;
            if (runtime.oldHost) return queueMicrotask(() => onMessage.emit({ accepted: false }));
          } else {
            messages.push(structuredClone({ op, ...payload }));
            if (!runtime.reply) return queueMicrotask(() => onDisconnect.emit());
          }
          const error = !hello && runtime.operationError;
          const data = hello ? { host, session: 1 } : runtime.reply;
          const respond = () => onMessage.emit(decode(JSON.stringify({
            v: 1, id, receipt: { key: idempotency_key }, replayed: false,
            ...(error ? { ok: false, error } : { ok: true, data })
          })));
          if (hello && runtime.holdHello) {
            runtime.releaseHello = respond;
            runtime.dropHello = () => onDisconnect.emit();
          } else if (!hello && runtime.pending) runtime.pending.push(respond);
          else queueMicrotask(respond);
        }
      };
    },
    async sendNativeMessage(host, message) {
      assert.equal(host, 'org.blooddm.bridge');
      runtime.legacy++;
      messages.push(structuredClone(message));
      if (!this.reply) throw Error('Offline');
      return this.reply;
    }
  };
  const action = {
    async setIcon({ path }) { this.icon = path; },
    async setBadgeText({ text }) { this.badge = text; },
    async setBadgeBackgroundColor() {}
  };
  let item;
  const downloads = {
    onCreated: event(),
    async pause(id) {
      assert.equal(id, item.id);
      actions.push('pause');
      Object.assign(item, { paused: true, state: firefox ? 'interrupted' : 'in_progress' }, this.afterPause);
    },
    async search() {
      if (!item.paused && this.progress) Object.assign(item, this.progress);
      return [{ ...item }];
    },
    async cancel() {
      actions.push('cancel');
      Object.assign(item, { state: 'interrupted', paused: false }, this.afterCancel);
    },
    async resume() { actions.push('resume'); }
  };
  async function download(props = {}, afterPause = {}) {
    item = {
      id: 1, filename: 'C:\\Downloads\\report.bin', url: origin + 'report.bin',
      totalBytes: 999, bytesReceived: 42, state: 'in_progress', paused: false,
      danger: firefox ? undefined : 'safe', ...props
    };
    downloads.afterPause = afterPause;
    actions.length = 0;
    await downloads.onCreated.emit({ ...item });
    return [...actions];
  }
  const api = { runtime, downloads, storage, action, [firefox ? 'menus' : 'contextMenus']: menus };
  const globals = {
    [firefox ? 'browser' : 'chrome']: api, URL, console, AbortController, setTimeout, clearTimeout,
    performance, crypto, TextEncoder, TextDecoder, queueMicrotask, ...overrides
  };
  function load(name, extra = {}) {
    const context = vm.createContext({
      ...globals, ...extra, performance, clearTimeout,
      setTimeout: (fn, ms) => setTimeout(fn, ms).unref()
    });
    const local = Object.create(runtime);
    local.context = context;
    context[firefox ? 'browser' : 'chrome'] = { ...api, runtime: local };
    vm.runInContext(read(browser, 'bloodbridge.js'), context);
    Object.assign(context, overrides);
    vm.runInContext(read(browser, 'messages.js') + '\n' + read(browser, name), context);
    if (name === 'worker.js') runtime.call = vm.runInContext('bloodDM', context);
  }
  load('worker.js');
  async function popup() {
    // Use the actual IDs and disabled attributes so missing controls fail here.
    const markup = read(browser, 'popup.html');
    const elements = {};
    for (const [, tag, id, label] of markup.matchAll(/(<[^>]+ id="([^"]+)"[^>]*>)([^<]*)/g)) {
      elements[id] = {
        id, textContent: label, disabled: tag.includes(' disabled'), hidden: tag.includes(' hidden'),
        dataset: {}, focus() { this.focused = true; }, replaceChildren(child) { this.logo = child; }
      };
    }
    elements.saveExceptions.form = {};
    const document = {
      documentElement: { dataset: {} },
      getElementById: id => elements[id]
    };
    load('popup.js', {
      document, Image: class {}, matchMedia: () => ({ matches: false })
    });
    await tick();
    return { ...elements, root: document.documentElement };
  }
  return { runtime, storage, action, messages, download, downloads, items, menus, prefs, popup };
}

test('unpacked extensions keep the same popup and handoff logic', () => {
  for (const file of ['popup.html', 'popup.js', 'worker.js', 'messages.js', 'bloodbridge.js']) {
    assert.equal(read('chrome', file), read('firefox', file), file);
  }
});

for (const browser of ['chrome', 'firefox']) {
  test(browser + ' grows on demand and reuses at most four hosts across bursts', async () => {
    const f = fixture(browser);
    assert.equal(f.runtime.sessions, 0);
    f.runtime.pending = [];
    const blocked = Array.from({ length: 4 }, () => f.runtime.call('ping'));
    await tick();
    assert.equal(f.runtime.pending.length, 4);
    assert.equal(f.runtime.sessions, 4);
    for (const respond of f.runtime.pending) respond();
    delete f.runtime.pending;
    await Promise.all(blocked);
    for (const width of [1, 4, 8, 4]) {
      const replies = await Promise.all(Array.from({ length: width }, () => f.runtime.call('ping')));
      assert.ok(replies.every(reply => reply.accepted));
      assert.equal(f.runtime.sessions, 4);
    }
    assert.equal(f.messages.length, 21);
  });

  test(browser + ' lets a warm host drain a burst while another starts', async () => {
    const f = fixture(browser);
    await f.runtime.call('ping');
    f.runtime.holdHello = true;
    const burst = Array.from({ length: 4 }, () => f.runtime.call('ping'));
    await tick();
    assert.equal(f.messages.length, 5);
    assert.equal(f.runtime.sessions, 2);
    f.runtime.releaseHello();
    await Promise.all(burst);
    await tick();
    assert.equal(f.messages.length, 5);
  });

  test(browser + ' keeps a later request queued when an earlier handshake fails', async () => {
    const f = fixture(browser);
    await f.runtime.call('ping');
    f.runtime.holdHello = true;
    await Promise.all([f.runtime.call('ping'), f.runtime.call('ping')]);
    f.runtime.pending = [];
    const busy = f.runtime.call('ping');
    await tick();
    const [release] = f.runtime.pending;
    delete f.runtime.pending;
    const later = f.runtime.call('show');
    f.runtime.holdHello = false;
    await f.runtime.dropHello();
    release();
    await busy;
    assert.equal((await later).accepted, true);
    assert.equal(f.messages.filter(m => m.op === 'show').length, 1);
  });

  test(browser + ' never sends a flat retry for an error after dispatch', async () => {
    const f = fixture(browser);
    f.runtime.operationError = { code: 'UNSUPPORTED_SESSION', message: 'Operation failed' };
    assert.deepEqual(await f.download(), ['pause', 'resume']);
    assert.equal(f.runtime.legacy, 0);
    assert.equal(f.messages.length, 1);
  });

  test(browser + ' reuses BloodBridge and never replays after a lost reply', async () => {
    const f = fixture(browser);
    assert.deepEqual(await f.download(), ['pause', 'cancel']);
    f.runtime.reply = null;
    assert.deepEqual(await f.download(), ['pause', 'resume']);
    assert.equal(f.runtime.sessions, 1);
    assert.equal(f.runtime.legacy, 0);
    assert.equal(f.messages.length, 2);
    f.runtime.reply = { accepted: true };
    assert.deepEqual(await f.download(), ['pause', 'cancel']);
    assert.equal(f.runtime.sessions, 2);
  });

  test(browser + ' sends one flat handoff to a pre-BloodBridge host', async () => {
    const f = fixture(browser);
    f.runtime.oldHost = true;
    assert.deepEqual(await f.download(), ['pause', 'cancel']);
    assert.equal(f.runtime.legacy, 1);
    assert.equal(f.messages.length, 1);
  });
}

test('Firefox waits for partial data and leaves completed transfers alone', async () => {
  const f = fixture('firefox');
  f.downloads.progress = { bytesReceived: 100, state: 'complete' };
  assert.deepEqual(await f.download({ bytesReceived: 0 }), []);
  assert.equal(f.messages.length, 0);
  f.downloads.progress = { bytesReceived: 42 };
  assert.deepEqual(await f.download({ bytesReceived: 0 }), ['pause', 'cancel']);
});

test('Firefox checks immediately, backs off and stops after one second or a state change', async () => {
  let now = 0;
  const searches = [];
  const f = fixture('firefox', {
    performance: { now: () => now },
    setTimeout(resolve, delay) {
      if (delay > 1000) return setTimeout(resolve, delay).unref();
      now += delay;
      resolve();
    }
  });
  const search = f.downloads.search.bind(f.downloads);
  f.downloads.search = async query => {
    searches.push(now);
    return search(query);
  };
  assert.deepEqual(await f.download({ bytesReceived: 0 }), []);
  assert.deepEqual(searches, [0, 10, 30, 70, 150, 230, 310, 390, 470, 550, 630, 710, 790, 870, 950, 1000]);
  for (const progress of [{ state: 'complete' }, { state: 'interrupted' }, { paused: true }]) {
    searches.length = 0;
    now = 0;
    f.downloads.progress = progress;
    assert.deepEqual(await f.download({ bytesReceived: 0 }), []);
    assert.deepEqual(searches, [0]);
  }
  assert.equal(f.messages.length, 0);
});

test('Chrome warns when cancellation resolves after the browser already finished', async () => {
  const f = fixture('chrome');
  f.downloads.afterCancel = { state: 'complete' };
  assert.deepEqual(await f.download(), ['pause', 'cancel']);
  assert.equal(f.prefs.lastCode, 'duplicate');
  assert.equal(f.action.badge, '!');
});

test('Chrome overlaps the local icon lookup with pause and search using one timeout', async () => {
  const events = [];
  const referrer = 'https://news.example.org/article';
  let endpoint, signal, expire;
  const f = fixture('chrome', {
    fetch(url, options) {
      events.push('fetch');
      endpoint = url;
      signal = options.signal;
      return new Promise(() => {});
    },
    setTimeout(callback, ms) {
      if (ms > 1000) return setTimeout(callback, ms).unref();
      events.push(ms);
      expire = callback;
    },
    clearTimeout() {}
  });
  f.runtime.getURL = path => 'chrome-extension://test' + path;
  for (const key of ['pause', 'search']) {
    const original = f.downloads[key].bind(f.downloads);
    f.downloads[key] = query => { events.push(key); return original(query); };
  }
  const pending = f.download({ referrer });
  await tick();
  assert.deepEqual(events, ['fetch', 100, 'pause', 'search']);
  assert.equal(f.runtime.sessions, 1);
  assert.equal(endpoint.protocol, 'chrome-extension:');
  assert.equal(endpoint.pathname, '/_favicon/');
  assert.equal(endpoint.searchParams.get('pageUrl'), referrer);
  assert.equal(f.messages.length, 0);
  expire();
  assert.deepEqual(await pending, ['pause', 'cancel']);
  assert.equal(signal.aborted, true);
  assert.deepEqual(f.messages, [{ op: 'download', url: origin + 'report.bin', name: 'report.bin', size: 999 }]);
});

test('Chrome aborts an outstanding icon lookup when paused metadata rules out handoff', async () => {
  let signal;
  const f = fixture('chrome', {
    fetch(url, options) { signal = options.signal; return new Promise(() => {}); }
  });
  f.runtime.getURL = path => 'chrome-extension://test' + path;
  assert.deepEqual(await f.download({}, { danger: 'dangerous' }), ['pause', 'resume']);
  assert.equal(signal?.aborted, true);
  assert.equal(f.messages.length, 0);
});

test('Chrome sends only matching cached pixels and discards an obsolete origin icon', async () => {
  const f = fixture('chrome', {
    btoa,
    async fetch() { return { ok: true, async blob() {} }; },
    async createImageBitmap() { return { close() {} }; },
    OffscreenCanvas: class {
      getContext() {
        const data = new Uint8ClampedArray(16 * 16 * 4);
        data.set([255, 128, 0, 128]);
        return { drawImage() {}, getImageData: () => ({ data }) };
      }
    }
  });
  f.runtime.getURL = path => 'chrome-extension://test' + path;
  const pixels = Buffer.alloc(16 * 16 * 4);
  pixels.set([0, 64, 128, 128]);
  assert.deepEqual(await f.download({ referrer: 'https://news.example.org/article' }), ['pause', 'cancel']);
  assert.deepEqual(f.messages[0], {
    op: 'download', url: origin + 'report.bin', name: 'report.bin', size: 999, favicon: pixels.toString('base64')
  });
  const finalUrl = 'https://cdn.example.org/report.bin';
  assert.deepEqual(await f.download({}, { finalUrl }), ['pause', 'cancel']);
  assert.deepEqual(f.messages[1], { op: 'download', url: finalUrl, name: 'report.bin', size: 999 });
});

for (const browser of ['chrome', 'firefox']) {
  test(browser + ' rejects extensionless HLS even with video capture enabled', async () => {
    const f = fixture(browser);
    f.prefs.videoEnabled = true;
    for (const mime of ['audio/mpegurl', 'audio/x-mpegurl', 'application/vnd.apple.mpegurl',
      'application/x-mpegurl', 'Audio/MpegURL; charset=utf-8']) {
      const playlist = { url: origin + 'playlist?id=1', filename: 'stream', mime };
      assert.deepEqual(await f.download(playlist), [], mime);
      assert.deepEqual(await f.download({}, playlist), ['pause', 'resume'], mime);
    }
    assert.equal(f.messages.length, 0);
  });

  test(browser + ' honors capture and exclusion changes during pause', async () => {
    for (const change of [{ enabled: false }, { excludedSites: ['example.org'] }, { excludedExtensions: ['bin'] }]) {
      const f = fixture(browser);
      const pause = f.downloads.pause.bind(f.downloads);
      f.downloads.pause = async id => {
        await pause(id);
        await f.storage.local.set(change);
      };
      assert.deepEqual(await f.download(), ['pause', 'resume']);
      assert.equal(f.messages.length, 0);
    }
  });

  test(browser + ' translates the popup and right-click menus for every desktop language', async () => {
    const f = fixture(browser);
    const catalogs = JSON.parse(read('locales','browser.json'));
    await f.runtime.onInstalled.emit();
    for (const [language, localized] of Object.entries(catalogs)) {
      f.runtime.reply = { accepted:true, neutral:true, language };
      const ui = await f.popup();
      assert.equal(ui.root.lang,language);
      assert.equal(ui.root.dir, language==='ar'?'rtl':'ltr');
      assert.equal(ui.brand.textContent,localized.downloads);
      assert.equal(ui.link.textContent,localized.connected);
      assert.equal(ui.videoTitle.textContent,localized.video);
      assert.equal(ui.enabledTitle.textContent,localized.enabled);
      assert.equal(ui.open.textContent,localized.open);
      assert.equal(f.items.get("send-video-to-blood").title,localized.videoMenu);
      await f.runtime.onStartup.emit();
      assert.equal(f.items.get("send-to-blood").title,localized.downloadMenu);
      await f.download();
      assert.equal(ui.last.textContent,localized.sent);
    }
  });

  test(browser + ' only requests the permissions used by the extension', () => {
    const manifest = JSON.parse(read(browser, 'manifest.json'));
    const extras = browser === 'firefox' ? ['menus'] : ['contextMenus', 'favicon'];
    assert.deepEqual(manifest.permissions.sort(), ['downloads', 'nativeMessaging', 'storage', ...extras].sort());
    assert.equal(manifest.host_permissions, undefined);
    assert.equal(manifest.content_scripts, undefined);
  });

  test(browser + ' never resumes a duplicate if cancellation fails after acceptance', async () => {
    const f = fixture(browser);
    f.downloads.cancel = async () => { throw Error('Cancel failed'); };
    assert.deepEqual(await f.download(), ['pause']);
    assert.equal(f.messages.length, 1);
    assert.match(f.prefs.last, /duplicate/);
  });

  test(browser + ' sends direct files and resumes on rejection or missing host', async () => {
    const f = fixture(browser);
    const url = origin + 'redirect?token=123';
    assert.deepEqual(await f.download({ finalUrl: url }), ['pause', 'cancel']);
    assert.deepEqual(f.messages[0], { op: 'download', name: 'report.bin', url, size: 999 });
    assert.match(f.prefs.last, /^Sent/);
    for (const reply of [{ accepted: false }, null]) {
      f.runtime.reply = reply;
      assert.deepEqual(await f.download(), ['pause', 'resume']);
      assert.match(f.prefs.last, /kept this download/);
      assert.equal(f.action.badge, '!');
    }
  });

  test(browser + ' rechecks automatic filters after pausing', async () => {
    const f = fixture(browser);
    await f.storage.local.set({ excludedSites: ['example.net'], excludedExtensions: ['tar.gz', 'pdf'] });
    const skip = [
      { incognito: true }, { byExtensionId: 'another-extension' }, { danger: 'dangerous' },
      { filename: 'clip.MP4' }, { mime: 'video/mp4' }, { filename: 'extension.crx' },
      { url: 'https://x.example.net/file' }, { finalUrl: 'https://example.net./file' },
      { finalUrl: origin + 'clip%2Ewebm?token=123' }, { filename: 'backup.tar.gz' },
      { url: origin + 'book%2ePDF?x=1' }, { url: origin + 'install.user.js' },
      { url: 'https://user:pw@example.com/file' }, { finalUrl: 'blob:local' },
      { finalUrl: origin + 'playlist.M3U8' }, { mime: 'application/dash+xml' }
    ];
    if (browser === 'chrome') skip.push({ danger: undefined });
    for (const props of skip) {
      assert.deepEqual(await f.download(props), [], JSON.stringify(props));
      assert.deepEqual(await f.download({}, props), ['pause', 'resume'], JSON.stringify(props));
    }
    assert.equal(f.messages.length, 0);
    assert.deepEqual(await f.download({ url: 'https://otherexample.net/file?next=clip.mp4' }), ['pause', 'cancel']);
    await f.storage.local.set({ videoEnabled: true });
    assert.deepEqual(await f.download({ mime: 'video/mp4' }), ['pause', 'cancel']);
    await f.storage.local.set({ enabled: false });
    assert.deepEqual(await f.download(), []);
  });

  test(browser + ' saves both switches, filters and direct video menu across restarts', async () => {
    const f = fixture(browser);
    await f.runtime.onInstalled.emit();
    const video = [...f.items.values()].find(m => m.contexts.includes('video'));
    const link = [...f.items.values()].find(m => m.contexts.includes('link'));
    const info = { menuItemId: video.id, srcUrl: origin + 'video?key=2', linkUrl: origin + 'link' };
    assert.equal(video.visible, false);
    await f.menus.onClicked.emit(info, {});
    assert.equal(f.messages.length, 0);

    const ui = await f.popup();
    assert.equal(ui.enabled.checked, true);
    assert.equal(ui.videoEnabled.checked, false);
    for (const control of [ui.enabled, ui.videoEnabled, ui.sites, ui.extensions, ui.saveExceptions]) {
      assert.equal(control.disabled, false, control.id);
    }
    for (const control of [ui.videoEnabled, ui.enabled]) {
      control.checked = !control.checked;
      await control.onchange();
    }
    assert.equal(video.visible, true);
    ui.sites.value = '*.Example.org, EXAMPLE.ORG';
    ui.extensions.value = '.MP4, tar.gz';
    await ui.saveExceptions.form.onsubmit({ preventDefault() {} });
    assert.equal(ui.exceptionStatus.textContent, 'Exceptions saved.');
    ui.extensions.value = 'bad/type';
    await ui.saveExceptions.form.onsubmit({ preventDefault() {} });
    assert.equal(ui.extensions.focused, true);
    await f.runtime.onStartup.emit();
    assert.equal(f.items.get(video.id).visible, true);
    const reopened = await f.popup();
    assert.equal(reopened.enabled.checked, false);
    assert.equal(reopened.videoEnabled.checked, true);
    assert.equal(reopened.sites.value, 'example.org');
    assert.equal(reopened.extensions.value, 'mp4, tar.gz');

    f.messages.length = 0;
    await f.menus.onClicked.emit(info, { incognito: true });
    for (const srcUrl of [undefined, 'blob:video', 'file:///clip.mp4', origin + 'live.mpd']) {
      await f.menus.onClicked.emit({ ...info, srcUrl }, {});
    }
    assert.equal(f.messages.length, 0);
    await f.menus.onClicked.emit(info, {});
    assert.deepEqual(f.messages[0], { op: 'download', url: info.srcUrl, name: '', size: 0 });
    await f.storage.local.set({ videoEnabled: false });
    assert.equal(f.items.get(video.id).visible, false);
    assert.equal(reopened.videoEnabled.checked, false);
    await f.menus.onClicked.emit(info, {});
    await f.menus.onClicked.emit({ ...info, menuItemId: link.id }, {});
    assert.deepEqual(f.messages.map(m => m.url), [info.srcUrl, info.linkUrl]);
  });

  test(browser + ' shows desktop appearance, queue, offline and failed-save states', async () => {
    const f = fixture(browser);
    const ui = await f.popup();
    assert.equal(ui.link.dataset.state, 'connected');
    assert.equal(ui.open.hidden, false);
    assert.equal(ui.root.dataset.theme, 'light');
    assert.equal(ui.brand.logo.src, 'wordmark.svg');
    assert.equal(f.action.icon[16], 'red16.png');
    assert.equal(f.action.icon[32], 'red32.png');
    await ui.open.onclick();
    assert.deepEqual(f.messages.map(m => m.op), ['ping', 'show']);
    f.runtime.reply = { accepted: true, neutral: true, dark: true };
    const neutral = await f.popup();
    assert.equal(neutral.root.dataset.theme, 'dark');
    assert.equal(neutral.root.dataset.art, 'off');
    assert.equal(neutral.brand.textContent, 'Downloads');
    assert.equal(f.action.icon[16], 'icon16.png');
    assert.equal(f.action.icon[32], 'icon32.png');
    f.runtime.reply = null;
    await ui.open.onclick();
    assert.equal(ui.open.hidden, true);
    assert.equal(ui.root.dataset.art, 'off');
    assert.equal(f.action.icon[16], 'icon16.png');
    assert.ok(ui.link.textContent.toLowerCase().includes(browser));
    f.storage.local.set = async () => { throw Error('Storage unavailable'); };
    ui.videoEnabled.checked = true;
    await ui.videoEnabled.onchange();
    assert.equal(ui.videoEnabled.checked, false);
    assert.match(ui.last.textContent, /Could not save/);
  });
}
