/**
 * Censimento e registro unificato delle impostazioni (OL-16):
 * - Raggruppa tutte le preferenze in 6 categorie canoniche:
 *   Connessione, Modelli, Voce, Dati e permessi, Aspetto, Avanzate.
 * - Separa rigorosamente ambito globale (`global`) vs singola chat (`chat`).
 * - Fornisce ricerca per etichette + sinonimi IT/EN e rilevamento modifiche non salvate.
 */
import type { GlobalSettings } from '../types';

export type SettingsGroupId =
  | 'connessione'
  | 'modelli'
  | 'voce'
  | 'dati_permessi'
  | 'aspetto'
  | 'avanzate';

export type SettingScope = 'global' | 'chat';

export interface SettingsCategorySpec {
  id: SettingsGroupId | 'tutto';
  label: string;
  anchor: string;
}

export interface SettingsSectionSpec {
  id: string;
  group: SettingsGroupId;
  label: string;
  synonyms: string;
}

export interface SettingCensusEntry {
  key: string;
  label: string;
  group: SettingsGroupId;
  scope: SettingScope;
  defaultValue: string | number;
  persistence: 'sqlite_settings' | 'local_storage' | 'conversation_override';
  control: string;
  synonyms: string[];
}

export const SETTINGS_GROUPS: readonly SettingsCategorySpec[] = [
  { id: 'tutto', label: 'Tutto', anchor: 'sec-server' },
  { id: 'connessione', label: 'Connessione', anchor: 'sec-server' },
  { id: 'modelli', label: 'Modelli', anchor: 'sec-modelli' },
  { id: 'voce', label: 'Voce', anchor: 'sec-voce' },
  { id: 'dati_permessi', label: 'Dati e permessi', anchor: 'sec-memoria' },
  { id: 'aspetto', label: 'Aspetto', anchor: 'sec-aspetto' },
  { id: 'avanzate', label: 'Avanzate', anchor: 'sec-hardware' },
] as const;

