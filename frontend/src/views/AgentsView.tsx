import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  Brain,
  CalendarClock,
  ChevronDown,
  ChevronRight,
  Image as ImageIcon,
  Link2,
  Lock,
  MessageCircle,
  Mic,
  Play,
  Plug,
  Plus,
  RotateCcw,
  Send,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Upload,
  Volume2,
  Wand2,
  X,
} from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { EMPTY_AGENT_FORM, useAgents, type AgentFormState } from '../hooks/useAgents';
import { getPersonaColorTheme, PERSONA_COLOR_LIST } from '../lib/personaColors';
import { registerPreviewAudio, stopPreviewAudio, unlockSharedAudioSync } from '../lib/ttsPlayer';
import { VoiceManagerModal } from '../components/VoiceManagerModal';
import { HelpPopover } from '../components/HelpPopover';
import { AgentModelPicker, formatAgentModelBadge, type ProviderModelEntry } from '../components/AgentModelPicker';
import { useI18n } from '../lib/i18n';
import type { CustomAgent, LocalEngineItem, ModelItem, PersonaSpec, StrataInstance, VoiceStyleConfig } from '../types';

const DEFAULT_VOICE_STYLE: VoiceStyleConfig = {
  preset: 'naturale',
  humor: 20,
  speed: 1.0,
  audio_fx: 'none',
  timbre_only: false,
  temperature: 0.7,
  custom_instruct: '',
};

const VOICE_STYLE_PRESETS: Array<{
  id: VoiceStyleConfig['preset'];
  label: string;
  desc: string;
  defaults: VoiceStyleConfig;
}> = [
  {
    id: 'naturale',
    label: '🎙️ Naturale',
    desc: 'Equilibrato',
    defaults: { preset: 'naturale', humor: 20, speed: 1.0, audio_fx: 'none', timbre_only: false, temperature: 0.7, custom_instruct: '' },
  },
  {
    id: 'neutro',
    label: '🧊 Neutro / Asciutto',
    desc: 'Tono piatto, pragmatico e diretto',
    defaults: { preset: 'neutro', humor: 50, speed: 0.96, audio_fx: 'intercom', timbre_only: true, temperature: 0.5, custom_instruct: '' },
  },
  {
    id: 'serio',
    label: '🏛️ Serio',
    desc: 'Grave, posato, fermo',
    defaults: { preset: 'serio', humor: 0, speed: 0.92, audio_fx: 'warm', timbre_only: true, temperature: 0.55, custom_instruct: '' },
  },
  {
    id: 'ironico',
    label: '😏 Ironico',
    desc: 'Sarcasmo pacato (deadpan)',
    defaults: { preset: 'ironico', humor: 85, speed: 0.96, audio_fx: 'warm', timbre_only: true, temperature: 0.6, custom_instruct: '' },
  },
  {
    id: 'calmo',
    label: '😌 Calmo',
    desc: 'Lento e rilassato',
    defaults: { preset: 'calmo', humor: 10, speed: 0.88, audio_fx: 'warm', timbre_only: true, temperature: 0.55, custom_instruct: '' },
  },
  {
    id: 'energico',
    label: '⚡ Energico',
    desc: 'Carico stile coach',
    defaults: { preset: 'energico', humor: 25, speed: 1.08, audio_fx: 'crisp', timbre_only: false, temperature: 0.9, custom_instruct: '' },
  },
];

const normalizeUiVoiceStyle = (vs?: Partial<VoiceStyleConfig> | null): VoiceStyleConfig => {
  const merged = {
    ...DEFAULT_VOICE_STYLE,
    ...(vs || {}),
  };
  if (merged.preset === 'tars') merged.preset = 'neutro';
  return merged;
};

const DAY_LABELS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato', 'Domenica'];

function resizeAvatarFileToDataUrl(file: File, size = 192): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('Lettura immagine fallita.'));
    reader.onload = () => {
      const img = new window.Image();
      img.onerror = () => reject(new Error('Formato immagine non supportato.'));
      img.onload = () => {
        const minSide = Math.min(img.width, img.height);
        const sx = Math.max(0, (img.width - minSide) / 2);
        const sy = Math.max(0, (img.height - minSide) / 2);
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        if (!ctx) return reject(new Error('Canvas non disponibile.'));
        ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
        const out = canvas.toDataURL('image/webp', 0.85);
        resolve(out.startsWith('data:image/webp') ? out : canvas.toDataURL('image/jpeg', 0.85));
      };
      img.src = String(reader.result || '');
    };
    reader.readAsDataURL(file);
  });
}

const ACCESS_LABELS: Record<string, string> = {
  sandbox: 'Sandbox (sola lettura)',
  standard: 'Standard (protetto)',
  full: 'Completo (fidato)',
};

function scheduleLabel(agent: CustomAgent): string {
  if (agent.schedule === 'daily') return `Ogni giorno alle ${agent.schedule_time}`;
  if (agent.schedule === 'weekly') {
    return `${DAY_LABELS[agent.schedule_day % 7] ?? '?'} alle ${agent.schedule_time}`;
  }
  return 'Solo manuale';
}

function formatDateTime(iso: string | null): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

interface AgentMemoryEntry {
  id: string;
  domain: string;
  category: string;
  content: string;
  importance: number;
  updated_at: string;
}

