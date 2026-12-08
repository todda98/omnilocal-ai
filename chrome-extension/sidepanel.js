const DEFAULT_SERVER = 'http://127.0.0.1:8000';

let serverUrl = DEFAULT_SERVER;
let apiToken = '';
let activeConvId = null;
let currentModel = '';
let tabCtx = { title: '', url: '', selection: '', text: '' };

const statusDot = document.getElementById('statusDot');
const modelLabel = document.getElementById('modelLabel');
const cfgPanel = document.getElementById('cfgPanel');
const cfgBtn = document.getElementById('cfgBtn');
const serverInput = document.getElementById('serverInput');
const tokenInput = document.getElementById('tokenInput');
const saveCfgBtn = document.getElementById('saveCfgBtn');
const openUiBtn = document.getElementById('openUiBtn');
const tabTitleEl = document.getElementById('tabTitle');
const refreshTabBtn = document.getElementById('refreshTabBtn');
const clipToUiBtn = document.getElementById('clipToUiBtn');
const chkText = document.getElementById('chkText');
const chkShot = document.getElementById('chkShot');
const chatFeed = document.getElementById('chatFeed');
const askForm = document.getElementById('askForm');
const promptInput = document.getElementById('promptInput');
const feedbackNote = document.getElementById('feedbackNote');
const sendBtn = document.getElementById('sendBtn');

function authHeaders(extra = {}) {
  const h = { 'Content-Type': 'application/json', ...extra };
  if (apiToken) {
    h.Authorization = `Bearer ${apiToken}`;
    h['X-OmniLocal-Token'] = apiToken;
  }
  return h;
}

function appendBubble(role, text) {
  const placeholder = chatFeed.querySelector('.empty-note');
  if (placeholder) placeholder.remove();
  const el = document.createElement('div');
  el.className = `msg ${role}`;
  el.textContent = text;
  chatFeed.appendChild(el);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return el;
}

async function refreshServerStatus() {
  try {
    const res = await fetch(`${serverUrl}/api/status`, { headers: authHeaders() });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const st = await res.json();
    statusDot.classList.add('online');
    currentModel = st.active_model || '';
    modelLabel.textContent = `${st.provider_label || st.llm_provider || 'OmniLocal'} · ${currentModel || 'Pronto'}`;
  } catch (err) {
    statusDot.classList.remove('online');
    modelLabel.textContent = `Offline (${serverUrl})`;
  }
}

async function refreshTabInfo() {
  return new Promise(resolve => {
    chrome.runtime.sendMessage({ type: 'EXTRACT_ACTIVE_TAB' }, res => {
      if (res?.ok && res.data) {
        tabCtx = res.data;
        tabTitleEl.textContent = tabCtx.title || tabCtx.url || 'Scheda attiva';
      } else {
        tabTitleEl.textContent = res?.error || 'Scheda non leggibile';
      }
      resolve(tabCtx);
    });
  });
}

async function captureScreenshot() {
  return new Promise(resolve => {
    chrome.runtime.sendMessage({ type: 'CAPTURE_TAB_SCREENSHOT' }, res => {
      resolve(res?.ok ? res.dataUrl : null);
    });
  });
}

async function ensureConv() {
  if (activeConvId) return activeConvId;
  const res = await fetch(`${serverUrl}/api/conversations`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ title: `Web: ${(tabCtx.title || 'Pagina').slice(0, 28)}`, model: currentModel || undefined }),
  });
  if (!res.ok) throw new Error(`Impossibile creare chat (HTTP ${res.status})`);
  const conv = await res.json();
  activeConvId = conv.id;
  return activeConvId;
}

