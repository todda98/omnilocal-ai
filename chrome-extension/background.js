chrome.runtime.onInstalled.addListener(() => {
  if (chrome.sidePanel?.setPanelBehavior) {
    chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
  }
});

async function extractActiveTabContext() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id) {
    throw new Error('Nessuna scheda attiva trovata.');
  }
  const url = tab.url || '';
  if (url.startsWith('chrome://') || url.startsWith('edge://') || url.startsWith('about:')) {
    return {
      title: tab.title || 'Scheda di sistema',
      url,
      selection: '',
      text: '',
    };
  }
  const results = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => {
      const sel = window.getSelection ? String(window.getSelection()).trim() : '';
      const rawText = (document.body?.innerText || '').replace(/\n{3,}/g, '\n\n').trim();
      return {
        title: document.title || '',
        url: location.href || '',
        selection: sel.slice(0, 6000),
        text: rawText.slice(0, 22000),
      };
    },
  });
  return results?.[0]?.result || { title: tab.title || '', url, selection: '', text: '' };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === 'EXTRACT_ACTIVE_TAB') {
    extractActiveTabContext()
      .then(data => sendResponse({ ok: true, data }))
      .catch(err => sendResponse({ ok: false, error: err?.message || String(err) }));
    return true;
  }
  if (msg?.type === 'CAPTURE_TAB_SCREENSHOT') {
    chrome.tabs.captureVisibleTab(undefined, { format: 'png' })
      .then(dataUrl => sendResponse({ ok: true, dataUrl }))
      .catch(err => sendResponse({ ok: false, error: err?.message || String(err) }));
    return true;
  }
  return false;
});
