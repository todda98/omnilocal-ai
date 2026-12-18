import { useCallback, useMemo, useState } from 'react';
import type { GlobalSettings } from '../types';
import { getServerBaseUrl, makeGetApi } from '../lib/server';
import {
  applyChatOverridePatch,
  chatOverrideKeyFor,
  DRAFT_CONV_KEY,
  getUnsavedSettingKeys,
  loadChatOverridesMap,
  persistChatOverridesMap,
  resolveChatSettings,
  type ChatOverridesMap,
  type ChatTurnOverrides,
} from '../lib/settingsRegistry';

const DEFAULT_SETTINGS: GlobalSettings = {
  temperature: 0.7,
  max_tokens: 4096,
  context_window: 51200,
  reasoning_effort: 'medium',
  web_search: 'off',
  agent_mode: 'on',
  agent_access_level: 'full',
  pc_control: 'off',
  memory_enabled: 'on',
  memory_v2_live: 'on',
  mcp_lazy_tools: 'auto',
  tts_voice: 'edge:it-IT-IsabellaNeural',
  voice_language: 'it',
  voice_engine: 'pipeline',
  omni_model: 'Qwen/Qwen2.5-Omni-3B',
  omni_speaker: 'edge:it-IT-IsabellaNeural',
  autoload_on_startup: 'off',
  llm_provider: 'local',
  api_provider_preset: 'openrouter',
  api_base_url: 'https://openrouter.ai/api/v1',
  api_key: '',
  api_model: '',
  strata_url: '',
  strata_api_key: '',
  strata_model: '',
  restriction_level: 'uncensored',
  default_chat_model: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf',
  default_image_model: 'FLUX.2-klein-9B',
  default_device_target: 'server',
  loop_supervisor_mode: 'openrouter',
  computer_advisor_enabled: 'on',
  computer_advisor_provider: 'api',
  computer_agent_provider: 'auto',
  loop_worker_provider: 'auto',
  loop_max_corrections: 2,
  smart_router: 'off',
  persona: 'default',
};

