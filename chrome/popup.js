const firefox = !!globalThis.browser?.menus;
const api = firefox ? browser : chrome;
const browserName = firefox ? 'Firefox' : 'Chrome';
const host = 'org.blooddm.bridge';
const toggle = document.getElementById('enabled');
const video = document.getElementById('videoEnabled');
const connection = document.getElementById('link');
const openQueue = document.getElementById('open');
const last = document.getElementById('last');
const help = document.getElementById('help');
const videoHelp = document.getElementById('videoHelp');
const sites = document.getElementById('sites');
const extensions = document.getElementById('extensions');
const save = document.getElementById('saveExceptions');
const feedback = document.getElementById('exceptionStatus');

const languageOf = value => {
  const tag = String(value || '').toLowerCase().replace('_','-');
  return Object.keys(messages).find(id => id.toLowerCase() === tag) ||
    Object.keys(messages).find(id => id.toLowerCase().split('-')[0] === tag.split('-')[0]) || 'en';
};
let language = languageOf(api.i18n?.getUILanguage());
const t = key => (messages[language][key] || messages.en[key] || '').replaceAll('{browser}',browserName);
let lastCode = '';
const labels = {
  enabledTitle:'enabled', videoTitle:'video', exceptionsTitle:'exceptions', skip:'skip',
  sitesTitle:'sites', typesTitle:'types', saveExceptions:'save', open:'open'
};

function localize(code) {
  language = languageOf(code);
  document.documentElement.lang = language;
  document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr';
  for (const [id, key] of Object.entries(labels)) document.getElementById(id).textContent = t(key);
  if (!connection.dataset.state) connection.textContent = t('checking');
  if (lastCode) last.textContent = t(lastCode);
  describeSetting();
}

// Start neutral even when a previous desktop session used the red theme.
// An offline, unconfigured or older host cannot opt the user into artwork.
function appearance(reply) {
  const root = document.documentElement;
  const brand = document.getElementById('brand');
  root.dataset.theme = reply.dark === false ? 'light' : 'dark';
  const showBlood = reply.neutral === false && !matchMedia('(forced-colors: active)').matches;
  root.dataset.art = showBlood ? 'on' : 'off';
  // Keep the default neutral until an identified host confirms the setting.
  const mark = showBlood ? 'red' : 'icon';
  api.action.setIcon({path: {16: mark + '16.png', 32: mark + '32.png'}}).catch(() => {});
  if (showBlood) {
    const logo = new Image(120, 22);
    logo.alt = 'Blood';
    logo.src = 'wordmark.svg';
    brand.replaceChildren(logo);
  } else {
    brand.textContent = t('downloads');
  }
}

function describeSetting() {
  help.textContent = t(toggle.checked ? 'help' : 'disabled');
  videoHelp.textContent = t(toggle.checked ? 'videoOn' : 'videoManual');
}

localize(language);
api.storage.local.get({ enabled: true, videoEnabled: false, last: '', lastCode: '', excludedSites: [], excludedExtensions: [] }).then(data => {
  toggle.checked = data.enabled;
  video.checked = data.videoEnabled;
  toggle.disabled = video.disabled = false;
  describeSetting();
  lastCode = data.lastCode;
  last.textContent = lastCode ? t(lastCode) : data.last;
  sites.value = data.excludedSites.join(', ');
  extensions.value = data.excludedExtensions.join(', ');
  sites.disabled = extensions.disabled = save.disabled = false;
}).catch(() => {
  last.textContent = t('loadFailed');
});

function entries(field, normalize) {
  const tokens = field.value.toLowerCase().split(/[\s,;]+/).filter(Boolean);
  return [...new Set(tokens.map(normalize))];
}

save.form.oninput = () => { feedback.textContent = ''; };
save.form.onsubmit = async event => {
  event.preventDefault();
  let excludedSites;
  try {
    excludedSites = entries(sites, token => {
      const url = new URL(token.includes('://') ? token : 'https://' + token.replace(/^\*\./, ''));
      const hostname = url.hostname.replace(/\.$/, '');
      if (!/^https?:$/.test(url.protocol) || url.username || url.password ||
          !hostname || hostname.includes('*') || hostname.startsWith('.') || hostname.includes('..')) {
        throw new Error();
      }
      return hostname;
    });
  } catch {
    feedback.textContent = t('invalidSite');
    sites.focus();
    return;
  }
  const excludedExtensions = entries(extensions, token => token.replace(/^\*?\./, ''));
  if (excludedExtensions.some(ext => !/^[\w+-]+(?:\.[\w+-]+)*$/.test(ext))) {
    feedback.textContent = t('invalidType');
    extensions.focus();
    return;
  }
  sites.disabled = extensions.disabled = save.disabled = true;
  try {
    await api.storage.local.set({ excludedSites, excludedExtensions });
    sites.value = excludedSites.join(', ');
    extensions.value = excludedExtensions.join(', ');
    feedback.textContent = t('saved');
  } catch {
    feedback.textContent = t('saveFailed');
  } finally {
    sites.disabled = extensions.disabled = save.disabled = false;
  }
};
api.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local') return;
  if (changes.lastCode || changes.last) {
    lastCode = changes.lastCode?.newValue ?? lastCode;
    last.textContent = lastCode ? t(lastCode) : changes.last?.newValue || '';
  }
  if (changes.videoEnabled) video.checked = changes.videoEnabled.newValue ?? false;
  if (changes.enabled) {
    toggle.checked = changes.enabled.newValue ?? true;
    describeSetting();
  }
});

async function saveSwitch() {
  this.disabled = true;
  try {
    await api.storage.local.set({ [this.id]: this.checked });
  } catch {
    this.checked = !this.checked;
    last.textContent = t('toggleFailed');
  } finally {
    describeSetting();
    this.disabled = false;
  }
}
toggle.onchange = video.onchange = saveSwitch;

function offline() {
  appearance({ neutral: true, dark: document.documentElement.dataset.theme !== 'light' });
  connection.dataset.state = 'offline';
  connection.textContent = t('offline');
  openQueue.hidden = true;
}

api.runtime.sendNativeMessage(host, { op: 'ping' }).then(reply => {
  if (!reply?.accepted) return offline();
  if (reply.language) {
    localize(reply.language);
    // Worker menus follow the last connected desktop language without launching a host at browser startup.
    api.storage.local.set({uiLanguage: language}).catch(() => {});
  }
  appearance(reply);
  connection.dataset.state = 'connected';
  connection.textContent = t('connected');
  openQueue.hidden = false;
  return api.action.setBadgeText({ text: '' });
}).catch(offline);

openQueue.onclick = async () => {
  openQueue.disabled = true;
  try {
    const reply = await api.runtime.sendNativeMessage(host, { op: 'show' });
    if (!reply?.accepted) offline();
  } catch { offline(); }
  finally { openQueue.disabled = false; }
};
