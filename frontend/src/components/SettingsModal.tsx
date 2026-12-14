import React from 'react';
import {
  Code2,
  Globe,
  HardDrive,
  Lock,
  RefreshCw,
  Server,
  ShieldCheck,
  Sliders,
  Smartphone,
  Sparkles,
  Unlock,
  X,
} from 'lucide-react';
import type { GlobalSettings, ImageModel, ModelItem } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { getServerBaseUrl } from '../lib/server';
import { getApiToken, setApiToken } from '../lib/token';
import { AgentPermissionControls } from './AgentPermissionControls';

interface SettingsModalProps {
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
  serverUrl: string;
  setServerUrl: (url: string) => void;
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  models: ModelItem[];
  selectedModel: string;
  setSelectedModel: (id: string) => void;
  imageModels: ImageModel[];
  selectedImageModel: string;
  setSelectedImageModel: (id: string) => void;
  setMediaSteps: (n: number) => void;
  setMediaGuidance: (n: number) => void;
  deviceTarget: 'server' | 'device' | 'hybrid';
  setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
  serverGpuName: string;
  serverGpuVram: string;
  clientDevice: ClientHardwareInfo;
  scannedModels: any;
  scanningModels: boolean;
  onScanSystemModels: () => void;
  savingSettings: boolean;
  onSaveGlobalSettings: (s: GlobalSettings) => void;
  hostCaps: {
    os: string;
    arch: string;
    shell: string;
    workspace_root: string;
    worker_blocked: boolean;
  } | null;
  phoneFullAccess: boolean;
  setPhoneFullAccess: (v: boolean) => void;
}