clipToUiBtn.addEventListener('click', async () => {
  feedbackNote.textContent = 'Acquisizione scheda...';
  await refreshTabInfo();
  const shot = chkShot.checked ? await captureScreenshot() : null;
  try {
    const res = await fetch(`${serverUrl}/api/extension/clip`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({
        title: tabCtx.title,
        url: tabCtx.url,
        selection: tabCtx.selection,
        text: tabCtx.text,
        screenshot_data_url: shot,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    feedbackNote.textContent = 'Scheda inviata a OmniLocal Web UI!';
  } catch (err) {
    feedbackNote.textContent = `Errore invio: ${err.message}`;
  }
});

askForm.addEventListener('submit', async e => {
  e.preventDefault();
  const q = promptInput.value.trim();
  if (!q || sendBtn.disabled) return;
  sendBtn.disabled = true;
  promptInput.value = '';
  feedbackNote.textContent = 'Invio a modello attivo...';

  appendBubble('user', q);
  const assistantEl = appendBubble('assistant', '...');

  try {
    await refreshTabInfo();
    const attachments = [];
    if (chkText.checked && (tabCtx.url || tabCtx.text)) {
      const pageMd = [
        `URL: ${tabCtx.url}`,
        `Titolo: ${tabCtx.title}`,
        tabCtx.selection ? `Testo selezionato:\n${tabCtx.selection}` : '',
        tabCtx.text ? `Contenuto:\n${tabCtx.text}` : '',
      ]
        .filter(Boolean)
        .join('\n\n');
      attachments.push({
        name: 'pagina_corrente.md',
        kind: 'text',
        mime: 'text/markdown',
        text_content: pageMd,
      });
    }
    if (chkShot.checked) {
      const dataUrl = await captureScreenshot();
      if (dataUrl) {
        attachments.push({
          name: 'tab_screenshot.png',
          kind: 'image',
          mime: 'image/png',
          data_url: dataUrl,
        });
      }
    }

    const cid = await ensureConv();
    const res = await fetch(`${serverUrl}/api/conversations/${cid}/chat`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({
        message: q,
        attachments,
      }),
    });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let content = '';
    let toolStatus = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const raw = line.slice(6).trim();
        if (!raw || raw === '[DONE]') continue;
        try {
          const ev = JSON.parse(raw);
          if (ev.type === 'content' && ev.delta) {
            content += ev.delta;
            assistantEl.textContent = content;
          } else if (ev.type === 'status' && ev.message) {
            toolStatus = ev.message;
            feedbackNote.textContent = toolStatus;
          } else if (ev.type === 'tool_call') {
            feedbackNote.textContent = `Tool: ${ev.name}`;
          } else if (ev.type === 'error') {
            assistantEl.textContent = `⚠️ ${ev.error || 'Errore modello'}`;
          }
          chatFeed.scrollTop = chatFeed.scrollHeight;
        } catch {
          // ignora chunk JSON parziali
        }
      }
    }
    if (!content) assistantEl.textContent = '(Nessuna risposta testuale)';
    feedbackNote.textContent = 'Pronto';
  } catch (err) {
    assistantEl.textContent = `⚠️ Errore connessione: ${err.message}`;
    feedbackNote.textContent = 'Errore';
  } finally {
    sendBtn.disabled = false;
  }
});

promptInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    askForm.requestSubmit();
  }
});

cfgBtn.addEventListener('click', () => cfgPanel.classList.toggle('hidden'));
refreshTabBtn.addEventListener('click', () => void refreshTabInfo());
openUiBtn.addEventListener('click', () => chrome.tabs.create({ url: serverUrl }));

saveCfgBtn.addEventListener('click', async () => {
  serverUrl = (serverInput.value || DEFAULT_SERVER).trim().replace(/\/+$/, '');
  apiToken = tokenInput.value.trim();
  await chrome.storage.local.set({ serverUrl, apiToken });
  cfgPanel.classList.add('hidden');
  await refreshServerStatus();
});

(async function init() {
  const saved = await chrome.storage.local.get(['serverUrl', 'apiToken']);
  serverUrl = saved.serverUrl || DEFAULT_SERVER;
  apiToken = saved.apiToken || '';
  serverInput.value = serverUrl;
  tokenInput.value = apiToken;
  await Promise.all([refreshServerStatus(), refreshTabInfo()]);
})();
