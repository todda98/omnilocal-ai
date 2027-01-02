import type { WhatsNewPayload } from '../components/WhatsNewModal';
import whatsnewThemesImg from '../assets/whatsnew_themes.jpg';
import whatsnewSetupImg from '../assets/whatsnew_setup.jpg';
import whatsnewSettingsImg from '../assets/whatsnew_settings.jpg';

export const APP_VERSION = '3.2.0';
export const WHATS_NEW_SEEN_KEY = 'omnilocal_last_seen_version';

export const WHATS_NEW_DATA: WhatsNewPayload = {
  version: APP_VERSION,
  changesIt: [
    'Omniko Relay (Pro) live su relay.omniko.space: URL HTTPS fisso per il tuo PC senza VPN/Tailscale, pairing QR, revoca 1-click e blocco automatico con Privacy Lock (local_only).',
    'App Factory isolata in sandbox a origine opaca (senza allow-same-origin, connect-src none e bridge postMessage limitato allo stato della singola app).',
    'Privacy Lock (local_only) chiuso al 100%: ora copre anche OpenAI Gateway (/v1/*), TTS lato server, estrazione memorie e Omniko Relay.',
    'Spazio Personale B+ con grafico interattivo Ritmo & Carico 7 Giorni e Diagnostica Primo Avvio (GPU/VRAM, disco, LLM locale, voce e token API) nello Smart Setup.',
    'Hardening Pro, R8/ProGuard su APK Android firmato, updater desktop atomico con rollback e patch delta ridotte di ~140 MB.',
  ],
  changesEn: [
    'Omniko Relay (Pro) live on relay.omniko.space: fixed HTTPS URL for your PC without VPN/Tailscale, QR pairing, 1-click revocation, and automatic Privacy Lock (local_only) enforcement.',
    'App Factory opaque-origin sandbox isolation (no allow-same-origin, connect-src none, and slug-scoped postMessage state bridge with zero master API token exposure).',
    'Complete Privacy Lock (local_only) enforcement across OpenAI Gateway (/v1/*), server-side TTS, background memory extraction, and Omniko Relay.',
    'My Space B+ interactive 7-Day Rhythm & Load SVG chart plus First-Run System Readiness diagnostics (GPU/VRAM, disk, local LLM, local voice, API token) in Smart Setup.',
    'Hardened Pro licensing & Android R8/ProGuard signed release APK, atomic rollback desktop updater, and ~140 MB smaller incremental patches.',
  ],
  slides: [
    {
      titleIt: 'Omniko Relay — URL HTTPS Fisso Senza VPN (Pro)',
      titleEn: 'Omniko Relay — Fixed HTTPS URL Without VPN (Pro)',
      descIt: 'Collega il telefono al tuo PC da ovunque tramite https://relay.omniko.space/r/<id> con QR 1-click, revoca istantanea e zero salvataggio dei tuoi prompt sul relay.',
      descEn: 'Reach your PC from anywhere via https://relay.omniko.space/r/<id> with 1-click QR pairing, instant revocation, and zero prompt storage on the relay.',
      image: whatsnewThemesImg,
    },
    {
      titleIt: 'Sandbox App Factory & Privacy Lock Completo',
      titleEn: 'Sandboxed App Factory & Complete Privacy Lock',
      descIt: 'Le app generate girano in origine isolata senza accesso al token API, mentre Privacy Lock ora protegge anche /v1/*, TTS lato server, memoria e relay remoto.',
      descEn: 'Generated apps run in an isolated opaque origin with zero API token access, while Privacy Lock now covers /v1/*, server-side TTS, memory extraction, and remote relay.',
      image: whatsnewSetupImg,
    },
    {
      titleIt: 'Ritmo 7 Giorni, Diagnostica & Updater Atomico',
      titleEn: '7-Day Rhythm, Readiness Checks & Atomic Updater',
      descIt: 'Esplora l’andamento di Prontezza e Carico degli ultimi 7 giorni in Spazio Personale, verifica GPU/disco/voce al primo avvio e aggiorna Omniko Desktop con backup e rollback automatici.',
      descEn: 'Track Readiness and Load across the last 7 days in My Space, verify GPU/disk/voice at first run, and update Omniko Desktop safely with automatic backup and rollback.',
      image: whatsnewSettingsImg,
    },
  ],
};

export function hasSeenVersion(version: string = APP_VERSION): boolean {
  try {
    return localStorage.getItem(WHATS_NEW_SEEN_KEY) === version;
  } catch {
    return true;
  }
}

export function markVersionSeen(version: string = APP_VERSION): void {
  try {
    localStorage.setItem(WHATS_NEW_SEEN_KEY, version);
  } catch {
    /* ignore */
  }
}