export function useSettings() {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [serverUrl, setServerUrl] = useState<string>(getServerBaseUrl());
  const [settings, setSettings] = useState<GlobalSettings>(DEFAULT_SETTINGS);
  const [savedBaseline, setSavedBaseline] = useState<GlobalSettings>(DEFAULT_SETTINGS);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);
  const [chatOverrides, setChatOverrides] = useState<ChatOverridesMap>(() => loadChatOverridesMap());
  const [phoneFullAccess, setPhoneFullAccess] = useState<boolean>(() => {
    try {
      return Boolean((window as any).OmniLocalDevice?.hasFullStorageAccess?.());
    } catch {
      return false;
    }
  });

  const getApi = useMemo(() => makeGetApi(serverUrl), [serverUrl]);
  const unsavedKeys = useMemo(() => getUnsavedSettingKeys(settings, savedBaseline), [settings, savedBaseline]);
  const hasUnsavedChanges = unsavedKeys.length > 0;

  const refreshPhoneAccess = () => {
    try {
      if ((window as any).OmniLocalDevice?.hasFullStorageAccess) {
        setPhoneFullAccess(Boolean((window as any).OmniLocalDevice.hasFullStorageAccess()));
      }
    } catch {
      // ignore webview check
    }
  };

  const getChatSettings = useCallback(
    (convId: string | null | undefined) => resolveChatSettings(settings, chatOverrides, convId),
    [settings, chatOverrides],
  );

  const setChatOverride = useCallback((convId: string | null | undefined, patch: ChatTurnOverrides) => {
    setChatOverrides(prev => {
      const next = applyChatOverridePatch(prev, convId, patch);
      persistChatOverridesMap(next);
      return next;
    });
  }, []);

  const clearChatOverrides = useCallback((convId: string | null | undefined) => {
    const key = chatOverrideKeyFor(convId);
    setChatOverrides(prev => {
      if (!(key in prev)) return prev;
      const next = { ...prev };
      delete next[key];
      persistChatOverridesMap(next);
      return next;
    });
  }, []);

  const promoteDraftChatOverrides = useCallback((convId: string) => {
    if (!convId || !convId.trim()) return;
    setChatOverrides(prev => {
      const draft = prev[DRAFT_CONV_KEY];
      if (!draft || Object.keys(draft).length === 0) return prev;
      const next: ChatOverridesMap = { ...prev, [convId.trim()]: { ...(prev[convId.trim()] || {}), ...draft } };
      delete next[DRAFT_CONV_KEY];
      persistChatOverridesMap(next);
      return next;
    });
  }, []);

  const discardUnsavedSettings = useCallback(() => {
    setSettings(savedBaseline);
    setSaveError(null);
  }, [savedBaseline]);

  const fetchSettings = async (onLoadedDefaults?: {
    setSelectedModel?: (m: string) => void;
    setSelectedImageModel?: (m: string) => void;
    setDeviceTarget?: (t: 'server' | 'device' | 'hybrid') => void;
  }) => {
    try {
      const res = await fetch(getApi('/api/settings'));
      if (res.ok) {
        const data = await res.json();
        const loadedSettings: GlobalSettings = {
          temperature: parseFloat(data.temperature) || 0.7,
          max_tokens: parseInt(data.max_tokens) || 4096,
          context_window: parseInt(data.context_window) || 51200,
          reasoning_effort: data.reasoning_effort || 'medium',
          web_search: data.web_search || 'off',
          agent_mode: data.agent_mode || 'on',
          agent_access_level: data.agent_access_level === 'standard' ? 'standard' : 'full',
          pc_control: data.pc_control === 'on' ? 'on' : 'off',
          memory_enabled: data.memory_enabled === 'off' ? 'off' : 'on',
          memory_v2_live: data.memory_v2_live === 'off' ? 'off' : 'on',
          mcp_lazy_tools: (data.mcp_lazy_tools === 'on' || data.mcp_lazy_tools === 'off') ? data.mcp_lazy_tools : 'auto',
          tts_voice: data.tts_voice || 'edge:it-IT-IsabellaNeural',
          voice_language: data.voice_language || 'it',
          voice_engine: data.voice_engine === 'qwen_omni' ? 'qwen_omni' : 'pipeline',
          omni_model: data.omni_model || 'Qwen/Qwen2.5-Omni-3B',
          omni_speaker: data.omni_speaker || 'edge:it-IT-IsabellaNeural',
          autoload_on_startup: data.autoload_on_startup === 'on' ? 'on' : 'off',
          llm_provider: (data.llm_provider as any) || 'local',
          api_provider_preset: data.api_provider_preset || 'openrouter',
          api_base_url: data.api_base_url || 'https://openrouter.ai/api/v1',
          api_key: data.has_api_key === 'true' ? '__KEEP__' : '',
          api_model: data.api_model || '',
          strata_url: data.strata_url || '',
          strata_api_key: data.has_strata_api_key === 'true' ? '__KEEP__' : '',
          strata_model: data.strata_model || '',
          has_api_key: data.has_api_key || 'false',
          api_key_masked: data.api_key_masked || '',
          restriction_level: data.restriction_level || 'uncensored',
          default_chat_model: data.default_chat_model || 'Qwen3.8-27B-ABLITERATED-GGUF',
          default_image_model: data.default_image_model || 'FLUX.2-klein-9B',
          default_device_target: (data.default_device_target as any) || 'server',
          loop_supervisor_mode: data.loop_supervisor_mode === 'inbox' ? 'inbox' : 'openrouter',
          computer_advisor_enabled: data.computer_advisor_enabled === 'off' ? 'off' : 'on',
          computer_advisor_provider: (data.computer_advisor_provider === 'strata' || data.computer_advisor_provider === 'local') ? data.computer_advisor_provider : 'api',
          computer_agent_provider: (['local', 'strata', 'api'].includes(data.computer_agent_provider) ? data.computer_agent_provider : 'auto') as any,
          loop_worker_provider: (data.loop_worker_provider as any) || 'auto',
          loop_max_corrections: parseInt(data.loop_max_corrections) || 2,
          smart_router: data.smart_router === 'on' ? 'on' : 'off',
          persona: data.persona || 'default',
        };
        setSettings(loadedSettings);
        setSavedBaseline(loadedSettings);
        setSaveError(null);

        if (data.default_chat_model && onLoadedDefaults?.setSelectedModel) {
          onLoadedDefaults.setSelectedModel(data.default_chat_model);
        }
        if (data.default_image_model && onLoadedDefaults?.setSelectedImageModel) {
          onLoadedDefaults.setSelectedImageModel(data.default_image_model);
        }
        if (data.default_device_target && onLoadedDefaults?.setDeviceTarget) {
          onLoadedDefaults.setDeviceTarget(data.default_device_target as any);
        }
      }
    } catch (e) {
      console.error('Errore fetch settings:', e);
    }
  };

  const saveGlobalSettings = async (
    newSettings: GlobalSettings,
    ctx: {
      selectedModel: string;
      selectedImageModel: string;
      deviceTarget: 'server' | 'device' | 'hybrid';
      setSelectedModel: (m: string) => void;
      setSelectedImageModel: (m: string) => void;
      setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
      onAfterSave?: () => void;
    },
  ): Promise<{ ok: boolean; error?: string }> => {
    setSavingSettings(true);
    setSaveError(null);
    localStorage.setItem('omnilocal_server_url', serverUrl);

    try {
      const res = await fetch(getApi('/api/settings'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...newSettings,
          default_chat_model: newSettings.default_chat_model || ctx.selectedModel,
          default_image_model: newSettings.default_image_model || ctx.selectedImageModel,
          default_device_target: newSettings.default_device_target || ctx.deviceTarget,
        }),
      });
      const resJson = await res.json().catch(() => null);
      if (!res.ok) {
        const msg = resJson?.detail || `Errore salvataggio impostazioni (HTTP ${res.status}). Input mantenuto.`;
        setSaveError(msg);
        return { ok: false, error: msg };
      }

      if (newSettings.default_chat_model) {
        localStorage.setItem('omnilocal_default_chat_model', newSettings.default_chat_model);
        ctx.setSelectedModel(newSettings.default_chat_model);
      }
      if (newSettings.default_image_model) {
        localStorage.setItem('omnilocal_default_image_model', newSettings.default_image_model);
        ctx.setSelectedImageModel(newSettings.default_image_model);
      }
      if (newSettings.default_device_target) {
        localStorage.setItem('omnilocal_default_device_target', newSettings.default_device_target);
        ctx.setDeviceTarget(newSettings.default_device_target);
      }

      const saved = resJson?.settings;
      const committed: GlobalSettings = saved
        ? {
            ...newSettings,
            api_key: saved.has_api_key === 'true' ? '__KEEP__' : '',
            has_api_key: saved.has_api_key || 'false',
            api_key_masked: saved.api_key_masked || '',
            strata_api_key: saved.has_strata_api_key === 'true' ? '__KEEP__' : '',
          }
        : newSettings;
      setSettings(committed);
      setSavedBaseline(committed);
      setSettingsOpen(false);
      ctx.onAfterSave?.();
      return { ok: true };
    } catch (e: any) {
      const msg = e?.message ? `Server non raggiungibile (${e.message}). Input mantenuto.` : 'Errore di rete nel salvataggio.';
      setSaveError(msg);
      return { ok: false, error: msg };
    } finally {
      setSavingSettings(false);
    }
  };

  const quickToggleSetting = async (
    patch: Partial<GlobalSettings>,
    ctx: {
      selectedModel: string;
      selectedImageModel: string;
      deviceTarget: 'server' | 'device' | 'hybrid';
    },
  ) => {
    const updated: GlobalSettings = { ...settings, ...patch };
    setSettings(updated);
    try {
      const res = await fetch(getApi('/api/settings'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...updated,
          default_chat_model: updated.default_chat_model || ctx.selectedModel,
          default_image_model: updated.default_image_model || ctx.selectedImageModel,
          default_device_target: updated.default_device_target || ctx.deviceTarget,
        }),
      });
      const data = await res.json().catch(() => null);
      if (res.ok) {
        const saved = data?.settings;
        if (saved) {
          const synced = {
            ...updated,
            has_api_key: saved.has_api_key ?? updated.has_api_key,
            api_key_masked: saved.api_key_masked ?? updated.api_key_masked,
            api_key: saved.has_api_key === 'true' ? '__KEEP__' : updated.api_key,
          };
          setSettings(synced);
          setSavedBaseline(synced);
        } else {
          setSavedBaseline(updated);
        }
      }
    } catch {
      // ignore quick save error
    }
  };

  return {
    settingsOpen,
    setSettingsOpen,
    serverUrl,
    setServerUrl,
    getApi,
    settings,
    setSettings,
    savedBaseline,
    hasUnsavedChanges,
    unsavedKeys,
    saveError,
    setSaveError,
    discardUnsavedSettings,
    savingSettings,
    phoneFullAccess,
    setPhoneFullAccess,
    refreshPhoneAccess,
    chatOverrides,
    getChatSettings,
    setChatOverride,
    clearChatOverrides,
    promoteDraftChatOverrides,
    fetchSettings,
    saveGlobalSettings,
    quickToggleSetting,
  };
}
