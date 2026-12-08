/**
 * Copia testo universale: bridge Android nativo (OmniLocalDevice) →
 * Clipboard API (richiede secure context) → fallback textarea + execCommand.
 * Estratto da App.tsx (Fase 1 refactor), logica identica.
 */
export async function copyTextUniversal(text: string): Promise<boolean> {
  try {
    const nativeBridge = (window as any)?.OmniLocalDevice;
    if (nativeBridge && typeof nativeBridge.copyText === 'function') {
      if (nativeBridge.copyText(text)) return true;
    }
  } catch {
    // fallback browser
  }

  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback textarea
  }

  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-9999px';
    ta.style.left = '-9999px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}