export const SETTINGS_SECTIONS: readonly SettingsSectionSpec[] = [
  // Connessione
  {
    id: 'sec-server',
    group: 'connessione',
    label: 'Connessione server, Token API e Pairing QR',
    synonyms: 'server url host ip endpoint tailscale vpn lan token auth 401 qr pairing autodetect connessione',
  },
  {
    id: 'sec-connessioni',
    group: 'connessione',
    label: 'Hub Connessioni: Account, Email, Salute & Fitness e MCP',
    synonyms: 'email mail imap smtp gmail google calendar oauth salute health fitness garmin apple samsung mcp domotica integrazioni lazy mcp_config',
  },
  {
    id: 'sec-extensions',
    group: 'connessione',
    label: 'Plugin, Skills (SKILL.md), Regole AGENTS.md e Hooks',
    synonyms: 'plugin plugins skill skills skill.md agents.md regole rules hooks pre_tool post_tool estensioni starter',
  },
  {
    id: 'sec-mesh',
    group: 'connessione',
    label: 'GPU Mesh community',
    synonyms: 'mesh peer p2p rete condivisa community nodo server',
  },
  {
    id: 'sec-apk',
    group: 'connessione',
    label: 'Download e aggiornamento APK Android',
    synonyms: 'apk android app aggiornamento installa versione telefono mobile',
  },
  // Modelli
  {
    id: 'sec-modelli',
    group: 'modelli',
    label: 'Modelli predefiniti (Chat e Immagini) e caricamento GPU',
    synonyms: 'modello default chat llm gguf vram caricamento unload gpu immagini diffusione',
  },
  {
    id: 'sec-provider',
    group: 'modelli',
    label: 'Provider LLM: Locale, Strata e API cloud',
    synonyms: 'provider strata openrouter openai groq deepseek together gemini ollama lmstudio vllm api key cloud',
  },
  {
    id: 'sec-inferenza',
    group: 'modelli',
    label: 'Parametri di inferenza, contesto e campionamento',
    synonyms: 'temperatura temperature creativita max tokens lunghezza contesto context window sampling thinking ragionamento restrizioni prompt sistema',
  },
  {
    id: 'sec-ondevice',
    group: 'modelli',
    label: 'Modelli locali su dispositivo (WebGPU)',
    synonyms: 'webgpu telefono on-device offline browser ram mobile gemma qwen',
  },
  {
    id: 'sec-llama',
    group: 'modelli',
    label: 'Motore llama.cpp e opzioni Volta/KV',
    synonyms: 'llama cpp bootstrapper binario flash attention kv cache ple mtp',
  },
  {
    id: 'sec-media',
    group: 'modelli',
    label: 'Motore Media Studio (diffusione immagini)',
    synonyms: 'diffusione flux qwen image lora steps guidance media studio pytorch cuda',
  },
  {
    id: 'sec-discovery',
    group: 'modelli',
    label: 'Scansione dischi e cartelle modelli',
    synonyms: 'scan discovery cartelle path dischi huggingface vae text encoder',
  },
  // Voce
  {
    id: 'sec-voce',
    group: 'voce',
    label: 'Lingua, sintesi vocale (TTS) e chat live',
    synonyms: 'voce voice tts stt microfono lingua audio edge qwen speech parlante',
  },
  // Dati e permessi
  {
    id: 'sec-memoria',
    group: 'dati_permessi',
    label: 'Memoria persistente e privacy',
    synonyms: 'memoria memory ricordi privacy vettoriale embeddings reindex progetti cancella dati',
  },
  {
    id: 'sec-agent',
    group: 'dati_permessi',
    label: 'Permessi agente, Controllo PC e loop autonomo',
    synonyms: 'permessi agente sandbox full access controllo pc mouse tastiera cord supervisor approvazione',
  },
  {
    id: 'sec-appfactory',
    group: 'dati_permessi',
    label: 'App Factory: consenso e sicurezza delle app web generate',
    synonyms: 'app factory webapp consenso sicurezza same-origin sandbox token api app generate permesso avviso',
  },
  {
    id: 'sec-backup',
    group: 'dati_permessi',
    label: 'Backup e ripristino dati',
    synonyms: 'backup restore esporta importa zip database ripristino salvataggio copia sicurezza',
  },
  // Aspetto
  {
    id: 'sec-aspetto',
    group: 'aspetto',
    label: 'Aspetto, temi, colori, sfondo Home e lingua',
    synonyms: 'aspetto tema scuro chiaro dark mode light theme colori palette foresta oceano ambra grafite lavanda foto sfondo home alpina saluto lingua italiano english it en interfaccia ui',
  },
  // Avanzate
  {
    id: 'sec-hardware',
    group: 'avanzate',
    label: 'Hardware e acceleratore neurale',
    synonyms: 'hardware gpu nvidia v100 cuda cpu ram vram telemetria smartphone',
  },
  {
    id: 'sec-ibrido',
    group: 'avanzate',
    label: 'Target architettura ibrida e routing',
    synonyms: 'ibrido hybrid server telefono routing smart router coda avanzate',
  },
] as const;

