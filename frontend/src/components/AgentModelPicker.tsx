import { useCallback, useEffect, useMemo, useState } from 'react';
import { RefreshCw, Search } from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { useI18n } from '../lib/i18n';
import type { LocalEngineItem, ModelItem, StrataInstance } from '../types';

export interface ProviderModelEntry {
  id: string;
  name: string;
  context_length?: number;
}

export interface AgentModelPickerProps {
  getApi: ApiUrlResolver;
  executionMode: 'local' | 'api';
  value: string;
  onChange: (nextModel: string) => void;
  localModels?: ModelItem[];
  strataInstances?: StrataInstance[];
  localEngines?: LocalEngineItem[];
  providerModels?: ProviderModelEntry[];
  apiModelDefault?: string;
  apiProviderPreset?: string;
}

export function formatAgentModelBadge(rawModel: string, localModels: ModelItem[] = []): string {
  const val = (rawModel || '').trim();
  if (!val) return '';
  if (val.startsWith('strata::')) {
    return val.slice('strata::'.length).trim();
  }
  if (val.startsWith('local_api::')) {
    const rest = val.slice('local_api::'.length);
    const parts = rest.split('::');
    return (parts[1] || parts[0] || val).trim();
  }
  const match = localModels.find(m => m.id === val);
  if (match?.name) {
    return match.name.replace(/\s*\([^)]*GB\)\s*$/i, '').trim();
  }
  const basename = val.split(/[\\/]/).pop() || val;
  return basename.replace(/\.gguf$/i, '');
}

function formatCtx(ctx?: number): string {
  if (!ctx || ctx <= 0) return '';
  if (ctx >= 1_000_000) return ` · ${(ctx / 1_000_000).toFixed(ctx % 1_000_000 === 0 ? 0 : 1)}M ctx`;
  if (ctx >= 1000) return ` · ${Math.round(ctx / 1000)}k ctx`;
  return ` · ${ctx} ctx`;
}