export function SettingsModal({
  settingsOpen,
  setSettingsOpen,
  serverUrl,
  setServerUrl,
  settings,
  setSettings,
  models,
  selectedModel,
  setSelectedModel,
  imageModels,
  selectedImageModel,
  setSelectedImageModel,
  setMediaSteps,
  setMediaGuidance,
  deviceTarget,
  setDeviceTarget,
  serverGpuName,
  serverGpuVram,
  clientDevice,
  scannedModels,
  scanningModels,
  onScanSystemModels,
  savingSettings,
  onSaveGlobalSettings,
  hostCaps,
  phoneFullAccess,
  setPhoneFullAccess,
}: SettingsModalProps) {
  const [tokenDraft, setTokenDraft] = React.useState<string>(() => getApiToken());
  const [tokenSavedNotice, setTokenSavedNotice] = React.useState<string>('');
  if (!settingsOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/45 backdrop-blur-xs p-4">
      <div className="w-full max-w-lg rounded-2xl border border-[#E2DDD4] bg-white p-6 space-y-5 shadow-2xl overflow-y-auto max-h-[85vh]">
        <div className="flex items-center justify-between border-b border-[#E2DDD4] pb-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-5 w-5 text-blue-600" />
            <h3 className="font-semibold text-base text-zinc-900">
              Parametri Globali del Modello
            </h3>
          </div>
          <button
            onClick={() => setSettingsOpen(false)}
            className="p-1 text-zinc-500 hover:text-zinc-900 rounded-md"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* INDIRIZZO SERVER (PER APK MOBILE) */}
        <div className="space-y-1.5 p-3 rounded-xl bg-[#F7F5F0] border border-[#E2DDD4]">
          <label className="text-xs font-medium text-zinc-900 flex items-center gap-1.5">
            <Server className="h-3.5 w-3.5 text-emerald-600" />
            Indirizzo Server AI (Tailscale o LAN)
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={serverUrl}
              onChange={e => setServerUrl(e.target.value)}
              placeholder="http://127.0.0.1:8000"
              className="flex-1 bg-white border border-[#D6D0C4] rounded-lg px-2.5 py-1.5 text-xs text-zinc-900 font-mono outline-none"
            />
            <button
              type="button"
              onClick={() => setServerUrl(getServerBaseUrl())}
              className="px-2.5 py-1.5 rounded-lg bg-[#EFECE6] hover:bg-[#E5E0D6] text-[10px] text-zinc-700 font-medium"
            >
              Reset
            </button>
          </div>
          <p className="text-[10px] text-zinc-500">
            Inserisci l&apos;IP LAN o Tailscale dell&apos;host GPU (es. <code>http://&lt;ip-host&gt;:8000</code>).
          </p>
          <div className="pt-2 mt-1.5 border-t border-[#E2DDD4] space-y-1">
            <label className="text-[11px] font-medium text-zinc-800 flex items-center justify-between">
              <span>Token API Server (opzionale / per 401 da APK)</span>
              {tokenSavedNotice && <span className="text-[10px] text-emerald-700 font-semibold">{tokenSavedNotice}</span>}
            </label>
            <div className="flex gap-2">
              <input
                type="password"
                value={tokenDraft}
                onChange={e => setTokenDraft(e.target.value)}
                placeholder="Incolla OMNILOCAL_API_TOKEN (se attivo)"
                className="flex-1 bg-white border border-[#D6D0C4] rounded-lg px-2.5 py-1.5 text-xs text-zinc-900 font-mono outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  setApiToken(tokenDraft);
                  setTokenSavedNotice('Salvato');
                  setTimeout(() => setTokenSavedNotice(''), 2000);
                }}
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 text-[10px] text-white font-medium cursor-pointer"
              >
                Salva Token
              </button>
            </div>
          </div>
        </div>

        {/* SELEZIONE MODELLI PREDEFINITI & GESTIONE MANUALE */}
        <div className="space-y-3 p-3.5 rounded-xl bg-blue-50/70 border border-blue-200">
          <div className="flex items-center justify-between border-b border-blue-200/80 pb-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-blue-600" />
              <span className="text-xs font-semibold text-zinc-900">Modelli Predefiniti & Selezione Manuale</span>
            </div>
            <span className="text-[10px] text-blue-700 font-mono font-medium">Persistente</span>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-zinc-800 flex items-center justify-between">
              <span>💬 Modello Chat & Vision Predefinito:</span>
              <span className="text-[10px] text-zinc-500">{models.length} disponibili</span>
            </label>
            <select
              value={settings.default_chat_model || selectedModel}
              onChange={e => {
                const val = e.target.value;
                setSettings({ ...settings, default_chat_model: val });
                setSelectedModel(val);
              }}
              className="w-full bg-white border border-[#D6D0C4] rounded-xl px-3 py-2 text-xs text-zinc-900 focus:outline-none focus:border-blue-600 cursor-pointer"
            >
              {models.map(m => (
                <option key={m.id} value={m.id}>
                  {m.name} {m.id === (settings.default_chat_model || selectedModel) ? '⭐ (Predefinito)' : ''}
                </option>
              ))}
            </select>
            <p className="text-[10px] text-zinc-500">
              Modello linguistico principale che verrà caricato automaticamente per tutte le nuove chat.
            </p>
          </div>

          <div className="space-y-1 pt-1 border-t border-blue-200/80">
            <label className="text-xs font-medium text-zinc-800 flex items-center justify-between">
              <span>🎨 Modello Immagini / Diffusione Predefinito:</span>
              <span className="text-[10px] text-blue-700">{imageModels.length} disponibili</span>
            </label>
            <select
              value={settings.default_image_model || selectedImageModel}
              onChange={e => {
                const val = e.target.value;
                setSettings({ ...settings, default_image_model: val });
                setSelectedImageModel(val);
                const found = imageModels.find(m => m.id === val);
                if (found) {
                  setMediaSteps(found.default_steps);
                  setMediaGuidance(found.default_guidance);
                }
              }}
              className="w-full bg-white border border-[#D6D0C4] rounded-xl px-3 py-2 text-xs text-blue-800 font-medium focus:outline-none focus:border-blue-600 cursor-pointer"
            >
              {imageModels.map(m => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.badge}) {m.id === (settings.default_image_model || selectedImageModel) ? '⭐ (Predefinito)' : ''}
                </option>
              ))}
            </select>
            <p className="text-[10px] text-zinc-500">
              Modello artistico primario selezionato nello Studio Immagini (Qwen-Image 2.1, Krea 2 o safetensors locali).
            </p>
          </div>
        </div>

        {/* 1. TEMPERATURA */}
        <div className="space-y-1.5">
          <div className="flex justify-between text-xs font-medium">
            <span className="text-zinc-900">Temperatura (Creatività vs Precisione)</span>
            <span className="text-blue-600 font-mono font-semibold">{settings.temperature}</span>
          </div>
          <input
            type="range"
            min="0.0"
            max="1.5"
            step="0.05"
            value={settings.temperature}
            onChange={e => setSettings({ ...settings, temperature: parseFloat(e.target.value) })}
            className="w-full accent-blue-600 cursor-pointer"
          />
          <div className="flex justify-between text-[10px] text-zinc-500">
            <span>0.0 (Deterministico / Codice)</span>
            <span>0.7 (Bilanciato)</span>
            <span>1.5 (Molto creativo)</span>
          </div>
        </div>

        {/* 2. LIVELLO DI RAGIONAMENTO (THINKING EFFORT) */}
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-zinc-900 flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-blue-600" />
            Livello di Ragionamento (Processo di Pensiero)
          </label>
          <div className="grid grid-cols-4 gap-2">
            {(['off', 'low', 'medium', 'high'] as const).map(effort => (
              <button
                key={effort}
                type="button"
                onClick={() => setSettings({ ...settings, reasoning_effort: effort })}
                className={`px-2 py-2 rounded-xl text-xs font-medium border transition-colors ${
                  settings.reasoning_effort === effort
                    ? 'bg-blue-600/10 text-blue-700 border-blue-600/40 font-semibold'
                    : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600 hover:text-zinc-900'
                }`}
              >
                {effort === 'off' && 'Spento'}
                {effort === 'low' && 'Basso'}
                {effort === 'medium' && 'Medio'}
                {effort === 'high' && 'Profondo'}
              </button>
            ))}
          </div>
        </div>

        {/* 3. FINESTRA DI CONTESTO & MAX TOKENS */}
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-zinc-900">
            Lunghezza Massima Risposta (Max Tokens)
          </label>
          <select
            value={settings.max_tokens}
            onChange={e => setSettings({ ...settings, max_tokens: parseInt(e.target.value) })}
            className="w-full bg-[#F7F5F0] border border-[#E2DDD4] rounded-xl px-3 py-2 text-xs text-zinc-900 focus:outline-none focus:border-blue-600"
          >
            <option value={2048}>2.048 token (Breve e compatto)</option>
            <option value={4096}>4.096 token (Standard raccomandato)</option>
            <option value={8192}>8.192 token (Risposte lunghe e dettagliate)</option>
            <option value={16384}>16.384 token (Generazione codice esteso)</option>
          </select>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-zinc-900 flex items-center justify-between">
            <span>Finestra di Contesto (Context Window)</span>
            <span className="text-[10px] font-mono text-blue-700 font-semibold">{Math.round((settings.context_window || 51200) / 1024)}K token</span>
          </label>
          <select
            value={settings.context_window || 51200}
            onChange={e => setSettings({ ...settings, context_window: parseInt(e.target.value) })}
            className="w-full bg-[#F7F5F0] border border-[#E2DDD4] rounded-xl px-3 py-2 text-xs text-zinc-900 focus:outline-none focus:border-blue-600"
          >
            <option value={16384}>16.384 token (~16K • Leggero)</option>
            <option value={32768}>32.768 token (~32K • Bilanciato)</option>
            <option value={51200}>51.200 token (~50K • Consigliato)</option>
            <option value={65536}>65.536 token (~64K • Lungo)</option>
            <option value={98304}>98.304 token (~96K • Extra)</option>
            <option value={131072}>131.072 token (~128K • Massimo)</option>
          </select>
        </div>

        {/* 4. ACCESSO A INTERNET (WEB SEARCH) */}
        <div className="flex items-center justify-between p-3 rounded-xl bg-[#F7F5F0] border border-[#E2DDD4]">
          <div className="space-y-0.5">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-900">
              <Globe className="h-4 w-4 text-blue-600" />
              Accesso a Internet in tempo reale
            </div>
            <p className="text-[11px] text-zinc-600">
              Cerca informazioni web recenti prima di rispondere.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setSettings({ ...settings, web_search: settings.web_search === 'on' ? 'off' : 'on' })}
            className={`w-12 h-6 rounded-full transition-colors relative p-0.5 ${
              settings.web_search === 'on' ? 'bg-blue-600' : 'bg-[#D6D0C4]'
            }`}
          >
            <div
              className={`w-5 h-5 rounded-full bg-white shadow-xs transition-transform ${
                settings.web_search === 'on' ? 'translate-x-6' : 'translate-x-0'
              }`}
            />
          </button>
        </div>

        {/* 4-BIS. MODALITÀ AGENTE PC UNIVERSALE */}
        <AgentPermissionControls
          settings={settings}
          setSettings={setSettings}
          hostCaps={hostCaps}
          phoneFullAccess={phoneFullAccess}
          setPhoneFullAccess={setPhoneFullAccess}
        />

        {/* 5. LIVELLI DI RESTRIZIONE & MODALITÀ */}
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-zinc-900 flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Livello di Restrizione & Modalità
          </label>
          <div className="space-y-2">
            {[
              {
                id: 'uncensored',
                title: 'Libero / Uncensored (Consigliato per Qwen)',
                desc: 'Nessun rifiuto morale o censura non necessaria.',
                icon: Unlock,
              },
              {
                id: 'coder',
                title: 'Senior Coder & Reverse Engineering',
                desc: 'Focalizzato su architettura software e codice pulito.',
                icon: Code2,
              },
              {
                id: 'helpful',
                title: 'Assistente Standard',
                desc: 'Tono amichevole, strutturato e rassicurante.',
                icon: Lock,
              },
            ].map(item => {
              const IconComp = item.icon;
              return (
                <div
                  key={item.id}
                  onClick={() => setSettings({ ...settings, restriction_level: item.id as any })}
                  className={`p-3 rounded-xl border cursor-pointer transition-colors flex items-start gap-3 ${
                    settings.restriction_level === item.id
                      ? 'bg-blue-600/8 border-blue-600/40 text-zinc-900'
                      : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600 hover:text-zinc-900'
                  }`}
                >
                  <IconComp className={`h-4 w-4 mt-0.5 shrink-0 ${settings.restriction_level === item.id ? 'text-blue-600' : 'text-zinc-500'}`} />
                  <div>
                    <div className="text-xs font-medium text-zinc-900">{item.title}</div>
                    <div className="text-[10px] text-zinc-500">{item.desc}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* SELEZIONE TARGET ESECUZIONE IBRIDA (SERVER VS TELEFONO) */}
        <div className="space-y-2 pt-2 border-t border-[#E2DDD4]">
          <label className="text-xs font-semibold text-zinc-800 flex items-center gap-1.5">
            <Smartphone className="h-4 w-4 text-blue-600" />
            Target Architettura Ibrida (Edge vs Server):
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <div
              onClick={() => setDeviceTarget('server')}
              className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'server'
                  ? 'bg-blue-600/10 border-blue-600/40 text-zinc-900 shadow-2xs'
                  : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600 hover:text-zinc-900'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Server className="h-4 w-4 text-blue-600" />
                <span className="text-xs font-semibold">🖥️ Server GPU</span>
              </div>
              <span className="text-[10px] text-zinc-500">{serverGpuName} ({serverGpuVram}) per modelli pesanti</span>
            </div>

            <div
              onClick={() => setDeviceTarget('device')}
              className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'device'
                  ? 'bg-emerald-600/10 border-emerald-600/40 text-zinc-900 shadow-2xs'
                  : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600 hover:text-zinc-900'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Smartphone className="h-4 w-4 text-emerald-600" />
                <span className="text-xs font-semibold">📱 {clientDevice.name}</span>
              </div>
              <span className="text-[10px] text-zinc-500">100% Offline in RAM (Gemma 4B, Qwen 3B, SDXS)</span>
            </div>

            <div
              onClick={() => setDeviceTarget('hybrid')}
              className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'hybrid'
                  ? 'bg-amber-600/10 border-amber-600/40 text-zinc-900 shadow-2xs'
                  : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600 hover:text-zinc-900'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Sparkles className="h-4 w-4 text-amber-600" />
                <span className="text-xs font-semibold">⚡ Ibrido Intelligente</span>
              </div>
              <span className="text-[10px] text-zinc-500">Prompt sul dispositivo, elaborazione pesante su server</span>
            </div>
          </div>
        </div>

        {/* GESTIONE CARTELLE & AUTO-DISCOVERY MODELLI */}
        <div className="space-y-2 pt-2 border-t border-[#E2DDD4]">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-zinc-800 flex items-center gap-1.5">
              <HardDrive className="h-4 w-4 text-blue-600" />
              Auto-Discovery & Cartelle Modelli:
            </label>
            <button
              type="button"
              onClick={onScanSystemModels}
              disabled={scanningModels}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#EFECE6] hover:bg-[#E5E0D6] border border-[#D6D0C4] text-zinc-800 text-xs font-medium transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${scanningModels ? 'animate-spin text-blue-600' : ''}`} />
              <span>{scanningModels ? 'Scansione...' : 'Scansiona Dischi'}</span>
            </button>
          </div>

          <div className="bg-[#F7F5F0] rounded-xl p-3 border border-[#E2DDD4] text-xs space-y-2">
            <div className="text-[11px] text-zinc-600">
              💡 <strong className="text-zinc-900">Zero-Config Open Source:</strong> Il sistema scansiona automaticamente Hugging Face Hub, <code className="text-blue-700">MODELS_DIR</code> e <code className="text-blue-700">./models</code>.
            </div>

            {scannedModels && (
              <div className="space-y-1.5 pt-2 border-t border-[#E2DDD4]">
                <div className="flex justify-between text-[11px]">
                  <span className="text-zinc-600">Modelli Diffusione (Immagini):</span>
                  <span className="font-semibold text-blue-700">{scannedModels.diffusion_models?.length || 0} trovati</span>
                </div>
                <div className="flex justify-between text-[11px]">
                  <span className="text-zinc-600">Modelli Linguistici (LLM GGUF):</span>
                  <span className="font-semibold text-emerald-700">{scannedModels.llm_models?.length || 0} trovati</span>
                </div>
                <div className="flex justify-between text-[11px]">
                  <span className="text-zinc-600">VAE & Text Encoders:</span>
                  <span className="font-semibold text-zinc-800">{(scannedModels.vae_models?.length || 0) + (scannedModels.text_encoders?.length || 0)} pronti</span>
                </div>
              </div>
            )}

            <div className="text-[10px] text-zinc-500 pt-1">
              📱 <strong className="text-zinc-700">Auto-Scan {clientDevice.short}:</strong> Sul dispositivo puoi posizionare file <code className="text-zinc-700">.gguf</code> nella cartella Download o modelli per usarli direttamente offline.
            </div>
          </div>
        </div>

        {/* PULSANTI AZIONE MODALE */}
        <div className="flex justify-end gap-2 pt-2 border-t border-[#E2DDD4]">
          <button
            type="button"
            onClick={() => setSettingsOpen(false)}
            className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-600 hover:text-zinc-900 hover:bg-[#EFECE6] transition-colors"
          >
            Annulla
          </button>
          <button
            type="button"
            onClick={() => onSaveGlobalSettings(settings)}
            disabled={savingSettings}
            className="px-4 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold transition-colors shadow-xs"
          >
            {savingSettings ? 'Salvataggio...' : 'Applica a Tutte le Chat'}
          </button>
        </div>
      </div>
    </div>
  );
}