/** Censimento completo delle chiavi esistenti (nessun duplicato semantico). */
export const SETTINGS_CENSUS: readonly SettingCensusEntry[] = [
  // Connessione
  { key: 'serverUrl', label: 'Indirizzo Server PC', group: 'connessione', scope: 'global', defaultValue: '', persistence: 'local_storage', control: 'input[text]', synonyms: ['url', 'endpoint', 'host', 'tailscale', 'lan'] },
  { key: 'apiToken', label: 'Token API Server', group: 'connessione', scope: 'global', defaultValue: '', persistence: 'local_storage', control: 'input[password]', synonyms: ['token', 'auth', 'bearer', '401'] },
  // Modelli
  { key: 'llm_provider', label: 'Provider LLM attivo', group: 'modelli', scope: 'global', defaultValue: 'local', persistence: 'sqlite_settings', control: 'segmented', synonyms: ['provider', 'strata', 'api', 'locale'] },
  { key: 'default_chat_model', label: 'Modello chat predefinito', group: 'modelli', scope: 'global', defaultValue: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf', persistence: 'sqlite_settings', control: 'select', synonyms: ['modello', 'chat', 'llm', 'gguf'] },
  { key: 'default_image_model', label: 'Modello immagini predefinito', group: 'modelli', scope: 'global', defaultValue: 'FLUX.2-klein-9B', persistence: 'sqlite_settings', control: 'select', synonyms: ['immagini', 'studio', 'flux', 'diffusione'] },
  { key: 'temperature', label: 'Temperatura', group: 'modelli', scope: 'global', defaultValue: 0.7, persistence: 'sqlite_settings', control: 'range', synonyms: ['creativita', 'sampling', 'deterministico'] },
  { key: 'max_tokens', label: 'Lunghezza massima risposta', group: 'modelli', scope: 'global', defaultValue: 4096, persistence: 'sqlite_settings', control: 'select', synonyms: ['token', 'lunghezza', 'risposta'] },
  { key: 'context_window', label: 'Finestra di contesto', group: 'modelli', scope: 'global', defaultValue: 51200, persistence: 'sqlite_settings', control: 'select', synonyms: ['contesto', 'context', 'memoria', 'vram'] },
  { key: 'reasoning_effort', label: 'Livello di pensiero', group: 'modelli', scope: 'chat', defaultValue: 'medium', persistence: 'conversation_override', control: 'segmented', synonyms: ['pensiero', 'ragionamento', 'thinking'] },
  { key: 'restriction_level', label: 'Modalità comportamento', group: 'modelli', scope: 'global', defaultValue: 'uncensored', persistence: 'sqlite_settings', control: 'cards', synonyms: ['stile', 'uncensored', 'coder', 'restrizioni'] },
  { key: 'api_provider_preset', label: 'Preset provider cloud', group: 'modelli', scope: 'global', defaultValue: 'openrouter', persistence: 'sqlite_settings', control: 'select', synonyms: ['openrouter', 'openai', 'groq'] },
  { key: 'api_base_url', label: 'Base URL OpenAI compatibile', group: 'modelli', scope: 'global', defaultValue: 'https://openrouter.ai/api/v1', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['base url', 'endpoint'] },
  { key: 'api_key', label: 'API Key cloud', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[password]', synonyms: ['chiave', 'secret'] },
  { key: 'api_model', label: 'ID modello API', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['cloud model'] },
  { key: 'strata_url', label: 'URL Strata', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['strata'] },
  { key: 'strata_api_key', label: 'API Key Strata', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[password]', synonyms: ['strata'] },
  { key: 'strata_model', label: 'Modello Strata', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['strata'] },
  { key: 'autoload_on_startup', label: 'Carica modello all’avvio', group: 'modelli', scope: 'global', defaultValue: 'off', persistence: 'sqlite_settings', control: 'toggle', synonyms: ['avvio', 'startup', 'vram'] },
  { key: 'llama_flash_attn', label: 'Flash Attention llama.cpp', group: 'modelli', scope: 'global', defaultValue: 'auto', persistence: 'sqlite_settings', control: 'select', synonyms: ['flash', 'volta', 'v100'] },
  { key: 'llama_kv_cache', label: 'Quantizzazione KV cache', group: 'modelli', scope: 'global', defaultValue: 'auto', persistence: 'sqlite_settings', control: 'select', synonyms: ['kv', 'q8_0'] },
  { key: 'llama_ple_mtp', label: 'PLE / draft-MTP', group: 'modelli', scope: 'global', defaultValue: 'auto', persistence: 'sqlite_settings', control: 'select', synonyms: ['ple', 'mtp', 'speculativo'] },
  { key: 'llama_extra_args', label: 'Argomenti extra llama.cpp', group: 'modelli', scope: 'global', defaultValue: '', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['flags', 'cli'] },
  // Voce
  { key: 'tts_voice', label: 'Voce TTS predefinita', group: 'voce', scope: 'global', defaultValue: 'edge:it-IT-IsabellaNeural', persistence: 'sqlite_settings', control: 'select', synonyms: ['tts', 'voce', 'edge', 'qwen'] },
  { key: 'voice_language', label: 'Lingua voce e parlato', group: 'voce', scope: 'global', defaultValue: 'it', persistence: 'sqlite_settings', control: 'select', synonyms: ['lingua voce', 'stt'] },
  { key: 'voice_engine', label: 'Motore vocale live', group: 'voce', scope: 'global', defaultValue: 'pipeline', persistence: 'sqlite_settings', control: 'select', synonyms: ['live', 'omni', 'pipeline'] },
  { key: 'omni_model', label: 'Modello Omni audio', group: 'voce', scope: 'global', defaultValue: 'Qwen/Qwen2.5-Omni-3B', persistence: 'sqlite_settings', control: 'input[text]', synonyms: ['omni'] },
  { key: 'omni_speaker', label: 'Voce parlante Omni/Qwen3', group: 'voce', scope: 'global', defaultValue: 'edge:it-IT-IsabellaNeural', persistence: 'sqlite_settings', control: 'select', synonyms: ['speaker'] },
  // Dati e permessi
  { key: 'memory_enabled', label: 'Memoria persistente attiva', group: 'dati_permessi', scope: 'global', defaultValue: 'on', persistence: 'sqlite_settings', control: 'toggle', synonyms: ['memoria', 'ricordi', 'privacy'] },
  { key: 'appFactoryConsent', label: 'Consenti App Factory (app web generate)', group: 'dati_permessi', scope: 'global', defaultValue: 'off', persistence: 'local_storage', control: 'toggle', synonyms: ['app factory', 'webapp', 'consenso', 'same-origin', 'sandbox'] },
  { key: 'web_search', label: 'Ricerca Web in tempo reale', group: 'dati_permessi', scope: 'chat', defaultValue: 'off', persistence: 'conversation_override', control: 'toggle', synonyms: ['web', 'internet', 'ricerca'] },
  { key: 'agent_mode', label: 'Agente PC (tool workspace)', group: 'dati_permessi', scope: 'chat', defaultValue: 'on', persistence: 'conversation_override', control: 'toggle', synonyms: ['agente', 'tool', 'file'] },
  { key: 'agent_access_level', label: 'Livello accesso agente', group: 'dati_permessi', scope: 'chat', defaultValue: 'full', persistence: 'conversation_override', control: 'segmented', synonyms: ['permessi', 'sandbox', 'full'] },
  { key: 'pc_control', label: 'Controllo mouse/tastiera PC', group: 'dati_permessi', scope: 'chat', defaultValue: 'off', persistence: 'conversation_override', control: 'toggle', synonyms: ['mouse', 'tastiera', 'gui', 'desktop'] },
  { key: 'persona', label: 'Profilo agente attivo', group: 'dati_permessi', scope: 'chat', defaultValue: 'default', persistence: 'conversation_override', control: 'select', synonyms: ['persona', 'profilo', 'agente'] },
  // Aspetto
  { key: 'theme', label: 'Tema chiaro / scuro', group: 'aspetto', scope: 'global', defaultValue: 'light', persistence: 'local_storage', control: 'segmented', synonyms: ['dark', 'light', 'notte', 'giorno', 'tema'] },
  { key: 'ui_language', label: 'Lingua interfaccia (IT/EN)', group: 'aspetto', scope: 'global', defaultValue: 'it', persistence: 'local_storage', control: 'segmented', synonyms: ['language', 'italiano', 'english', 'traduzione'] },
  // Avanzate
  { key: 'default_device_target', label: 'Target esecuzione predefinito', group: 'avanzate', scope: 'global', defaultValue: 'server', persistence: 'sqlite_settings', control: 'cards', synonyms: ['ibrido', 'telefono', 'server', 'gpu'] },
  { key: 'smart_router', label: 'Smart router locale', group: 'avanzate', scope: 'global', defaultValue: 'off', persistence: 'sqlite_settings', control: 'toggle', synonyms: ['router', 'auto'] },
  { key: 'loop_supervisor_mode', label: 'Supervisore loop autonomo', group: 'avanzate', scope: 'global', defaultValue: 'openrouter', persistence: 'sqlite_settings', control: 'select', synonyms: ['loop', 'cord', 'supervisore'] },
  { key: 'computer_advisor_enabled', label: 'Consulente PC attivo', group: 'avanzate', scope: 'global', defaultValue: 'on', persistence: 'sqlite_settings', control: 'toggle', synonyms: ['advisor'] },
  { key: 'computer_advisor_provider', label: 'Provider consulente PC', group: 'avanzate', scope: 'global', defaultValue: 'api', persistence: 'sqlite_settings', control: 'select', synonyms: ['advisor'] },
  { key: 'computer_agent_provider', label: 'Provider agente desktop', group: 'avanzate', scope: 'global', defaultValue: 'auto', persistence: 'sqlite_settings', control: 'select', synonyms: ['desktop agent'] },
  { key: 'loop_worker_provider', label: 'Provider worker loop', group: 'avanzate', scope: 'global', defaultValue: 'auto', persistence: 'sqlite_settings', control: 'select', synonyms: ['worker'] },
  { key: 'loop_max_corrections', label: 'Correzioni massime loop', group: 'avanzate', scope: 'global', defaultValue: 2, persistence: 'sqlite_settings', control: 'number', synonyms: ['correzioni', 'retry'] },
] as const;

export const SECTION_CATEGORY: Record<string, SettingsGroupId> = Object.fromEntries(
  SETTINGS_SECTIONS.map(s => [s.id, s.group]),
);

export function searchSettingsSections(query: string): SettingsSectionSpec[] {
  const tokens = query
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (tokens.length === 0) return [];
  return SETTINGS_SECTIONS.filter(sec => {
    const censusSynonyms = SETTINGS_CENSUS.filter(c => c.group === sec.group)
      .flatMap(c => [c.key, c.label, ...c.synonyms])
      .join(' ');
    const haystack = `${sec.label} ${sec.synonyms} ${censusSynonyms}`.toLowerCase();
    return tokens.every(tok => haystack.includes(tok));
  });
}

// --- Isolamento parametri per singola chat (OL-16) ---

export const CHAT_SCOPED_KEYS = [
  'reasoning_effort',
  'web_search',
  'agent_mode',
  'agent_access_level',
  'pc_control',
  'persona',
] as const;

export type ChatScopedKey = (typeof CHAT_SCOPED_KEYS)[number];
export type ChatTurnOverrides = Partial<Pick<GlobalSettings, ChatScopedKey>>;
export type ChatOverridesMap = Record<string, ChatTurnOverrides>;

const CHAT_OVERRIDES_STORAGE_KEY = 'omnilocal_chat_overrides_v1';
export const DRAFT_CONV_KEY = '__draft__';

export function chatOverrideKeyFor(convId: string | null | undefined): string {
  return convId && convId.trim() ? convId.trim() : DRAFT_CONV_KEY;
}

export function loadChatOverridesMap(
  storage: Pick<Storage, 'getItem'> | null = typeof localStorage !== 'undefined' ? localStorage : null,
): ChatOverridesMap {
  try {
    const raw = storage?.getItem(CHAT_OVERRIDES_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as ChatOverridesMap) : {};
  } catch {
    return {};
  }
}

export function persistChatOverridesMap(
  map: ChatOverridesMap,
  storage: Pick<Storage, 'setItem'> | null = typeof localStorage !== 'undefined' ? localStorage : null,
): void {
  try {
    storage?.setItem(CHAT_OVERRIDES_STORAGE_KEY, JSON.stringify(map));
  } catch {
    /* ignore storage quota */
  }
}

export function resolveChatSettings(
  globalSettings: GlobalSettings,
  overridesMap: ChatOverridesMap,
  convId: string | null | undefined,
): GlobalSettings {
  const key = chatOverrideKeyFor(convId);
  const specific = overridesMap[key];
  if (!specific) return globalSettings;
  return { ...globalSettings, ...specific };
}

export function applyChatOverridePatch(
  overridesMap: ChatOverridesMap,
  convId: string | null | undefined,
  patch: ChatTurnOverrides,
): ChatOverridesMap {
  const key = chatOverrideKeyFor(convId);
  const current = overridesMap[key] || {};
  const nextForConv: ChatTurnOverrides = { ...current };
  for (const k of CHAT_SCOPED_KEYS) {
    if (k in patch && patch[k] !== undefined) {
      (nextForConv as any)[k] = patch[k];
    }
  }
  return { ...overridesMap, [key]: nextForConv };
}

export function splitSettingsPatch(
  patch: Partial<GlobalSettings>,
): { chatPatch: ChatTurnOverrides; globalPatch: Partial<GlobalSettings> } {
  const chatPatch: ChatTurnOverrides = {};
  const globalPatch: Partial<GlobalSettings> = {};
  const chatSet = new Set<string>(CHAT_SCOPED_KEYS);
  for (const [k, v] of Object.entries(patch)) {
    if (v === undefined) continue;
    if (chatSet.has(k)) {
      (chatPatch as any)[k] = v;
    } else {
      (globalPatch as any)[k] = v;
    }
  }
  return { chatPatch, globalPatch };
}

export function getUnsavedSettingKeys(
  draft: GlobalSettings,
  baseline: GlobalSettings,
): (keyof GlobalSettings)[] {
  const keys = new Set<keyof GlobalSettings>([
    ...(Object.keys(draft) as (keyof GlobalSettings)[]),
    ...(Object.keys(baseline) as (keyof GlobalSettings)[]),
  ]);
  const changed: (keyof GlobalSettings)[] = [];
  for (const k of keys) {
    if (k === 'has_api_key' || k === 'api_key_masked') continue;
    if ((draft as any)[k] !== (baseline as any)[k]) {
      changed.push(k);
    }
  }
  return changed;
}