function stripMdPreview(text: string): string {
  return (text || '')
    .replace(/^#{1,6}\s*/gm, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

function AgentMarkdown({ text }: { text: string }) {
  return (
    <div className="prose prose-sm max-w-none prose-zinc prose-headings:my-2 prose-headings:font-semibold prose-p:my-1.5 prose-ul:my-1.5 prose-ol:my-1.5 prose-li:my-0.5 prose-hr:my-2.5 prose-table:my-2 prose-th:px-2.5 prose-th:py-1.5 prose-th:bg-zinc-100 prose-th:text-left prose-th:text-xs prose-td:px-2.5 prose-td:py-1.5 prose-td:text-xs prose-td:border-t prose-td:border-zinc-200 break-words leading-relaxed">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          table: ({ children }) => (
            <div className="my-2 overflow-x-auto rounded-lg border border-zinc-200">
              <table className="min-w-full border-collapse text-xs">{children}</table>
            </div>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

const PRIMARY_PERSONAL_IDS = new Set(['salute', 'coach', 'casa', 'mail', 'jarvis']);

export function AgentsView({
  getApi,
  personas = [],
  onRefreshPersonas,
  onOpenPersonaInChat,
  onOpenConnections,
  editorRequestId = null,
  onEditorRequestHandled,
  models = [],
  strataInstances = [],
  localEngines = [],
  providerModelsList = [],
  apiModelDefault = '',
  apiProviderPreset = '',
  onUnreadChange,
}: {
  getApi: ApiUrlResolver;
  personas?: PersonaSpec[];
  onRefreshPersonas?: () => void;
  onOpenPersonaInChat?: (personaId: string) => void;
  onOpenConnections?: () => void;
  editorRequestId?: string | null;
  onEditorRequestHandled?: () => void;
  models?: ModelItem[];
  strataInstances?: StrataInstance[];
  localEngines?: LocalEngineItem[];
  providerModelsList?: ProviderModelEntry[];
  apiModelDefault?: string;
  apiProviderPreset?: string;
  onUnreadChange?: () => void;
}) {
  const { L, lang } = useI18n();
  const {
    agents,
    runs,
    loading,
    runningId,
    error,
    setError,
    saveAgent,
    toggleEnabled,
    deleteAgent,
    runAgent,
    chatAgentId,
    chatMessages,
    chatSending,
    openChat,
    closeChat,
    sendChat,
    clearChat,
    deleteRun,
    clearRuns,
    interactions,
    voiceOptions,
    fetchVoices,
    speakingMsgId,
    speakMessage,
  } = useAgents(getApi, onUnreadChange);

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<AgentFormState>(EMPTY_AGENT_FORM);
  const [saving, setSaving] = useState(false);
  const [expandedRunId, setExpandedRunId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState('');

  const DEFAULT_AGENT_RUNTIME = {
    execution_mode: 'auto' as 'auto' | 'local' | 'api' | 'cli',
    runtime_model: '',
    cli_preset: 'agy' as 'agy' | 'codex' | 'claude' | 'gemini' | 'aider' | 'noca' | 'custom',
    cli_command: '',
  };

  const normalizeUiRuntime = (raw: any) => ({
    execution_mode: (['auto', 'local', 'api', 'cli'].includes(raw?.execution_mode) ? raw.execution_mode : 'auto') as 'auto' | 'local' | 'api' | 'cli',
    runtime_model: String(raw?.runtime_model || ''),
    cli_preset: (['agy', 'codex', 'claude', 'gemini', 'aider', 'noca', 'custom'].includes(raw?.cli_preset) ? raw.cli_preset : 'agy') as 'agy' | 'codex' | 'claude' | 'gemini' | 'aider' | 'noca' | 'custom',
    cli_command: String(raw?.cli_command || ''),
  });

  const [cliCheckState, setCliCheckState] = useState<{ checking: boolean; installed?: boolean; binary?: string; path?: string | null; hint?: string }>({ checking: false });

  // Profili personali (Salute, Personal Trainer, Casa, Mail, ecc.)
  const [localPersonas, setLocalPersonas] = useState<PersonaSpec[]>(personas);
  const [showAllPersonas, setShowAllPersonas] = useState(false);
  const [editingPersona, setEditingPersona] = useState<PersonaSpec | null>(null);
  const [personaForm, setPersonaForm] = useState({
    label: '',
    description: '',
    prompt: '',
    local_only: false,
    auto_approve: false,
    color: 'zinc',
    voice: '',
    voice_style: { ...DEFAULT_VOICE_STYLE },
    runtime: { ...DEFAULT_AGENT_RUNTIME },
    avatar_url: '',
  });
  const [personaSaving, setPersonaSaving] = useState(false);
  const [personaImproving, setPersonaImproving] = useState(false);
  const [testingVoice, setTestingVoice] = useState(false);
  const [customImproving, setCustomImproving] = useState(false);
  const [improveNotice, setImproveNotice] = useState('');
  const [personaMemories, setPersonaMemories] = useState<AgentMemoryEntry[]>([]);
  const [memoriesLoading, setMemoriesLoading] = useState(false);
  const avatarInputRef = useRef<HTMLInputElement | null>(null);

  // VoiceDesign + Voice Cloning Studio inside agent editor
  const [voiceLabOpen, setVoiceLabOpen] = useState(false);
  const [voiceLabTab, setVoiceLabTab] = useState<'design' | 'clone'>('design');
  const [vdInstruct, setVdInstruct] = useState(
    'Deep resonant baritone male voice, strong energetic motivational coach, clear studio articulation',
  );
  const [vdSampleText, setVdSampleText] = useState(
    'Ciao! Oggi spingiamo forte ma con testa: dimmi come ti senti e partiamo.',
  );
  const [vdVoiceName, setVdVoiceName] = useState('');
  const [vdBusy, setVdBusy] = useState(false);
  const [vdPreviewUrl, setVdPreviewUrl] = useState('');
  const [vdLastBlob, setVdLastBlob] = useState<Blob | null>(null);
  const [vdLastMeta, setVdLastMeta] = useState<{ instruct: string; text: string } | null>(null);
  const [cloneName, setCloneName] = useState('');
  const [cloneMode, setCloneMode] = useState<'youtube' | 'file'>('youtube');
  const [cloneUrl, setCloneUrl] = useState('');
  const [cloneStartTime, setCloneStartTime] = useState('00:00');
  const [cloneDuration, setCloneDuration] = useState(10);
  const [cloneCleanAudio, setCloneCleanAudio] = useState(true);
  const [cloneRefText, setCloneRefText] = useState('');
  const [cloneFile, setCloneFile] = useState<File | null>(null);
  const [cloneBusy, setCloneBusy] = useState(false);
  const [cloneSampleUrl, setCloneSampleUrl] = useState('');
  const [voiceManagerOpen, setVoiceManagerOpen] = useState(false);
  const [testVoicePreviewUrl, setTestVoicePreviewUrl] = useState('');
  const [testSampleText, setTestSampleText] = useState(
    'Ciao, dimmi pure cosa dobbiamo analizzare oggi.',
  );

  const editingPersonaIdRef = useRef<string | null>(null);
  useEffect(() => {
    const nextId = editingPersona?.id || null;
    if (editingPersonaIdRef.current && editingPersonaIdRef.current !== nextId) {
      stopPreviewAudio();
    }
    editingPersonaIdRef.current = nextId;
  }, [editingPersona?.id]);

  useEffect(() => () => stopPreviewAudio(), []);

  useEffect(() => {
    if (personas && personas.length > 0) {
      setLocalPersonas(personas);
      return;
    }
    let cancelled = false;
    void fetch(getApi('/api/personas'))
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (!cancelled && d && Array.isArray(d.personas)) {
          setLocalPersonas(d.personas);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [personas, getApi]);

  const domainPersonas = localPersonas.filter(p =>
    p.id !== 'default' && (showAllPersonas || PRIMARY_PERSONAL_IDS.has(p.id)),
  );

  const loadPersonaMemories = async (personaId: string) => {
    setMemoriesLoading(true);
    try {
      const res = await fetch(getApi(`/api/personas/${encodeURIComponent(personaId)}/memories`));
      if (res.ok) {
        const data = await res.json();
        setPersonaMemories(Array.isArray(data.memories) ? data.memories : []);
      } else {
        setPersonaMemories([]);
      }
    } catch {
      setPersonaMemories([]);
    } finally {
      setMemoriesLoading(false);
    }
  };

  const openPersonaEditor = (p: PersonaSpec) => {
    setEditingPersona(p);
    setPersonaForm({
      label: p.label || p.id,
      description: p.description || '',
      prompt: p.prompt || '',
      local_only: Boolean(p.local_only),
      auto_approve: Boolean(p.auto_approve_tools),
      color: p.color || 'zinc',
      voice: p.voice || '',
      voice_style: normalizeUiVoiceStyle(p.voice_style),
      runtime: normalizeUiRuntime(p.runtime),
      avatar_url: p.avatar_url || '',
    });
    setImproveNotice('');
    setVoiceLabOpen(false);
    setVdVoiceName(`${(p.label || p.id).replace(/^[^\wÀ-ÿ]+\s*/, '').trim() || p.id} Voice`);
    setCloneName(`${(p.label || p.id).replace(/^[^\wÀ-ÿ]+\s*/, '').trim() || p.id} Clone`);
    setCloneFile(null);
    setCloneRefText('');
    setPersonaMemories([]);
    void loadPersonaMemories(p.id);
  };

  // Apertura editor richiesta dall'esterno (ingranaggio nel sottomenu Agenti
  // della sidebar): apre direttamente la gestione di quella persona.
  const editorRequestHandledRef = useRef<string | null>(null);
  useEffect(() => {
    if (!editorRequestId || editorRequestHandledRef.current === editorRequestId) return;
    const target = (localPersonas.length > 0 ? localPersonas : personas).find(p => p.id === editorRequestId);
    if (!target) return;
    editorRequestHandledRef.current = editorRequestId;
    openPersonaEditor(target);
    onEditorRequestHandled?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editorRequestId, localPersonas, personas]);

  const handleAvatarSelected = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const dataUrl = await resizeAvatarFileToDataUrl(file, 192);
      setPersonaForm(prev => ({ ...prev, avatar_url: dataUrl }));
      setImproveNotice('Avatar aggiornato — premi Salva profilo per applicarlo ovunque.');
    } catch (err: any) {
      setImproveNotice(err?.message || 'Impossibile leggere immagine avatar.');
    }
  };

  const persistAssignedVoiceToPersona = async (voiceId: string) => {
    if (!editingPersona || !voiceId) return;
    try {
      const pRes = await fetch(getApi(`/api/personas/${encodeURIComponent(editingPersona.id)}`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice: voiceId }),
      });
      if (pRes.ok) {
        const pData = await pRes.json().catch(() => null);
        if (Array.isArray(pData?.personas)) {
          setLocalPersonas(pData.personas);
        }
        if (pData?.persona) {
          setEditingPersona(pData.persona);
        }
        onRefreshPersonas?.();
      }
    } catch {
      // L'utente può comunque premere Salva profilo manualmente
    }
  };

  const handleVoiceDesignGenerate = async (saveNow: boolean) => {
    const cleanInstruct = vdInstruct.trim();
    const cleanText = vdSampleText.trim();
    if (vdBusy || !cleanInstruct || !cleanText) return;
    unlockSharedAudioSync();
    setVdBusy(true);
    const chosenSaveName = vdVoiceName.trim() || personaForm.label || 'VoiceDesign';
    const canReusePreview =
      saveNow &&
      vdLastBlob &&
      vdLastMeta &&
      vdLastMeta.instruct === cleanInstruct &&
      vdLastMeta.text === cleanText;

    setImproveNotice(
      canReusePreview
        ? `Salvataggio voce "${chosenSaveName}" in corso...`
        : 'Generazione VoiceDesign (1.7B) in corso (~10-20s)...',
    );
    try {
      if (canReusePreview && vdLastBlob) {
        const buf = await vdLastBlob.arrayBuffer();
        const qs = new URLSearchParams({
          name: chosenSaveName,
          ref_text: cleanText,
          source: 'voicedesign',
          instruct: cleanInstruct,
          clean_audio: 'false',
          duration: '15',
        });
        const res = await fetch(getApi(`/api/voice/custom-voices?${qs.toString()}`), {
          method: 'POST',
          headers: { 'Content-Type': 'audio/wav' },
          body: buf,
        });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data?.voice?.id) {
          throw new Error(data?.detail || `HTTP ${res.status}`);
        }
        await fetchVoices();
        setPersonaForm(prev => ({ ...prev, voice: data.voice.id }));
        await persistAssignedVoiceToPersona(data.voice.id);
        setImproveNotice(`Voce "${data.voice.name}" salvata e assegnata all'agente!`);
        return;
      }

      const res = await fetch(getApi('/api/voice/qwen3/design'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instruct: cleanInstruct,
          text: cleanText,
          language: 'it',
          save_name: saveNow ? chosenSaveName : '',
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.wav_b64) {
        throw new Error(data?.detail || `HTTP ${res.status}`);
      }
      const bin = atob(data.wav_b64);
      const arr = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      const blob = new Blob([arr], { type: 'audio/wav' });
      setVdLastBlob(blob);
      setVdLastMeta({ instruct: cleanInstruct, text: cleanText });
      const prevUrl = vdPreviewUrl;
      stopPreviewAudio();
      const url = URL.createObjectURL(blob);
      setVdPreviewUrl(url);
      if (prevUrl) setTimeout(() => URL.revokeObjectURL(prevUrl), 1500);
      if (!saveNow) {
        setImproveNotice('Anteprima generata! Se ti piace, premi "Salva & Assegna all\'agente".');
      }
      if (saveNow && data.saved_voice?.id) {
        await fetchVoices();
        setPersonaForm(prev => ({ ...prev, voice: data.saved_voice.id }));
        await persistAssignedVoiceToPersona(data.saved_voice.id);
        setImproveNotice(`Voce "${data.saved_voice.name}" salvata e assegnata all'agente!`);
      }
    } catch (e: any) {
      setImproveNotice(e?.message || 'Errore VoiceDesign Qwen3-TTS.');
    } finally {
      setVdBusy(false);
    }
  };

  const handleCloneVoice = async () => {
    if (cloneBusy || !cloneName.trim()) return;
    if (cloneMode === 'youtube' && !cloneUrl.trim()) return;
    if (cloneMode === 'file' && !cloneFile) return;

    unlockSharedAudioSync();
    setCloneBusy(true);
    setImproveNotice('');
    try {
      let data: any = null;
      if (cloneMode === 'youtube') {
        const res = await fetch(getApi('/api/voice/custom-voices/from-url'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            url: cloneUrl.trim(),
            name: cloneName.trim(),
            start_time: cloneStartTime.trim() || '0',
            duration: cloneDuration,
            ref_text: cloneRefText.trim(),
            clean_audio: cloneCleanAudio,
          }),
        });
        data = await res.json().catch(() => null);
        if (!res.ok || !data?.voice?.id) {
          throw new Error(data?.detail || `HTTP ${res.status}`);
        }
      } else if (cloneFile) {
        const buf = await cloneFile.arrayBuffer();
        const qs = new URLSearchParams({
          name: cloneName.trim(),
          ref_text: cloneRefText.trim(),
          start_time: cloneStartTime.trim() || '0',
          duration: String(cloneDuration),
          clean_audio: cloneCleanAudio ? 'true' : 'false',
        });
        const res = await fetch(getApi(`/api/voice/custom-voices?${qs.toString()}`), {
          method: 'POST',
          headers: { 'Content-Type': cloneFile.type || 'application/octet-stream' },
          body: buf,
        });
        data = await res.json().catch(() => null);
        if (!res.ok || !data?.voice?.id) {
          throw new Error(data?.detail || `HTTP ${res.status}`);
        }
        setCloneFile(null);
      }

      await fetchVoices();
      setPersonaForm(prev => ({ ...prev, voice: data.voice.id }));
      await persistAssignedVoiceToPersona(data.voice.id);
      if (!cloneRefText.trim() && data.voice.ref_text) {
        setCloneRefText(String(data.voice.ref_text));
      }

      try {
        const sRes = await fetch(getApi(`/api/voice/custom-voices/${encodeURIComponent(data.voice.id)}/sample`));
        if (sRes.ok) {
          const sBlob = await sRes.blob();
          if (cloneSampleUrl) URL.revokeObjectURL(cloneSampleUrl);
          setCloneSampleUrl(URL.createObjectURL(sBlob));
        }
      } catch {
        // Ignora errori secondari sull'anteprima clip
      }

      const clipTitle = data?.clip_meta?.title ? ` da "${String(data.clip_meta.title).slice(0, 42)}"` : '';
      setImproveNotice(`Campione "${data.voice.name}" estratto${clipTitle}, salvato e assegnato all'agente!`);
    } catch (e: any) {
      setImproveNotice(e?.message || 'Errore estrazione o clonazione voce.');
    } finally {
      setCloneBusy(false);
    }
  };

  const handleDeleteCustomVoice = async (voiceId: string) => {
    if (!voiceId.startsWith('clone:')) return;
    try {
      const res = await fetch(getApi(`/api/voice/custom-voices/${encodeURIComponent(voiceId)}`), {
        method: 'DELETE',
      });
      if (res.ok) {
        await fetchVoices();
        setPersonaForm(prev => (prev.voice === voiceId ? { ...prev, voice: '' } : prev));
        setImproveNotice('Voce custom rimossa.');
      }
    } catch {}
  };

  const handleTestPersonaVoice = async () => {
    if (testingVoice) return;
    stopPreviewAudio();
    setTestingVoice(true);
    setImproveNotice('Sintesi voce in corso (al 1° utilizzo carica il modello Qwen3-TTS sulla GPU)...');
    try {
      const sampleName = (personaForm.label || editingPersona?.id || 'OmniLocal').replace(/^[^\wÀ-ÿ]+\s*/, '').trim() || 'OmniLocal';
      const spokenText =
        testSampleText.trim() ||
        `Ciao, sono ${sampleName}. Questa è una prova della mia voce.`;
      const res = await fetch(getApi('/api/voice/tts'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: spokenText,
          voice: personaForm.voice || undefined,
          speed: personaForm.voice_style.speed || 1.0,
          voice_style: personaForm.voice_style,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const prevUrl = testVoicePreviewUrl;
      stopPreviewAudio();
      const url = URL.createObjectURL(blob);
      setTestVoicePreviewUrl(url);
      if (prevUrl) setTimeout(() => URL.revokeObjectURL(prevUrl), 1500);
      setImproveNotice('Anteprima vocale pronta!');
    } catch (e: any) {
      setImproveNotice(`Errore prova voce: ${e?.message || 'sintesi non riuscita.'}`);
    } finally {
      setTestingVoice(false);
    }
  };

  const handleImprovePersonaPrompt = async () => {
    if (!editingPersona || personaImproving) return;
    setPersonaImproving(true);
    setImproveNotice('');
    try {
      const res = await fetch(getApi('/api/personas/improve-prompt'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          persona_id: editingPersona.id,
          name: personaForm.label || editingPersona.id,
          description: personaForm.description,
          raw_prompt: personaForm.prompt,
          domain: editingPersona.domain,
          local_only: personaForm.local_only,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (data.improved_prompt) {
        setPersonaForm(prev => ({ ...prev, prompt: data.improved_prompt }));
        setImproveNotice(
          data.source === 'llm'
            ? `Prompt migliorato con ${data.model || 'LLM locale'} — rivedi e clicca Salva profilo.`
            : (data.notice || 'Prompt strutturato generato — rivedi e clicca Salva profilo.'),
        );
      }
    } catch (e: any) {
      setImproveNotice(e?.message || 'Impossibile migliorare il prompt ora.');
    } finally {
      setPersonaImproving(false);
    }
  };

  const handleSavePersonaProfile = async () => {
    if (!editingPersona || personaSaving) return;
    setPersonaSaving(true);
    try {
      const res = await fetch(getApi(`/api/personas/${encodeURIComponent(editingPersona.id)}`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(personaForm),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (Array.isArray(data.personas)) {
        setLocalPersonas(data.personas);
      }
      onRefreshPersonas?.();
      setEditingPersona(null);
    } catch (e: any) {
      setError(e?.message || 'Errore salvataggio profilo agente.');
    } finally {
      setPersonaSaving(false);
    }
  };

  const handleResetPersonaProfile = async () => {
    if (!editingPersona || personaSaving) return;
    setPersonaSaving(true);
    try {
      const res = await fetch(getApi(`/api/personas/${encodeURIComponent(editingPersona.id)}`), {
        method: 'DELETE',
      });
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.personas)) {
          setLocalPersonas(data.personas);
        }
        if (data.persona) {
          setPersonaForm({
            label: data.persona.label || data.persona.id,
            description: data.persona.description || '',
            prompt: data.persona.prompt || '',
            local_only: Boolean(data.persona.local_only),
            auto_approve: Boolean(data.persona.auto_approve_tools),
            color: data.persona.color || 'zinc',
            voice: data.persona.voice || '',
            voice_style: normalizeUiVoiceStyle(data.persona.voice_style),
            runtime: normalizeUiRuntime(data.persona.runtime),
            avatar_url: data.persona.avatar_url || '',
          });
          setEditingPersona(data.persona);
        }
        onRefreshPersonas?.();
        setImproveNotice('Profilo ripristinato ai valori predefiniti.');
      }
    } catch (e: any) {
      setError(e?.message || 'Errore ripristino profilo.');
    } finally {
      setPersonaSaving(false);
    }
  };

  const handleDeletePersonaMemory = async (memId: string) => {
    if (!editingPersona) return;
    try {
      const res = await fetch(
        getApi(`/api/personas/${encodeURIComponent(editingPersona.id)}/memories/${encodeURIComponent(memId)}`),
        { method: 'DELETE' },
      );
      if (res.ok) {
        setPersonaMemories(prev => prev.filter(m => m.id !== memId));
      }
    } catch {}
  };

  const handleImproveCustomPurpose = async () => {
    if (customImproving) return;
    setCustomImproving(true);
    try {
      const res = await fetch(getApi('/api/personas/improve-prompt'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: form.name.trim() || 'Agente Custom',
          description: form.purpose.trim(),
          raw_prompt: form.purpose.trim(),
          domain: 'global',
          local_only: form.access_level !== 'full',
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.improved_prompt) {
          setForm(f => ({ ...f, purpose: String(data.improved_prompt).slice(0, 2000) }));
        }
      }
    } finally {
      setCustomImproving(false);
    }
  };

  const openCreate = () => {
    setForm(EMPTY_AGENT_FORM);
    setEditingId(null);
    setFormOpen(true);
    setError('');
  };

  const openEdit = (agent: CustomAgent) => {
    setForm({
      name: agent.name,
      purpose: agent.purpose,
      tasks: (agent.tasks || []).join('\n'),
      schedule: agent.schedule,
      schedule_time: agent.schedule_time,
      schedule_day: agent.schedule_day,
      access_level: agent.access_level,
      voice: agent.voice || '',
      runtime: normalizeUiRuntime(agent.runtime),
    });
    setEditingId(agent.id);
    setFormOpen(true);
    setError('');
  };

  const handleSave = async () => {
    if (!form.name.trim()) {
      setError('Il nome è obbligatorio');
      return;
    }
    setSaving(true);
    const ok = await saveAgent(form, editingId);
    setSaving(false);
    if (ok) setFormOpen(false);
  };

  return (
    <div className="flex-1 overflow-y-auto pb-24 md:pb-8">
      <div className="max-w-3xl mx-auto px-4 pt-6">
        {/* Header */}
        <div className="flex items-center justify-between mb-5 gap-3">
          <div>
            <h1 className="text-xl font-semibold text-zinc-900 flex items-center gap-2">
              <Bot className="h-5 w-5 text-emerald-600" />
              {L('Agenti', 'Agents')}
            </h1>
            <p className="text-sm text-zinc-500 mt-1">
              {L('Assistenti personali per dominio, profili con prompt e memorie dedicate, e task schedulati.', 'Domain-isolated personal assistants with dedicated prompts, memories, voices, and scheduled tasks.')}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0 flex-wrap">
            {onOpenConnections && (
              <button
                type="button"
                onClick={onOpenConnections}
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-zinc-200 bg-white text-zinc-700 text-sm font-medium hover:bg-zinc-50 transition-colors cursor-pointer shrink-0"
              >
                <Plug className="h-4 w-4 text-emerald-600" />
                {L('Connessioni & MCP', 'Connections & MCP')}
              </button>
            )}
            <button
              type="button"
              onClick={() => setVoiceManagerOpen(true)}
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-zinc-200 bg-white text-zinc-700 text-sm font-medium hover:bg-zinc-50 transition-colors cursor-pointer shrink-0"
            >
              <Volume2 className="h-4 w-4 text-purple-600" />
              {L('Gestisci voci', 'Manage Voices')}
            </button>
            <button
              onClick={openCreate}
              className="flex items-center gap-1.5 px-4 py-2 rounded-full bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition-colors cursor-pointer shrink-0"
            >
              <Plus className="h-4 w-4" />
              {L('Nuovo agente', 'New Agent')}
            </button>
          </div>
        </div>

        {/* Agenti Personali per Dominio */}
        {localPersonas.length > 0 && (
          <div className="mb-8">
            <div className="flex items-center justify-between gap-2 mb-3">
              <div>
                <h2 className="text-sm font-semibold text-zinc-800 flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-purple-600" />
                  {L('Agenti Personali (Domini)', 'Personal Domain Agents')}
                </h2>
                <p className="text-[11px] text-zinc-500">
                  {L('Puoi modificare cosa fa ciascun agente, migliorare il prompt e gestirne le memorie. In chat puoi taggarli con', 'Customize each agent’s role, prompt, voice, runtime (Local / API / CLI) and memories. Tag them in chat with')}{' '}
                  <code className="font-mono bg-zinc-100 px-1 rounded">@salute</code>, <code className="font-mono bg-zinc-100 px-1 rounded">@coach</code>, <code className="font-mono bg-zinc-100 px-1 rounded">@casa</code>, <code className="font-mono bg-zinc-100 px-1 rounded">@mail</code>, <code className="font-mono bg-zinc-100 px-1 rounded">@jarvis</code> {L('o chiedere liberamente.', 'or ask naturally.')}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAllPersonas(v => !v)}
                className="text-xs px-3 py-1 rounded-full border border-zinc-200 bg-white hover:bg-zinc-50 text-zinc-700 shrink-0 cursor-pointer"
              >
                {showAllPersonas ? L('Solo principali', 'Primary only') : L('Mostra tutti', 'Show all')}
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {domainPersonas.map(p => {
                const theme = getPersonaColorTheme(p.color);
                const enPersona: Record<string, { label: string; desc: string }> = {
                  salute: { label: '🩺 Health', desc: 'Lab results, medical reports, Health Connect / fitness metrics and symptoms (100% local)' },
                  jarvis: { label: '⚡ Jarvis', desc: 'Full-permission master engineer: builds & maintains OmniLocal, internal apps (App Factory), PC control and agent coordination' },
                  maintainer: { label: '🛠️ OmniLocal Maintainer', desc: 'Alias of Jarvis for maintaining internal apps (App Factory)' },
                  coach: { label: '🏋️ Personal Trainer', desc: 'Workouts, training loads, fitness metrics, recovery and physical goals' },
                  casa: { label: '🏠 Home', desc: 'Smart home automation, devices, rooms and home routines' },
                  mail: { label: '✉️ Mail & Calendar', desc: 'Gmail/IMAP, Google Calendar, deadlines and email drafts (with send approval)' },
                  programmatore: { label: '💻 Coder', desc: 'Software engineering, debugging, refactoring and automated tests' },
                  ricercatore: { label: '🔬 Researcher', desc: 'Deep synthesis, fact-checking and structured reports' },
                };
                const locP = lang === 'en' && !p.customized ? enPersona[p.id] : undefined;
                return (
                  <div
                    key={p.id}
                    onClick={() => onOpenPersonaInChat?.(p.id)}
                    title={L('Apri la chat con questo agente', 'Open chat with this agent')}
                    className={`rounded-3xl border bg-white p-4 shadow-[0_1px_2px_rgba(16,16,16,0.04)] transition-all hover:border-zinc-300 flex flex-col justify-between gap-3 cursor-pointer ${theme.cardAccent}`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold ${theme.badge}`}>
                          {p.avatar_url ? (
                            <img src={p.avatar_url} alt={locP?.label || p.label} className="h-5 w-5 rounded-full object-cover shrink-0" />
                          ) : (
                            <span className={`h-2 w-2 rounded-full ${theme.swatch}`} />
                          )}
                          {locP?.label || p.label}
                        </span>
                        <div className="flex items-center gap-1">
                          {p.local_only && (
                            <span
                              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium"
                              title={L('100% Locale — bloccato su cloud esterni', '100% Local — external cloud calls blocked')}
                            >
                              <Lock className="h-2.5 w-2.5" />
                              {L('Locale', 'Local')}
                            </span>
                          )}
                          {p.auto_approve_tools && (
                            <span
                              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-medium"
                              title={L('Auto-approva i tool — niente conferme in chat', 'Auto-approve tools without chat confirmation')}
                            >
                              <ShieldCheck className="h-2.5 w-2.5" />
                              Auto
                            </span>
                          )}
                          {p.runtime?.execution_mode && p.runtime.execution_mode !== 'auto' && (
                            <span
                              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-[#F3F1EA] text-[var(--ol-accent)] border border-[#ECE9E2] font-semibold max-w-[180px] truncate"
                              title={`${L('Motore dedicato:', 'Dedicated runtime:')} ${p.runtime.execution_mode}${p.runtime.runtime_model ? ` · ${formatAgentModelBadge(p.runtime.runtime_model, models)}` : ''}`}
                            >
                              {p.runtime.execution_mode === 'cli'
                                ? `CLI · ${p.runtime.cli_preset || 'custom'}`
                                : p.runtime.execution_mode === 'api'
                                  ? `API${p.runtime.runtime_model ? ` · ${formatAgentModelBadge(p.runtime.runtime_model, models)}` : ''}`
                                  : `${L('Locale', 'Local')}${p.runtime.runtime_model ? ` · ${formatAgentModelBadge(p.runtime.runtime_model, models)}` : ' GPU'}`}
                            </span>
                          )}
                          {p.customized && (
                            <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-medium">
                              {L('Modificato', 'Customized')}
                            </span>
                          )}
                        </div>
                      </div>
                      <p className="text-xs text-zinc-700 mt-2">
                        {locP?.desc || p.description || L('Assistente specializzato di dominio', 'Specialized domain assistant')}
                      </p>
                      <div className="mt-1.5 flex items-center gap-2 text-[10.5px] text-zinc-400 font-mono flex-wrap">
                        <span>@{p.id}</span>
                        <span>•</span>
                        <span>{L('dominio:', 'domain:')} {p.domain}</span>
                        {p.voice && (
                          <>
                            <span>•</span>
                            <span className="inline-flex items-center gap-1 text-zinc-600">
                              <Volume2 className="h-3 w-3" />
                              {voiceOptions.find(v => v.id === p.voice)?.name || p.voice.split(':').pop()}
                            </span>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 pt-2 border-t border-zinc-100">
                      {onOpenPersonaInChat && (
                        <button
                          type="button"
                          onClick={() => onOpenPersonaInChat(p.id)}
                          className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-medium cursor-pointer"
                        >
                          <MessageCircle className="h-3.5 w-3.5" />
                          {L('Apri in Chat', 'Open in Chat')}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={e => { e.stopPropagation(); openPersonaEditor(p); }}
                        className="inline-flex items-center justify-center px-3 py-1.5 rounded-full border border-[#ECE9E2] bg-white hover:bg-[#F3F1EA] text-zinc-700 cursor-pointer"
                        title="Gestisci agente: memorie, stile, umore, voce, prompt"
                        aria-label={`Gestisci ${p.label}`}
                      >
                        <Settings className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <h2 className="text-sm font-semibold text-zinc-800 mb-3">{L('Agenti Schedulati & Custom', 'Scheduled & Custom Agents')}</h2>

        {error && (
          <div className="mb-4 px-4 py-2.5 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700 flex items-center justify-between">
            <span>{error}</span>
            <button onClick={() => setError('')} className="cursor-pointer" aria-label={L('Chiudi errore', 'Dismiss error')}>
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Lista agenti */}
        {loading && agents.length === 0 ? (
          <div className="text-sm text-zinc-500 py-8 text-center">{L('Carico agenti…', 'Loading agents…')}</div>
        ) : agents.length === 0 ? (
          <div className="text-center py-12 px-6 rounded-2xl border border-dashed border-zinc-300">
            <Bot className="h-8 w-8 mx-auto text-zinc-400 mb-3" />
            <p className="text-sm text-zinc-600 font-medium">{L('Nessun agente creato', 'No custom agents yet')}</p>
            <p className="text-xs text-zinc-500 mt-1">
              {L('Crea il tuo primo agente: dargli un nome, uno scopo e dei task da eseguire a mano o a orario fisso.', 'Create your first agent: give it a name, goal, and tasks to run manually or on a schedule.')}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {agents.map(agent => (
              <div
                key={agent.id}
                onClick={() => void openChat(agent.id)}
                title="Apri la chat con questo agente"
                className="rounded-3xl border border-zinc-200 bg-white p-4 shadow-[0_1px_2px_rgba(16,16,16,0.04)] hover:border-zinc-300 transition-colors cursor-pointer"
              >
                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-zinc-900">{agent.name}</span>
                      {(agent.unread_count || 0) > 0 && (
                        <span
                          className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-emerald-600 text-white font-semibold whitespace-nowrap"
                          title={L('Nuovi report o messaggi non letti', 'Unread reports or messages')}
                        >
                          <span className="h-1.5 w-1.5 rounded-full bg-white" />
                          {agent.unread_count} {L((agent.unread_count || 0) === 1 ? 'nuovo' : 'nuovi', 'new')}
                        </span>
                      )}
                      {!agent.enabled && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-100 text-zinc-500 font-medium whitespace-nowrap">
                          in pausa
                        </span>
                      )}
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 font-medium inline-flex items-center gap-1 whitespace-nowrap">
                        <CalendarClock className="h-3 w-3 shrink-0" />
                        {scheduleLabel(agent)}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-50 text-zinc-500 inline-flex items-center gap-1 whitespace-nowrap">
                        {agent.access_level === 'full' ? (
                          <ShieldAlert className="h-3 w-3 shrink-0 text-amber-600" />
                        ) : (
                          <ShieldCheck className="h-3 w-3 shrink-0 text-emerald-600" />
                        )}
                        {ACCESS_LABELS[agent.access_level] ?? agent.access_level}
                      </span>
                      {agent.voice && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 font-medium flex items-center gap-1">
                          <Volume2 className="h-3 w-3" />
                          {voiceOptions.find(v => v.id === agent.voice)?.label || agent.voice}
                        </span>
                      )}
                      {agent.runtime?.execution_mode && agent.runtime.execution_mode !== 'auto' && (
                        <span
                          className="text-[10px] px-2 py-0.5 rounded-full bg-[#F3F1EA] text-[var(--ol-accent)] border border-[#ECE9E2] font-semibold max-w-[180px] truncate"
                          title={`${L('Motore dedicato:', 'Dedicated runtime:')} ${agent.runtime.execution_mode}${agent.runtime.runtime_model ? ` · ${formatAgentModelBadge(agent.runtime.runtime_model, models)}` : ''}`}
                        >
                          {agent.runtime.execution_mode === 'api'
                            ? `API${agent.runtime.runtime_model ? ` · ${formatAgentModelBadge(agent.runtime.runtime_model, models)}` : ''}`
                            : `${L('Locale', 'Local')}${agent.runtime.runtime_model ? ` · ${formatAgentModelBadge(agent.runtime.runtime_model, models)}` : ' GPU'}`}
                        </span>
                      )}
                    </div>
                    {agent.purpose && (
                      <p className="text-sm text-zinc-600 mt-1.5 line-clamp-2">{stripMdPreview(agent.purpose)}</p>
                    )}
                    {agent.tasks && agent.tasks.length > 0 && (
                      <ul className="mt-2 space-y-0.5">
                        {agent.tasks.map((t, i) => (
                          <li key={i} className="text-xs text-zinc-500 truncate">
                            • {t}
                          </li>
                        ))}
                      </ul>
                    )}
                    <p className="text-[11px] text-zinc-400 mt-2">
                      Ultima esecuzione: {formatDateTime(agent.last_run_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 flex-wrap shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-zinc-100">
                    <button
                      onClick={() => void openChat(agent.id)}
                      className="relative flex items-center gap-1 px-3 py-1.5 rounded-full border border-emerald-200 text-emerald-700 text-xs font-medium hover:bg-emerald-50 transition-colors cursor-pointer"
                      title="Apri la chat con questo agente"
                    >
                      <MessageCircle className="h-3.5 w-3.5" />
                      Chat
                      {(agent.unread_count || 0) > 0 && (
                        <span className="h-2 w-2 rounded-full bg-emerald-500 ml-0.5" />
                      )}
                    </button>
                    <button
                      onClick={e => { e.stopPropagation(); void runAgent(agent.id); }}
                      disabled={runningId === agent.id}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-full bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50 transition-colors cursor-pointer"
                      title="Esegui ora"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {runningId === agent.id ? 'In corso…' : 'Esegui'}
                    </button>
                    <button
                      onClick={e => { e.stopPropagation(); void toggleEnabled(agent); }}
                      className="px-2.5 py-1.5 rounded-full text-xs font-medium border border-zinc-200 text-zinc-600 hover:bg-zinc-50 transition-colors cursor-pointer"
                      title={agent.enabled ? 'Metti in pausa' : 'Riattiva'}
                    >
                      {agent.enabled ? 'Pausa' : 'Riattiva'}
                    </button>
                    <button
                      onClick={e => { e.stopPropagation(); openEdit(agent); }}
                      className="p-1.5 rounded-full text-zinc-500 hover:bg-[#F3F1EA] hover:text-zinc-900 transition-colors cursor-pointer"
                      title="Gestisci agente"
                      aria-label={`Gestisci ${agent.name}`}
                    >
                      <Settings className="h-4 w-4" />
                    </button>
                    <button
                      onClick={e => { e.stopPropagation(); setConfirmDeleteId(agent.id); }}
                      className="p-1.5 rounded-full text-zinc-500 hover:bg-red-50 hover:text-red-600 transition-colors cursor-pointer"
                      title="Elimina"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {confirmDeleteId === agent.id && (
                  <div onClick={e => e.stopPropagation()} className="mt-3 flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-red-50 border border-red-200">
                    <span className="text-xs text-red-700">
                      Eliminare "{agent.name}"? Lo storico delle esecuzioni verrà rimosso.
                    </span>
                    <div className="flex gap-2">
                      <button
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-3 py-1 rounded-full text-xs border border-zinc-200 text-zinc-600 cursor-pointer"
                      >
                        Annulla
                      </button>
                      <button
                        onClick={() => {
                          void deleteAgent(agent.id);
                          setConfirmDeleteId(null);
                        }}
                        className="px-3 py-1 rounded-full text-xs bg-red-600 text-white cursor-pointer"
                      >
                        Elimina
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Storico esecuzioni */}
        <div className="mt-8">
          <div className="flex items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-zinc-700">{L('Storico esecuzioni', 'Execution history')}</h2>
            {runs.length > 0 && (
              <button
                type="button"
                onClick={() => void clearRuns()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] border border-zinc-200 text-zinc-500 hover:text-red-600 hover:border-red-200 hover:bg-red-50 transition-colors cursor-pointer"
                title={L('Elimina tutto lo storico esecuzioni', 'Clear all execution history')}
              >
                <Trash2 className="h-3 w-3" />
                {L('Svuota storico', 'Clear history')}
              </button>
            )}
          </div>
          {runs.length === 0 ? (
            <p className="text-xs text-zinc-500">{L('Nessuna esecuzione registrata.', 'No executions recorded.')}</p>
          ) : (
            <div className="space-y-2">
              {runs.map(run => {
                const agent = agents.find(a => a.id === run.agent_id);
                const expanded = expandedRunId === run.id;
                return (
                  <div key={run.id} className="rounded-xl border border-zinc-200 bg-white">
                    <div className="flex items-center gap-2 pr-2">
                      <button
                        onClick={() => setExpandedRunId(expanded ? null : run.id)}
                        className="flex-1 min-w-0 flex items-center gap-3 px-4 py-2.5 text-left cursor-pointer"
                      >
                        {expanded ? (
                          <ChevronDown className="h-4 w-4 text-zinc-400 shrink-0" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
                        )}
                        <span className="text-sm font-medium text-zinc-800 truncate">
                          {agent?.name ?? run.agent_id.slice(0, 8)}
                        </span>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
                            run.status === 'ok'
                              ? 'bg-emerald-50 text-emerald-700'
                              : run.status === 'error'
                                ? 'bg-red-50 text-red-700'
                                : 'bg-amber-50 text-amber-700'
                          }`}
                        >
                          {run.status === 'ok' ? 'completato' : run.status === 'error' ? 'errore' : 'in corso'}
                        </span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-50 text-zinc-500">
                          {run.trigger === 'schedule' ? 'pianificato' : 'manuale'}
                        </span>
                        <span className="text-[11px] text-zinc-400 ml-auto shrink-0">
                          {formatDateTime(run.started_at)}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void deleteRun(run.id)}
                        className="p-1.5 rounded-full text-zinc-400 hover:bg-red-50 hover:text-red-600 transition-colors cursor-pointer shrink-0"
                        title={L('Elimina questa esecuzione', 'Delete this execution')}
                        aria-label={L('Elimina esecuzione', 'Delete execution')}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    {expanded && (
                      <div className="px-4 pb-3">
                        <div className="text-xs text-zinc-700 bg-zinc-50 rounded-lg p-3 max-h-80 overflow-y-auto">
                          {run.output ? <AgentMarkdown text={run.output} /> : <span className="text-zinc-400">(nessun output)</span>}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Conversazioni tra agenti */}
        <div className="mt-8">
          <h2 className="text-sm font-semibold text-zinc-700 mb-1">Cosa si dicono</h2>
          <p className="text-[11px] text-zinc-500 mb-3">
            Quando un agente consulta un altro agente durante un task o una chat, lo scambio finisce qui.
          </p>
          {interactions.length === 0 ? (
            <p className="text-xs text-zinc-500">Nessuna conversazione tra agenti registrata.</p>
          ) : (
            <div className="space-y-2">
              {interactions.map(it => {
                const from = agents.find(a => a.id === it.from_agent);
                const to = agents.find(a => a.id === it.to_agent);
                return (
                  <div key={it.id} className="rounded-xl border border-zinc-200 bg-white px-4 py-3">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="font-semibold text-zinc-800">{from?.name ?? '?'}</span>
                      <span className="text-zinc-400">→</span>
                      <span className="font-semibold text-zinc-800">{to?.name ?? '?'}</span>
                      <span className="text-[10px] text-zinc-400 ml-auto shrink-0">
                        {formatDateTime(it.created_at)}
                      </span>
                    </div>
                    <p className="text-xs text-zinc-600 mt-1.5 whitespace-pre-wrap">
                      <span className="text-zinc-400">Domanda: </span>
                      {it.message}
                    </p>
                    <pre className="text-xs text-zinc-700 whitespace-pre-wrap bg-zinc-50 rounded-lg p-2.5 mt-1.5 max-h-40 overflow-y-auto">
                      {it.reply || '(nessuna risposta)'}
                    </pre>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Form crea/modifica */}
      {formOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg max-h-[85vh] overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-zinc-900">
                {editingId ? 'Modifica agente' : 'Nuovo agente'}
              </h2>
              <button
                onClick={() => setFormOpen(false)}
                className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer"
                aria-label="Chiudi"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Nome *</label>
                <input
                  value={form.name}
                  onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                  maxLength={80}
                  placeholder="Es. Assistente News"
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-medium text-zinc-600">Scopo / Prompt</label>
                  <button
                    type="button"
                    onClick={() => void handleImproveCustomPurpose()}
                    disabled={customImproving}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-purple-50 text-purple-700 hover:bg-purple-100 border border-purple-200 disabled:opacity-50 cursor-pointer"
                  >
                    <Sparkles className="h-3 w-3" />
                    {customImproving ? 'Miglioro…' : 'Migliora il prompt'}
                  </button>
                </div>
                <textarea
                  value={form.purpose}
                  onChange={e => setForm(f => ({ ...f, purpose: e.target.value }))}
                  maxLength={2000}
                  rows={3}
                  placeholder="Scrivi cosa deve fare questo agente, poi clicca 'Migliora il prompt' se vuoi rifinirlo."
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 resize-y"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">
                  Task (uno per riga — opzionale)
                </label>
                <textarea
                  value={form.tasks}
                  onChange={e => setForm(f => ({ ...f, tasks: e.target.value }))}
                  rows={4}
                  placeholder={'Cerca le notizie AI più importanti di oggi\nFai un riassunto in 5 punti\nSalva in memoria i punti chiave'}
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 resize-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-zinc-600 mb-1">Frequenza</label>
                  <select
                    value={form.schedule}
                    onChange={e =>
                      setForm(f => ({ ...f, schedule: e.target.value as AgentFormState['schedule'] }))
                    }
                    className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                  >
                    <option value="off">Solo manuale</option>
                    <option value="daily">Giornaliero</option>
                    <option value="weekly">Settimanale</option>
                  </select>
                </div>
                {form.schedule !== 'off' && (
                  <div>
                    <label className="block text-xs font-medium text-zinc-600 mb-1">Ora</label>
                    <input
                      type="time"
                      value={form.schedule_time}
                      onChange={e => setForm(f => ({ ...f, schedule_time: e.target.value }))}
                      className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white"
                    />
                  </div>
                )}
                {form.schedule === 'weekly' && (
                  <div>
                    <label className="block text-xs font-medium text-zinc-600 mb-1">Giorno</label>
                    <select
                      value={form.schedule_day}
                      onChange={e =>
                        setForm(f => ({ ...f, schedule_day: Number(e.target.value) }))
                      }
                      className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                    >
                      {DAY_LABELS.map((d, i) => (
                        <option key={i} value={i}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Livello di accesso</label>
                <select
                  value={form.access_level}
                  onChange={e =>
                    setForm(f => ({ ...f, access_level: e.target.value as AgentFormState['access_level'] }))
                  }
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                >
                  <option value="sandbox">Sandbox (sola lettura)</option>
                  <option value="standard">Standard (protetto)</option>
                  <option value="full">Completo (fidato)</option>
                </select>
                <p className="text-[11px] text-zinc-400 mt-1">
                  Sandbox e Standard usano solo strumenti sicuri in sola lettura; Completo (fidato) abilita anche comandi/script di analisi (es. aggregazioni Python su log/portafogli).
                </p>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Voce</label>
                <select
                  value={form.voice}
                  onChange={e => setForm(f => ({ ...f, voice: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                >
                  <option value="">Voce di sistema (predefinita)</option>
                  {voiceOptions.map(v => (
                    <option key={v.id} value={v.id}>
                      {v.label || v.name}
                      {v.downloaded === false ? ' (non scaricata)' : ''}
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-zinc-400 mt-1">
                  Voce usata quando ascolti i messaggi di questo agente nella chat.
                </p>
              </div>
              <div className="p-3 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] space-y-2.5">
                <div>
                  <label className="block text-xs font-semibold text-zinc-800">
                    {L('Motore & Modello dell\'Agente', 'Agent Engine & Model')}
                  </label>
                  <p className="text-[11px] text-zinc-500">
                    {L('Assegna un modello specifico o lascia Auto per seguire il motore attivo.', 'Assign a specific model or leave Auto to follow the active engine.')}
                  </p>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {(
                    [
                      { id: 'auto', title: 'Auto', sub: L('Segue la chat', 'Follows chat') },
                      { id: 'local', title: L('Locale GPU', 'Local GPU'), sub: 'GGUF / Local API' },
                      { id: 'api', title: L('API Esterna', 'External API'), sub: 'OpenRouter / API' },
                    ] as const
                  ).map(opt => {
                    const active = (form.runtime?.execution_mode || 'auto') === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() =>
                          setForm(f => ({
                            ...f,
                            runtime: { ...(f.runtime || DEFAULT_AGENT_RUNTIME), execution_mode: opt.id, runtime_model: '' },
                          }))
                        }
                        className={`p-2 rounded-xl border text-left transition-all cursor-pointer ${
                          active
                            ? 'ol-nav-active border-[var(--ol-accent)]'
                            : 'bg-white border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
                        }`}
                      >
                        <div className="text-xs font-semibold">{opt.title}</div>
                        <div className="text-[10px] opacity-75 mt-0.5 truncate">{opt.sub}</div>
                      </button>
                    );
                  })}
                </div>
                {(form.runtime?.execution_mode === 'local' || form.runtime?.execution_mode === 'api') && (
                  <AgentModelPicker
                    getApi={getApi}
                    executionMode={form.runtime.execution_mode}
                    value={form.runtime.runtime_model || ''}
                    onChange={nextModel =>
                      setForm(f => ({
                        ...f,
                        runtime: { ...(f.runtime || DEFAULT_AGENT_RUNTIME), runtime_model: nextModel },
                      }))
                    }
                    localModels={models}
                    strataInstances={strataInstances}
                    localEngines={localEngines}
                    providerModels={providerModelsList}
                    apiModelDefault={apiModelDefault}
                    apiProviderPreset={apiProviderPreset}
                  />
                )}
              </div>
            </div>

            <div className="flex justify-end gap-2 mt-5">
              <button
                onClick={() => setFormOpen(false)}
                className="px-4 py-2 rounded-full text-sm border border-zinc-300 text-zinc-600 hover:bg-zinc-50 cursor-pointer"
              >
                Annulla
              </button>
              <button
                onClick={() => void handleSave()}
                disabled={saving}
                className="px-4 py-2 rounded-full text-sm bg-emerald-600 text-white font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
              >
                {saving ? 'Salvo…' : 'Salva'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modale Editor Profilo & Memorie Agente */}
      {editingPersona && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-3 sm:p-4">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between gap-3 pb-3 border-b border-zinc-100">
              <div className="min-w-0">
                <div className="flex items-center gap-2.5 flex-wrap">
                  {personaForm.avatar_url ? (
                    <img
                      src={personaForm.avatar_url}
                      alt={personaForm.label || editingPersona.id}
                      className="h-10 w-10 rounded-full object-cover border border-zinc-200 shrink-0"
                    />
                  ) : (
                    <div className={`h-10 w-10 rounded-full flex items-center justify-center text-white text-sm font-bold shrink-0 ${getPersonaColorTheme(personaForm.color).swatch}`}>
                      {(personaForm.label || editingPersona.id).replace(/^[^\wÀ-ÿ]+\s*/, '').slice(0, 2).toUpperCase() || 'AI'}
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold ${getPersonaColorTheme(personaForm.color).badge}`}>
                        {personaForm.label || editingPersona.id}
                      </span>
                      <span className="text-[11px] font-mono text-zinc-400">
                        @{editingPersona.id} · dominio {editingPersona.domain}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                      <input
                        ref={avatarInputRef}
                        type="file"
                        accept="image/*"
                        onChange={e => void handleAvatarSelected(e)}
                        className="hidden"
                      />
                      <button
                        type="button"
                        onClick={() => avatarInputRef.current?.click()}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-zinc-200 bg-[#FBFAF7] hover:bg-[#F3F1EA] text-[11px] font-medium text-zinc-700 cursor-pointer"
                      >
                        <ImageIcon className="h-3 w-3" />
                        {personaForm.avatar_url ? 'Cambia Avatar' : 'Carica Avatar'}
                      </button>
                      {personaForm.avatar_url && (
                        <button
                          type="button"
                          onClick={() => setPersonaForm(prev => ({ ...prev, avatar_url: '' }))}
                          className="text-[11px] text-zinc-500 hover:text-red-600 cursor-pointer"
                        >
                          Rimuovi
                        </button>
                      )}
                    </div>
                  </div>
                </div>
                <p className="text-xs text-zinc-500 mt-1.5">
                  Personalizza nome proprio, avatar, colore in chat, voce e memorie del dominio.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEditingPersona(null)}
                className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer shrink-0"
                aria-label="Chiudi editor profilo"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">
                  Nome proprio dell&apos;agente (es. Marco, Sara)
                </label>
                <input
                  value={personaForm.label}
                  onChange={e => setPersonaForm(f => ({ ...f, label: e.target.value }))}
                  maxLength={60}
                  placeholder="Es. Marco"
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
                />
                <p className="text-[10.5px] text-zinc-400 mt-1">
                  In chat puoi chiamarlo con <code className="font-mono">@{editingPersona.id}</code> oppure col suo nome proprio!
                </p>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Colore tendina &amp; badge in chat</label>
                <div className="flex items-center gap-1.5 flex-wrap py-1">
                  {PERSONA_COLOR_LIST.map(c => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setPersonaForm(f => ({ ...f, color: c.id }))}
                      title={c.label}
                      className={`h-6 w-6 rounded-full ${c.swatch} cursor-pointer transition-transform ${
                        personaForm.color === c.id ? 'ring-2 ring-offset-2 ring-zinc-900 scale-110' : 'opacity-75 hover:opacity-100'
                      }`}
                    />
                  ))}
                </div>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-zinc-600 mb-1">Ruolo / Descrizione (cosa fa)</label>
              <input
                value={personaForm.description}
                onChange={e => setPersonaForm(f => ({ ...f, description: e.target.value }))}
                maxLength={400}
                placeholder="Es. Personal Trainer — allenamenti, carichi e recupero"
                className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
              />
            </div>

            <div className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] space-y-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div>
                  <span className="text-xs font-semibold text-zinc-900">Carattere &amp; Personalità dell&apos;Agente</span>
                  <p className="text-[11px] text-zinc-500">
                    Definisce come pensa e scrive l&apos;agente in chat; la voce ne segue il registro di conseguenza.
                  </p>
                </div>
                <span className="text-[10.5px] font-mono px-2 py-0.5 rounded-full bg-white border border-zinc-200 text-zinc-700">
                  Ironia {personaForm.voice_style.humor}%
                </span>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {VOICE_STYLE_PRESETS.map(p => {
                  const active = personaForm.voice_style.preset === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() =>
                        setPersonaForm(prev => ({
                          ...prev,
                          voice_style: { ...p.defaults, custom_instruct: prev.voice_style.custom_instruct || '' },
                        }))
                      }
                      title={p.desc}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium cursor-pointer transition-colors ${
                        active
                          ? 'bg-zinc-900 text-white shadow-xs'
                          : 'bg-white border border-zinc-300 text-zinc-700 hover:bg-zinc-50'
                      }`}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>

              <div>
                <div className="flex items-center justify-between text-[11px] font-medium text-zinc-700 mb-1">
                  <span>Livello di Ironia / Umorismo</span>
                  <span className="font-mono">{personaForm.voice_style.humor}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={personaForm.voice_style.humor}
                  onChange={e =>
                    setPersonaForm(prev => ({
                      ...prev,
                      voice_style: { ...prev.voice_style, humor: Number(e.target.value) },
                    }))
                  }
                  className="w-full accent-zinc-900 cursor-pointer"
                />
              </div>
            </div>

            {/* MOTORE & ESECUZIONE DEL SINGOLO AGENTE (AUTO / LOCALE / API / CLI) */}
            <div className="p-3.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] space-y-3">
              <div className="flex items-start justify-between gap-2 flex-wrap">
                <div>
                  <label className="block text-xs font-semibold text-zinc-800">Motore &amp; Esecuzione dell&apos;Agente</label>
                  <p className="text-[11px] text-zinc-500">
                    Scegli come vive questo agente: segue la chat, usa sempre un modello locale, chiama un&apos;API esterna o esegue un agente CLI locale.
                  </p>
                </div>
                <HelpPopover
                  title="Come funziona il Motore per singolo Agente"
                  summary="Ogni agente può avere un motore indipendente dagli altri: ad esempio @salute resta 100% locale su GPU, mentre @programmatore può usare una CLI sul PC o un'API esterna."
                  steps={[
                    'Auto: usa il modello che hai selezionato nella barra chat.',
                    'Locale GPU: forza l’esecuzione sul tuo PC (llama.cpp o Server Locale) per privacy massima.',
                    'API Esterna: usa il provider configurato in Impostazioni → API e Provider (bloccato se Privacy Lock 100% Locale è attivo).',
                    'Agente CLI: lancia un agente da riga di comando installato sul PC (es. agy, codex, claude, gemini, aider, noca). Prima installa la CLI nel terminale ed effettua il login una volta sola, poi premi "Verifica se installato".',
                  ]}
                  example={'# Esempio Antigravity CLI:\nagy -p {prompt}\n# Con permessi di modifica file nel progetto:\nagy -p --mode accept-edits {prompt}'}
                  note="Quando parli con questo agente in chat (@nome), OmniLocal esegue automaticamente il motore scelto qui."
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {(
                  [
                    { id: 'auto', title: 'Auto', sub: 'Segue la chat' },
                    { id: 'local', title: 'Locale GPU', sub: 'Strata / GGUF' },
                    { id: 'api', title: 'API Esterna', sub: personaForm.local_only ? 'Bloccato (Locale)' : 'Provider API' },
                    { id: 'cli', title: 'Agente CLI', sub: 'Codex / Claude / Custom' },
                  ] as const
                ).map(opt => {
                  const disabled = opt.id === 'api' && personaForm.local_only;
                  const active = personaForm.runtime.execution_mode === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      disabled={disabled}
                      onClick={() =>
                        setPersonaForm(prev => ({
                          ...prev,
                          runtime: {
                            ...prev.runtime,
                            execution_mode: opt.id,
                            runtime_model: prev.runtime.execution_mode === opt.id ? prev.runtime.runtime_model : '',
                          },
                        }))
                      }
                      className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                        active
                          ? 'ol-nav-active border-[var(--ol-accent)]'
                          : 'bg-white border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
                      }`}
                    >
                      <div className="text-xs font-semibold">{opt.title}</div>
                      <div className="text-[10px] opacity-75 mt-0.5 truncate">{opt.sub}</div>
                    </button>
                  );
                })}
              </div>

              {(personaForm.runtime.execution_mode === 'local' || personaForm.runtime.execution_mode === 'api') && (
                <AgentModelPicker
                  getApi={getApi}
                  executionMode={personaForm.runtime.execution_mode}
                  value={personaForm.runtime.runtime_model}
                  onChange={nextModel =>
                    setPersonaForm(prev => ({
                      ...prev,
                      runtime: { ...prev.runtime, runtime_model: nextModel },
                    }))
                  }
                  localModels={models}
                  strataInstances={strataInstances}
                  localEngines={localEngines}
                  providerModels={providerModelsList}
                  apiModelDefault={apiModelDefault}
                  apiProviderPreset={apiProviderPreset}
                />
              )}

              {personaForm.runtime.execution_mode === 'cli' && (
                <div className="space-y-2">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[11px] font-medium text-zinc-700 mb-1">Agente CLI</label>
                      <select
                        value={personaForm.runtime.cli_preset}
                        onChange={e => {
                          setCliCheckState({ checking: false });
                          setPersonaForm(prev => ({
                            ...prev,
                            runtime: { ...prev.runtime, cli_preset: e.target.value as any },
                          }));
                        }}
                        className="w-full px-3 py-2 rounded-xl border border-[#ECE9E2] bg-white text-xs text-zinc-900 cursor-pointer"
                      >
                        <option value="agy">Antigravity CLI (agy -p)</option>
                        <option value="codex">Codex CLI (codex exec)</option>
                        <option value="claude">Claude Code CLI (claude -p)</option>
                        <option value="gemini">Gemini CLI (gemini -p)</option>
                        <option value="aider">Aider CLI (aider --message)</option>
                        <option value="noca">NVIDIA NOCA (OpenShell Sandbox · noca run)</option>
                        <option value="custom">Comando personalizzato</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-zinc-700 mb-1">
                        Comando custom (opzionale, usa {'{prompt}'})
                      </label>
                      <input
                        type="text"
                        disabled={personaForm.runtime.cli_preset !== 'custom'}
                        value={personaForm.runtime.cli_command}
                        onChange={e => {
                          setCliCheckState({ checking: false });
                          setPersonaForm(prev => ({
                            ...prev,
                            runtime: { ...prev.runtime, cli_command: e.target.value },
                          }));
                        }}
                        placeholder="es. agy -p --mode accept-edits {prompt}"
                        className="w-full px-3 py-2 rounded-xl border border-[#ECE9E2] bg-white text-xs text-zinc-900 font-mono outline-none disabled:opacity-50"
                      />
                    </div>
                  </div>
                  <div className="flex items-center justify-between gap-2 flex-wrap pt-0.5">
                    <button
                      type="button"
                      disabled={cliCheckState.checking}
                      onClick={async () => {
                        setCliCheckState({ checking: true });
                        try {
                          const qs = new URLSearchParams({
                            preset: personaForm.runtime.cli_preset,
                            custom_cmd: personaForm.runtime.cli_command,
                          });
                          const r = await fetch(getApi(`/api/system/check-cli?${qs.toString()}`));
                          const d = await r.json().catch(() => ({}));
                          setCliCheckState({ checking: false, ...d });
                        } catch {
                          setCliCheckState({ checking: false, installed: false, hint: 'Impossibile contattare il server per la verifica.' });
                        }
                      }}
                      className="px-3 py-1 rounded-full bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-[11px] font-medium text-zinc-800 cursor-pointer"
                    >
                      {cliCheckState.checking ? 'Verifica nel PATH...' : 'Verifica se installato'}
                    </button>
                    {cliCheckState.installed !== undefined && (
                      <span
                        className={`text-[11px] flex-1 min-w-[180px] ${
                          cliCheckState.installed ? 'text-emerald-700 font-medium' : 'text-amber-800'
                        }`}
                      >
                        {cliCheckState.installed
                          ? `✓ Trovato: ${cliCheckState.path}`
                          : `⚠️ Non trovato nel PATH. ${cliCheckState.hint || ''}`}
                      </span>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200 space-y-3">
              <div>
                <label className="block text-xs font-semibold text-zinc-800 mb-1">Voce dell&apos;agente &amp; Resa Audio</label>
                <div className="flex items-center gap-1.5">
                  <select
                    value={personaForm.voice}
                    onChange={e => setPersonaForm(f => ({ ...f, voice: e.target.value }))}
                    className="flex-1 min-w-0 px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                  >
                    <option value="">Voce globale predefinita</option>
                    {voiceOptions.map(v => (
                      <option key={v.id} value={v.id}>
                        {v.label || v.name}
                        {v.downloaded === false ? ' (scarica al 1° uso)' : ''}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void handleTestPersonaVoice()}
                    disabled={testingVoice}
                    title="Ascolta la frase di prova con questa voce"
                    className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-zinc-300 bg-[#FBFAF7] hover:bg-[#F3F1EA] text-xs font-medium text-zinc-800 disabled:opacity-50 cursor-pointer shrink-0"
                  >
                    <Volume2 className="h-3.5 w-3.5" />
                    {testingVoice ? '…' : 'Prova'}
                  </button>
                  {personaForm.voice.startsWith('clone:') && (
                    <button
                      type="button"
                      onClick={() => void handleDeleteCustomVoice(personaForm.voice)}
                      title="Elimina questa voce custom"
                      className="p-2 rounded-xl border border-zinc-200 text-zinc-400 hover:text-red-600 cursor-pointer shrink-0"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-3 flex-wrap mt-1.5">
                  <button
                    type="button"
                    onClick={() => setVoiceLabOpen(v => !v)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-purple-700 hover:text-purple-900 cursor-pointer"
                  >
                    <Wand2 className="h-3 w-3" />
                    {voiceLabOpen ? 'Chiudi laboratorio voci' : '+ Crea / Clona voce'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setVoiceManagerOpen(true)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-600 hover:text-zinc-900 cursor-pointer"
                  >
                    <Volume2 className="h-3 w-3" />
                    Gestisci / nascondi voci
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-zinc-200">
                <div>
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-700 mb-1">
                    <span>Ritmo / Velocità</span>
                    <span className="font-mono">{personaForm.voice_style.speed.toFixed(2)}x</span>
                  </div>
                  <input
                    type="range"
                    min={0.8}
                    max={1.2}
                    step={0.02}
                    value={personaForm.voice_style.speed}
                    onChange={e =>
                      setPersonaForm(prev => ({
                        ...prev,
                        voice_style: { ...prev.voice_style, speed: Number(e.target.value) },
                      }))
                    }
                    className="w-full accent-zinc-900 cursor-pointer"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-zinc-700 mb-1">Resa Timbro Audio</label>
                  <select
                    value={personaForm.voice_style.audio_fx}
                    onChange={e =>
                      setPersonaForm(prev => ({
                        ...prev,
                        voice_style: { ...prev.voice_style, audio_fx: e.target.value },
                      }))
                    }
                    className="w-full px-2.5 py-1.5 rounded-lg border border-zinc-300 bg-white text-xs cursor-pointer"
                  >
                    <option value="none">Naturale (nessun filtro)</option>
                    <option value="warm">Caldo / Serio (bassi più pieni)</option>
                    <option value="intercom">Interfono / Sintetico</option>
                    <option value="crisp">Brillante / Coach</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <label className="flex items-center gap-2 text-[11px] text-zinc-800 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={Boolean(personaForm.voice_style.timbre_only)}
                    onChange={e =>
                      setPersonaForm(prev => ({
                        ...prev,
                        voice_style: { ...prev.voice_style, timbre_only: e.target.checked },
                      }))
                    }
                    className="accent-zinc-900"
                  />
                  <span>
                    <b>Solo timbro</b> (sulle voci clonate ignora la foga della clip YouTube)
                  </span>
                </label>

                <div>
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-700 mb-0.5">
                    <span>Espressività voce clonata (temp.)</span>
                    <span className="font-mono">{personaForm.voice_style.temperature.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0.45}
                    max={1.0}
                    step={0.05}
                    value={personaForm.voice_style.temperature}
                    onChange={e =>
                      setPersonaForm(prev => ({
                        ...prev,
                        voice_style: { ...prev.voice_style, temperature: Number(e.target.value) },
                      }))
                    }
                    className="w-full accent-zinc-900 cursor-pointer"
                  />
                </div>
              </div>

              <div className="space-y-1.5 pt-2 border-t border-zinc-200">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <label className="block text-xs font-medium text-zinc-700">Frase di prova (scrivi tu cosa farle dire)</label>
                  <button
                    type="button"
                    onClick={() =>
                      setTestSampleText(
                        'Ciao. Tutti i sistemi sono stabili e pronti per lavorare.',
                      )
                    }
                    className="text-[11px] font-medium text-purple-700 hover:text-purple-900 cursor-pointer"
                  >
                    Frase esempio neutra
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    value={testSampleText}
                    onChange={e => setTestSampleText(e.target.value)}
                    maxLength={300}
                    placeholder="Scrivi qui la frase per provare voce e carattere..."
                    className="flex-1 min-w-0 px-3 py-1.5 rounded-xl border border-zinc-300 bg-white text-xs focus:outline-none focus:ring-2 focus:ring-purple-500"
                  />
                  <button
                    type="button"
                    onClick={() => void handleTestPersonaVoice()}
                    disabled={testingVoice}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-zinc-900 bg-zinc-900 text-white hover:bg-zinc-800 text-xs font-medium disabled:opacity-50 cursor-pointer shrink-0"
                  >
                    <Volume2 className="h-3.5 w-3.5" />
                    {testingVoice ? 'Sintesi…' : 'Ascolta prova'}
                  </button>
                </div>
                {testVoicePreviewUrl && (
                  <audio
                    key={testVoicePreviewUrl}
                    controls
                    autoPlay
                    src={testVoicePreviewUrl}
                    onPlay={e => registerPreviewAudio(e.currentTarget)}
                    className="mt-2 h-8 w-full"
                  />
                )}
              </div>
            </div>

            {voiceLabOpen && (
              <div className="p-3.5 rounded-xl bg-purple-50/70 border border-purple-200 space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="text-xs font-semibold text-purple-950 flex items-center gap-1.5">
                    <Mic className="h-3.5 w-3.5 text-purple-700" />
                    Laboratorio Voci Qwen3-TTS (100% Locale GPU)
                  </span>
                  <div className="flex items-center gap-1 bg-white rounded-full p-0.5 border border-purple-200 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setVoiceLabTab('design')}
                      className={`px-2.5 py-1 rounded-full font-medium cursor-pointer ${
                        voiceLabTab === 'design' ? 'bg-purple-600 text-white' : 'text-zinc-600 hover:text-zinc-900'
                      }`}
                    >
                      ✨ VoiceDesign (1.7B)
                    </button>
                    <button
                      type="button"
                      onClick={() => setVoiceLabTab('clone')}
                      className={`px-2.5 py-1 rounded-full font-medium cursor-pointer ${
                        voiceLabTab === 'clone' ? 'bg-purple-600 text-white' : 'text-zinc-600 hover:text-zinc-900'
                      }`}
                    >
                      🎙️ Clona da Audio
                    </button>
                  </div>
                </div>

                {voiceLabTab === 'design' ? (
                  <div className="space-y-2.5">
                    <div>
                      <label className="block text-[11px] font-medium text-zinc-700 mb-1">
                        Descrivi il timbro vocale (consigliato in inglese per resa migliore)
                      </label>
                      <input
                        value={vdInstruct}
                        onChange={e => { setVdInstruct(e.target.value); setVdLastBlob(null); }}
                        placeholder="Es. Deep resonant baritone male voice, energetic athletic coach, clear warm studio tone"
                        className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs focus:outline-none focus:ring-2 focus:ring-purple-500"
                      />
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[11px] font-medium text-zinc-700 mb-1">Frase campione</label>
                        <input
                          value={vdSampleText}
                          onChange={e => { setVdSampleText(e.target.value); setVdLastBlob(null); }}
                          className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-zinc-700 mb-1">Nome della voce da salvare</label>
                        <input
                          value={vdVoiceName}
                          onChange={e => setVdVoiceName(e.target.value)}
                          placeholder="Es. Marco Baritono"
                          className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs"
                        />
                      </div>
                    </div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <button
                        type="button"
                        onClick={() => void handleVoiceDesignGenerate(false)}
                        disabled={vdBusy}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-white border border-purple-300 text-purple-800 hover:bg-purple-100 disabled:opacity-50 cursor-pointer"
                      >
                        <Play className="h-3 w-3" />
                        {vdBusy ? 'Generazione…' : 'Genera & Ascolta'}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleVoiceDesignGenerate(true)}
                        disabled={vdBusy}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-purple-600 text-white hover:bg-purple-700 disabled:opacity-50 cursor-pointer"
                      >
                        <Sparkles className="h-3 w-3" />
                        Salva &amp; Assegna all&apos;agente
                      </button>
                      {vdPreviewUrl && (
                        <audio
                          key={vdPreviewUrl}
                          controls
                          autoPlay
                          src={vdPreviewUrl}
                          onPlay={e => registerPreviewAudio(e.currentTarget)}
                          className="h-8 max-w-[220px]"
                        />
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <p className="text-[11px] text-zinc-600">
                        Estrai automaticamente una clip pulita (solo parlato, 5–12s) da YouTube oppure carica un file locale.
                      </p>
                      <div className="inline-flex rounded-full bg-white p-0.5 border border-purple-200 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setCloneMode('youtube')}
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-medium cursor-pointer ${
                            cloneMode === 'youtube' ? 'bg-purple-600 text-white' : 'text-zinc-700 hover:bg-purple-50'
                          }`}
                        >
                          <Link2 className="h-3 w-3" />
                          Link YouTube
                        </button>
                        <button
                          type="button"
                          onClick={() => setCloneMode('file')}
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-medium cursor-pointer ${
                            cloneMode === 'file' ? 'bg-purple-600 text-white' : 'text-zinc-700 hover:bg-purple-50'
                          }`}
                        >
                          <Upload className="h-3 w-3" />
                          File Locale
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[11px] font-medium text-zinc-700 mb-1">Nome voce clonata *</label>
                        <input
                          value={cloneName}
                          onChange={e => setCloneName(e.target.value)}
                          placeholder="Es. Coach / The Rock"
                          className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs"
                        />
                      </div>

                      {cloneMode === 'youtube' ? (
                        <div>
                          <label className="block text-[11px] font-medium text-zinc-700 mb-1">URL Video YouTube *</label>
                          <input
                            type="url"
                            value={cloneUrl}
                            onChange={e => setCloneUrl(e.target.value)}
                            placeholder="https://www.youtube.com/watch?v=..."
                            className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs"
                          />
                        </div>
                      ) : (
                        <div>
                          <label className="block text-[11px] font-medium text-zinc-700 mb-1">File audio/video (MP4/MP3/WAV) *</label>
                          <input
                            type="file"
                            accept="audio/*,video/mp4,video/webm,.mp4,.mov,.mkv"
                            onChange={e => setCloneFile(e.target.files?.[0] || null)}
                            className="w-full text-[11px] text-zinc-700 file:mr-2 file:py-1 file:px-2.5 file:rounded-lg file:border-0 file:bg-white file:text-purple-800 file:font-medium cursor-pointer"
                          />
                        </div>
                      )}
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 items-end">
                      <div>
                        <label className="block text-[11px] font-medium text-zinc-700 mb-1">Inizio clip (mm:ss)</label>
                        <input
                          value={cloneStartTime}
                          onChange={e => setCloneStartTime(e.target.value)}
                          placeholder="01:25"
                          className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs font-mono"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-zinc-700 mb-1">Durata (3–15s)</label>
                        <input
                          type="number"
                          min={3}
                          max={15}
                          step={1}
                          value={cloneDuration}
                          onChange={e => {
                            const val = Number(e.target.value);
                            setCloneDuration(Number.isFinite(val) ? Math.min(15, Math.max(3, val)) : 10);
                          }}
                          className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs font-mono"
                        />
                      </div>
                      <label className="col-span-2 sm:col-span-1 flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-purple-200 bg-white text-[11px] text-zinc-800 cursor-pointer select-none">
                        <input
                          type="checkbox"
                          checked={cloneCleanAudio}
                          onChange={e => setCloneCleanAudio(e.target.checked)}
                          className="accent-purple-600"
                        />
                        <span>Pulisci rumore &amp; normalizza</span>
                      </label>
                    </div>

                    <div>
                      <label className="block text-[11px] font-medium text-zinc-700 mb-1">
                        Cosa dice nella clip? (se vuoto lo trascrive Whisper automaticamente)
                      </label>
                      <input
                        value={cloneRefText}
                        onChange={e => setCloneRefText(e.target.value)}
                        placeholder="Opzionale: incolla o correggi il testo parlato nella clip..."
                        className="w-full px-3 py-1.5 rounded-lg border border-purple-200 bg-white text-xs"
                      />
                    </div>

                    <div className="flex items-center gap-2 flex-wrap">
                      <button
                        type="button"
                        onClick={() => void handleCloneVoice()}
                        disabled={
                          cloneBusy ||
                          !cloneName.trim() ||
                          (cloneMode === 'youtube' ? !cloneUrl.trim() : !cloneFile)
                        }
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-purple-600 text-white hover:bg-purple-700 disabled:opacity-50 cursor-pointer"
                      >
                        {cloneMode === 'youtube' ? <Link2 className="h-3.5 w-3.5" /> : <Upload className="h-3.5 w-3.5" />}
                        {cloneBusy
                          ? (cloneMode === 'youtube' ? 'Scarico & Pulisco…' : 'Elaborazione…')
                          : (cloneMode === 'youtube' ? 'Estrai da YouTube & Clona' : "Clona & Assegna all'agente")}
                      </button>
                      {cloneSampleUrl && (
                        <audio
                          key={cloneSampleUrl}
                          controls
                          src={cloneSampleUrl}
                          onPlay={e => registerPreviewAudio(e.currentTarget)}
                          className="h-8 max-w-[230px]"
                        />
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            <div>
              <div className="flex items-center justify-between gap-2 mb-1.5 flex-wrap">
                <label className="block text-xs font-medium text-zinc-700">
                  Istruzioni dell&apos;agente (scrivi come vuoi che lavori)
                </label>
                <button
                  type="button"
                  onClick={() => void handleImprovePersonaPrompt()}
                  disabled={personaImproving}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-purple-600 hover:bg-purple-700 text-white disabled:opacity-50 cursor-pointer shadow-2xs"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {personaImproving ? 'Miglioramento in corso…' : 'Migliora il prompt'}
                </button>
              </div>
              <textarea
                value={personaForm.prompt}
                onChange={e => setPersonaForm(f => ({ ...f, prompt: e.target.value }))}
                rows={6}
                placeholder="Scrivi liberamente le istruzioni e poi premi 'Migliora il prompt'..."
                className="w-full px-3 py-2.5 rounded-xl border border-zinc-300 text-sm font-mono leading-relaxed focus:outline-none focus:ring-2 focus:ring-purple-500 resize-y"
              />
              {improveNotice && (
                <p className="text-[11px] text-purple-700 mt-1">{improveNotice}</p>
              )}
            </div>

            <div className="flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2]">
              <div className="min-w-0">
                <div className="text-xs font-semibold text-zinc-800 flex items-center gap-1.5">
                  <Lock className="h-3.5 w-3.5 text-emerald-700" />
                  Privacy Lock 100% Locale
                </div>
                <p className="text-[11px] text-zinc-500">
                  Impedisce l&apos;invio di domande o ricordi di questo agente verso API cloud esterne (es. OpenRouter).
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPersonaForm(f => ({ ...f, local_only: !f.local_only }))}
                className={`w-11 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  personaForm.local_only ? 'bg-emerald-600' : 'bg-zinc-300'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${personaForm.local_only ? 'translate-x-5' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2]">
              <div className="min-w-0">
                <div className="text-xs font-semibold text-zinc-800 flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-blue-700" />
                  Auto-approva i tool
                </div>
                <p className="text-[11px] text-zinc-500">
                  Quando attivo, questo agente esegue comandi, scrittura file e deleghe senza chiedere conferma in chat.
                  Disattivalo se non ti fidi ciecamente del suo lavoro.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPersonaForm(f => ({ ...f, auto_approve: !f.auto_approve }))}
                className={`w-11 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  personaForm.auto_approve ? 'bg-blue-600' : 'bg-zinc-300'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${personaForm.auto_approve ? 'translate-x-5' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="flex items-center justify-between gap-2 flex-wrap pt-1">
              <div>
                {editingPersona.customized && (
                  <button
                    type="button"
                    onClick={() => void handleResetPersonaProfile()}
                    disabled={personaSaving}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs border border-zinc-300 text-zinc-600 hover:bg-zinc-50 cursor-pointer"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Ripristina predefinito
                  </button>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setEditingPersona(null)}
                  className="px-4 py-2 rounded-full text-xs border border-zinc-300 text-zinc-600 hover:bg-zinc-50 cursor-pointer"
                >
                  Chiudi
                </button>
                <button
                  type="button"
                  onClick={() => void handleSavePersonaProfile()}
                  disabled={personaSaving}
                  className="px-4 py-2 rounded-full text-xs bg-zinc-900 hover:bg-zinc-800 text-white font-semibold disabled:opacity-50 cursor-pointer"
                >
                  {personaSaving ? 'Salvataggio…' : 'Salva profilo'}
                </button>
              </div>
            </div>

            {/* Memorie dell'agente */}
            <div className="pt-3 border-t border-zinc-200 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-zinc-800 flex items-center gap-1.5">
                  <Brain className="h-3.5 w-3.5 text-blue-600" />
                  Memorie dell&apos;agente ({personaMemories.length})
                </h3>
                <span className="text-[10.5px] text-zinc-500">
                  Dominio isolato: <code className="font-mono">{editingPersona.domain}</code>
                </span>
              </div>
              <p className="text-[11px] text-zinc-500">
                Scrivi in chat <code className="font-mono bg-zinc-100 px-1 rounded">@{editingPersona.id} ricordati...</code> oppure scrivi naturalmente in contesto: le memorie finiscono qui e vengono richiamate anche da domande generiche.
              </p>
              {memoriesLoading ? (
                <p className="text-xs text-zinc-400 py-2">Carico memorie…</p>
              ) : personaMemories.length === 0 ? (
                <p className="text-xs text-zinc-400 py-2">Nessuna memoria ancora salvata per questo agente.</p>
              ) : (
                <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
                  {personaMemories.map(mem => (
                    <div
                      key={mem.id}
                      className="flex items-start justify-between gap-2 px-3 py-2 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] text-xs"
                    >
                      <div className="min-w-0">
                        <p className="text-zinc-800 break-words">{mem.content}</p>
                        <span className="text-[10px] text-zinc-400 font-mono">
                          {mem.category} · {formatDateTime(mem.updated_at)}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleDeletePersonaMemory(mem.id)}
                        className="p-1 text-zinc-400 hover:text-red-600 cursor-pointer shrink-0"
                        title="Elimina ricordo"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <VoiceManagerModal
        open={voiceManagerOpen}
        onClose={() => setVoiceManagerOpen(false)}
        getApi={getApi}
        onVoicesUpdated={() => { void fetchVoices(); }}
      />

      {/* Chat personale dell'agente */}
      {chatAgentId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-2xl h-[82vh] flex flex-col rounded-2xl bg-white shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-200">
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-zinc-900 flex items-center gap-2">
                  <MessageCircle className="h-4 w-4 text-emerald-600 shrink-0" />
                  {agents.find(a => a.id === chatAgentId)?.name ?? 'Chat agente'}
                </h2>
                <p className="text-[11px] text-zinc-500 truncate">
                  {stripMdPreview(agents.find(a => a.id === chatAgentId)?.purpose || '') || 'Chat personale con memoria'}
                </p>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  onClick={() => void clearChat()}
                  className="px-2.5 py-1 rounded-full text-[11px] border border-zinc-200 text-zinc-500 hover:bg-zinc-50 cursor-pointer"
                  title="Svuota la conversazione"
                >
                  Svuota
                </button>
                <button
                  onClick={closeChat}
                  className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer"
                  aria-label="Chiudi chat"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3 bg-zinc-50">
              {chatMessages.length === 0 ? (
                <p className="text-xs text-zinc-500 text-center py-8">
                  Chiedi ciò che vuoi al tuo agente: ricorda il suo scopo e la conversazione precedente.
                  Con @Nome citi un altro agente e questo può consultarlo.
                </p>
              ) : (
                chatMessages.map(m => (
                  <div
                    key={m.id}
                    className={`flex items-end gap-1.5 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[90%] rounded-2xl px-3.5 py-2.5 text-sm ${
                        m.role === 'user'
                          ? 'bg-emerald-600 text-white whitespace-pre-wrap'
                          : 'bg-white border border-zinc-200 text-zinc-800'
                      }`}
                    >
                      {m.role === 'user' ? m.content : <AgentMarkdown text={m.content} />}
                    </div>
                    {m.role === 'assistant' && !m.id.startsWith('tmp-') && (
                      <button
                        onClick={() => void speakMessage(m)}
                        className="p-1.5 rounded-full text-zinc-400 hover:bg-zinc-100 hover:text-emerald-600 transition-colors cursor-pointer shrink-0"
                        title={speakingMsgId === m.id ? 'Ferma' : 'Ascolta con la voce dell\'agente'}
                        aria-label="Ascolta messaggio"
                      >
                        {speakingMsgId === m.id ? (
                          <Square className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <Volume2 className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                ))
              )}
              {chatSending && (
                <div className="flex justify-start">
                  <div className="rounded-2xl px-3.5 py-2 text-sm bg-white border border-zinc-200 text-zinc-400">
                    Sta scrivendo…
                  </div>
                </div>
              )}
            </div>

            <form
              className="flex items-center gap-2 px-4 py-3 border-t border-zinc-200 bg-white"
              onSubmit={async e => {
                e.preventDefault();
                if (!chatInput.trim() || chatSending) return;
                const text = chatInput;
                setChatInput('');
                await sendChat(text);
              }}
            >
              <input
                value={chatInput}
                onChange={e => setChatInput(e.target.value)}
                placeholder="Scrivi un messaggio… (@Nome per citare un agente)"
                maxLength={8000}
                className="flex-1 px-3.5 py-2 rounded-full border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
              <button
                type="submit"
                disabled={chatSending || !chatInput.trim()}
                className="p-2.5 rounded-full bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 transition-colors cursor-pointer"
                aria-label="Invia"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}