export function AgentModelPicker({
  getApi,
  executionMode,
  value,
  onChange,
  localModels: propLocalModels = [],
  strataInstances: propStrata = [],
  localEngines: propLocalEngines = [],
  providerModels: propProviderModels = [],
  apiModelDefault = '',
  apiProviderPreset = '',
}: AgentModelPickerProps) {
  const { L } = useI18n();

  const [fetchedLocalModels, setFetchedLocalModels] = useState<ModelItem[]>([]);
  const [fetchedStrata, setFetchedStrata] = useState<StrataInstance[]>([]);
  const [fetchedEngines, setFetchedEngines] = useState<LocalEngineItem[]>([]);
  const [fetchedApiModels, setFetchedApiModels] = useState<ProviderModelEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadNote, setLoadNote] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [manualMode, setManualMode] = useState(false);

  const effectiveLocalModels = fetchedLocalModels.length > 0 ? fetchedLocalModels : propLocalModels;
  const effectiveStrata = fetchedStrata.length > 0 ? fetchedStrata : propStrata;
  const effectiveEngines = fetchedEngines.length > 0 ? fetchedEngines : propLocalEngines;
  const effectiveApiModels = fetchedApiModels.length > 0 ? fetchedApiModels : propProviderModels;

  const refreshCatalog = useCallback(async () => {
    setLoading(true);
    setLoadNote('');
    try {
      if (executionMode === 'local') {
        const [modelsRes, provRes] = await Promise.allSettled([
          fetch(getApi('/api/models')),
          fetch(getApi('/api/providers/status')),
        ]);
        if (modelsRes.status === 'fulfilled' && modelsRes.value.ok) {
          const d = await modelsRes.value.json().catch(() => null);
          if (Array.isArray(d?.models)) {
            setFetchedLocalModels(d.models);
          }
        }
        if (provRes.status === 'fulfilled' && provRes.value.ok) {
          const d = await provRes.value.json().catch(() => null);
          if (Array.isArray(d?.strata_instances)) setFetchedStrata(d.strata_instances);
          if (Array.isArray(d?.local_engines)) setFetchedEngines(d.local_engines);
        }
      } else {
        const res = await fetch(getApi('/api/providers/test'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ provider: 'api' }),
        });
        const d = await res.json().catch(() => null);
        if (res.ok && d?.online && Array.isArray(d.models)) {
          setFetchedApiModels(d.models);
          if (d.models.length === 0) {
            setLoadNote(L('Provider connesso ma nessun modello restituito da /models.', 'Provider connected, but /models returned an empty list.'));
          }
        } else {
          setLoadNote(
            d?.error ||
              L(
                'Configura un provider API in Impostazioni → API e Provider per caricare la lista modelli.',
                'Configure an API provider in Settings → API & Providers to load available models.',
              ),
          );
        }
      }
    } catch {
      setLoadNote(L('Impossibile caricare la lista modelli dal server.', 'Unable to fetch the model list from the server.'));
    } finally {
      setLoading(false);
    }
  }, [executionMode, getApi, L]);

  // Auto-load catalog when switching mode or opening the editor if empty
  useEffect(() => {
    setSearchQuery('');
    setLoadNote('');
    if (executionMode === 'local') {
      if (propLocalModels.length === 0 && fetchedLocalModels.length === 0) {
        void refreshCatalog();
      } else if (propStrata.length === 0 && propLocalEngines.length === 0 && fetchedStrata.length === 0 && fetchedEngines.length === 0) {
        void refreshCatalog();
      }
    } else if (executionMode === 'api') {
      if (propProviderModels.length === 0 && fetchedApiModels.length === 0) {
        void refreshCatalog();
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [executionMode]);

  const ggufOptions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return effectiveLocalModels
      .filter(m => m.type !== 'llm_mobile')
      .filter(m => !q || m.name.toLowerCase().includes(q) || m.id.toLowerCase().includes(q))
      .map(m => ({
        value: m.id,
        label: `${m.name}${m.active ? ` · ${L('Attivo in GPU', 'Active on GPU')}` : ''}`,
      }));
  }, [effectiveLocalModels, searchQuery, L]);

  const localServerOptions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const out: Array<{ value: string; label: string }> = [];
    const seen = new Set<string>();

    for (const inst of effectiveStrata) {
      const mList = Array.isArray(inst.models) && inst.models.length > 0
        ? inst.models
        : inst.model_id
          ? [inst.model_id]
          : [];
      for (const mid of mList) {
        const val = `strata::${mid}`;
        if (seen.has(val)) continue;
        seen.add(val);
        const label = `Local Server (Strata) · ${mid}`;
        if (!q || label.toLowerCase().includes(q) || mid.toLowerCase().includes(q)) {
          out.push({ value: val, label });
        }
      }
    }

    for (const eng of effectiveEngines) {
      if (!eng.online) continue;
      if (eng.provider_type === 'strata') {
        for (const mid of eng.models || []) {
          const val = `strata::${mid}`;
          if (seen.has(val)) continue;
          seen.add(val);
          const label = `${eng.name} · ${mid}`;
          if (!q || label.toLowerCase().includes(q) || mid.toLowerCase().includes(q)) {
            out.push({ value: val, label });
          }
        }
      } else {
        for (const mid of eng.models || []) {
          const val = `local_api::${eng.base_url}::${mid}`;
          if (seen.has(val)) continue;
          seen.add(val);
          const label = `${eng.name} · ${mid}`;
          if (!q || label.toLowerCase().includes(q) || mid.toLowerCase().includes(q)) {
            out.push({ value: val, label });
          }
        }
      }
    }
    return out;
  }, [effectiveStrata, effectiveEngines, searchQuery]);

  const apiOptions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list: Array<{ value: string; label: string }> = [];
    const seen = new Set<string>();

    if (apiModelDefault && (!q || apiModelDefault.toLowerCase().includes(q))) {
      seen.add(apiModelDefault);
      list.push({
        value: apiModelDefault,
        label: `${apiModelDefault} (${L('predefinito provider', 'provider default')})`,
      });
    }

    for (const m of effectiveApiModels) {
      if (!m?.id || seen.has(m.id)) continue;
      const labelBase = m.name && m.name !== m.id ? `${m.name} (${m.id})` : m.id;
      const label = `${labelBase}${formatCtx(m.context_length)}`;
      if (q && !label.toLowerCase().includes(q) && !m.id.toLowerCase().includes(q)) continue;
      seen.add(m.id);
      list.push({ value: m.id, label });
    }
    return list;
  }, [effectiveApiModels, apiModelDefault, searchQuery, L]);

  const totalCount =
    executionMode === 'local'
      ? effectiveLocalModels.filter(m => m.type !== 'llm_mobile').length +
        localServerOptions.length
      : effectiveApiModels.length;

  const knownValues = useMemo(() => {
    const s = new Set<string>();
    if (executionMode === 'local') {
      ggufOptions.forEach(o => s.add(o.value));
      localServerOptions.forEach(o => s.add(o.value));
    } else {
      apiOptions.forEach(o => s.add(o.value));
    }
    return s;
  }, [executionMode, ggufOptions, localServerOptions, apiOptions]);

  const hasCustomUnlistedValue = Boolean(value && !knownValues.has(value));
  const showSearchBox = !manualMode && (executionMode === 'api' ? effectiveApiModels.length > 8 : totalCount > 8);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <label className="block text-[11px] font-medium text-zinc-700">
          {L('Modello specifico per questo agente (opzionale)', 'Dedicated model for this agent (optional)')}
        </label>
        <div className="flex items-center gap-1.5">
          {totalCount > 0 && (
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-600">
              {totalCount} {L('disponibili', 'available')}
            </span>
          )}
          <button
            type="button"
            onClick={() => void refreshCatalog()}
            disabled={loading}
            title={L('Aggiorna lista modelli disponibili', 'Refresh available models')}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-[10.5px] font-medium text-zinc-700 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
            {loading ? L('Carico…', 'Loading…') : L('Aggiorna', 'Refresh')}
          </button>
          <button
            type="button"
            onClick={() => setManualMode(m => !m)}
            className="px-2 py-0.5 rounded-full bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-[10.5px] font-medium text-zinc-600 cursor-pointer"
          >
            {manualMode ? L('Lista', 'List') : L('ID manuale', 'Manual ID')}
          </button>
        </div>
      </div>

      {showSearchBox && (
        <div className="relative">
          <Search className="h-3.5 w-3.5 text-zinc-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder={
              executionMode === 'api'
                ? L('Filtra modelli API (es. claude, gpt-4o, qwen, deepseek)...', 'Filter API models (e.g. claude, gpt-4o, qwen, deepseek)...')
                : L('Filtra modelli locali...', 'Filter local models...')
            }
            className="w-full pl-8 pr-3 py-1.5 rounded-xl border border-[#ECE9E2] bg-white text-xs text-zinc-900 outline-none focus:ring-2 focus:ring-[var(--ol-accent)]/30"
          />
        </div>
      )}

      {manualMode ? (
        <input
          type="text"
          value={value}
          onChange={e => onChange(e.target.value)}
          placeholder={
            executionMode === 'api'
              ? L('es. openai/gpt-4o-mini, anthropic/claude-3.7-sonnet, deepseek/...', 'e.g. openai/gpt-4o-mini, anthropic/claude-3.7-sonnet, deepseek/...')
              : L('Percorso GGUF oppure nome modello locale (vuoto = attivo)', 'GGUF path or local model name (empty = active)')
          }
          className="w-full px-3 py-2 rounded-xl border border-[#ECE9E2] bg-white text-xs text-zinc-900 font-mono outline-none"
        />
      ) : (
        <select
          value={value}
          onChange={e => onChange(e.target.value)}
          className="w-full px-3 py-2 rounded-xl border border-[#ECE9E2] bg-white text-xs text-zinc-900 cursor-pointer outline-none"
        >
          <option value="">
            {executionMode === 'api'
              ? apiModelDefault
                ? L(`Predefinito API (${apiModelDefault})`, `API Default (${apiModelDefault})`)
                : L('Modello API predefinito', 'Default API model')
              : L('Modello locale attivo (automatico)', 'Active local model (automatic)')}
          </option>

          {hasCustomUnlistedValue && (
            <option value={value}>
              {L('Attuale:', 'Current:')} {formatAgentModelBadge(value, effectiveLocalModels)}
            </option>
          )}

          {executionMode === 'local' ? (
            <>
              {ggufOptions.length > 0 && (
                <optgroup label={L('Modelli GGUF Locali (GPU / llama.cpp)', 'Local GGUF Models (GPU / llama.cpp)')}>
                  {ggufOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </optgroup>
              )}
              {localServerOptions.length > 0 && (
                <optgroup label={L('Server Locali Attivi (Magnitude / Strata / Ollama / LM Studio / vLLM)', 'Running Local Servers (Magnitude / Strata / Ollama / LM Studio / vLLM)')}>
                  {localServerOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </optgroup>
              )}
            </>
          ) : (
            apiOptions.length > 0 && (
              <optgroup
                label={
                  apiProviderPreset
                    ? `${L('Modelli Provider API', 'API Provider Models')} (${apiProviderPreset})`
                    : L('Modelli Provider API', 'API Provider Models')
                }
              >
                {apiOptions.map(opt => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </optgroup>
            )
          )}
        </select>
      )}

      {loadNote && (
        <p className="text-[11px] text-amber-700 leading-snug">{loadNote}</p>
      )}

      {!loading && !loadNote && executionMode === 'local' && ggufOptions.length === 0 && localServerOptions.length === 0 && (
        <p className="text-[11px] text-zinc-500">
          {L(
            'Nessun modello GGUF o server locale rilevato. Scarica un modello da Hub Modelli o avvia Magnitude / Ollama / LM Studio / Strata.',
            'No local GGUF or local server detected. Download a model from Model Hub or start Magnitude / Ollama / LM Studio / Strata.',
          )}
        </p>
      )}
    </div>
  );
}
