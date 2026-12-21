import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Check,
  Eye,
  EyeOff,
  Mic,
  Pencil,
  Play,
  Sparkles,
  Trash2,
  Volume2,
  X,
} from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { registerPreviewAudio, stopPreviewAudio, unlockSharedAudioSync } from '../lib/ttsPlayer';

interface ManagedVoiceItem {
  id: string;
  name: string;
  label: string;
  gender?: string;
  lang?: string;
  engine?: string;
  quality?: string;
  downloaded?: boolean;
  hidden?: boolean;
  is_custom?: boolean;
  source?: string;
  ref_text?: string;
  instruct?: string;
}

interface Qwen3VoiceStatus {
  downloaded?: boolean;
  design_downloaded?: boolean;
  clone_17b_downloaded?: boolean;
  clone_06b_downloaded?: boolean;
  clone_model_id?: string;
}

interface LuxTTSStatus {
  installed?: boolean;
  installing?: boolean;
  status?: string;
  error?: string;
  vram_est_gb?: number;
}

export function VoiceManagerModal({
  open,
  onClose,
  getApi,
  onVoicesUpdated,
}: {
  open: boolean;
  onClose: () => void;
  getApi: ApiUrlResolver;
  onVoicesUpdated?: () => void;
}) {
  const [voices, setVoices] = useState<ManagedVoiceItem[]>([]);
  const [qwenStatus, setQwenStatus] = useState<Qwen3VoiceStatus>({});
  const [luxStatus, setLuxStatus] = useState<LuxTTSStatus>({});
  const [cloneSize, setCloneSize] = useState<'1.7B' | '0.6B'>('1.7B');
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState<'all' | 'custom' | 'it' | 'qwen3' | 'hidden'>('all');
  const [notice, setNotice] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [previewLabel, setPreviewLabel] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editRefText, setEditRefText] = useState('');

  const loadVoices = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(getApi('/api/voice/manage'));
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) throw new Error(data?.detail || `HTTP ${res.status}`);
      setVoices(Array.isArray(data.voices) ? data.voices : []);
      setQwenStatus(data.qwen3_status || {});
      setLuxStatus(data.luxtts_status || {});
      setCloneSize(String(data.qwen3_clone_size || '1.7B').toUpperCase() === '0.6B' ? '0.6B' : '1.7B');
    } catch (e: any) {
      setNotice(e?.message || 'Errore caricamento catalogo voci.');
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (open) {
      wasOpenRef.current = true;
      setNotice('');
      void loadVoices();
    } else if (wasOpenRef.current) {
      wasOpenRef.current = false;
      stopPreviewAudio();
    }
  }, [open, loadVoices]);

  useEffect(() => () => {
    if (wasOpenRef.current) stopPreviewAudio();
  }, []);

  if (!open) return null;

  const customCount = voices.filter(v => v.is_custom).length;
  const hiddenCount = voices.filter(v => v.hidden).length;
  const itCount = voices.filter(v => !v.hidden && (v.lang === 'it' || v.lang === 'all')).length;

  const filtered = voices.filter(v => {
    if (filter === 'custom') return Boolean(v.is_custom);
    if (filter === 'hidden') return Boolean(v.hidden);
    if (filter === 'qwen3') return v.engine === 'qwen3' || v.engine === 'qwen3_clone';
    if (filter === 'it') return !v.hidden && (v.lang === 'it' || v.lang === 'all' || v.is_custom);
    return true;
  });

  const handleToggleHidden = async (v: ManagedVoiceItem) => {
    setBusyId(v.id);
    try {
      const res = await fetch(getApi('/api/voice/visibility'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: v.id, hidden: !v.hidden }),
      });
      if (res.ok) {
        const d = await res.json();
        if (Array.isArray(d.voices)) setVoices(d.voices);
        onVoicesUpdated?.();
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleBulkVisibility = async (action: 'keep_only_italian' | 'show_all') => {
    setBusyId('bulk');
    setNotice('');
    try {
      const res = await fetch(getApi('/api/voice/visibility'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      });
      if (res.ok) {
        const d = await res.json();
        if (Array.isArray(d.voices)) setVoices(d.voices);
        setNotice(
          action === 'keep_only_italian'
            ? 'Pulizia applicata: restano visibili solo Italiano, Qwen3 e le tue voci custom.'
            : 'Tutte le voci ripristinate nel catalogo.',
        );
        onVoicesUpdated?.();
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleCloneSizeChange = async (size: '1.7B' | '0.6B') => {
    setBusyId('clone-size');
    try {
      const res = await fetch(getApi('/api/voice/qwen3/clone-size'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ size }),
      });
      if (res.ok) {
        const d = await res.json();
        setCloneSize(d.qwen3_clone_size === '0.6B' ? '0.6B' : '1.7B');
        setQwenStatus(d.qwen3_status || {});
        setNotice(`Modello Base per Voice Cloning impostato su Qwen3-TTS ${size}.`);
        await loadVoices();
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleTestVoice = async (v: ManagedVoiceItem) => {
    unlockSharedAudioSync();
    stopPreviewAudio();
    setBusyId(`play:${v.id}`);
    setNotice(
      v.downloaded === false
        ? `Download / caricamento modello GPU per "${v.name}" in corso (al 1° utilizzo può richiedere 30-60s)...`
        : `Sintesi prova per "${v.name}" in corso...`,
    );
    try {
      const res = await fetch(getApi('/api/voice/tts'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: `Hello, this is ${v.name}'s voice.`,
          voice: v.id,
          speed: 1.05,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      stopPreviewAudio();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      const url = URL.createObjectURL(blob);
      setPreviewUrl(url);
      setPreviewLabel(v.label || v.name);
      setNotice(`Audio pronto per "${v.name}".`);
    } catch (e: any) {
      setNotice(`Errore "${v.name}": ${e?.message || 'sintesi non riuscita'}`);
    } finally {
      setBusyId(null);
    }
  };

  const handlePlayCustomSample = async (v: ManagedVoiceItem) => {
    unlockSharedAudioSync();
    stopPreviewAudio();
    setBusyId(`clip:${v.id}`);
    try {
      const res = await fetch(getApi(`/api/voice/custom-voices/${encodeURIComponent(v.id)}/sample`));
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      stopPreviewAudio();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      const url = URL.createObjectURL(blob);
      setPreviewUrl(url);
      setPreviewLabel(`Clip originale: ${v.name}`);
      setNotice(`Riproduzione campione estratto per "${v.name}".`);
    } catch (e: any) {
      setNotice(`Errore clip "${v.name}": ${e?.message || 'impossibile caricare'}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveCustomEdit = async (voiceId: string) => {
    setBusyId(`save:${voiceId}`);
    try {
      const res = await fetch(getApi(`/api/voice/custom-voices/${encodeURIComponent(voiceId)}`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: editName, ref_text: editRefText }),
      });
      if (res.ok) {
        setEditingId(null);
        setNotice('Voce e trascrizione ref_text aggiornate.');
        await loadVoices();
        onVoicesUpdated?.();
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleInstallLuxTTS = async () => {
    setBusyId('luxtts-install');
    try {
      const res = await fetch(getApi('/api/voice/luxtts/install'), { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) throw new Error(data?.detail || `HTTP ${res.status}`);
      setLuxStatus(data);
      setNotice(
        data.installed
          ? 'LuxTTS è già pronto (<1 GB VRAM, 150x EN)!'
          : 'Installazione LuxTTS avviata in background (engines/luxtts_venv)...',
      );
      await loadVoices();
      onVoicesUpdated?.();
    } catch (e: any) {
      setNotice(e?.message || 'Errore installazione LuxTTS.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteCustom = async (v: ManagedVoiceItem) => {
    setBusyId(`del:${v.id}`);
    try {
      const res = await fetch(getApi(`/api/voice/custom-voices/${encodeURIComponent(v.id)}`), {
        method: 'DELETE',
      });
      if (res.ok) {
        setNotice(`Voce "${v.name}" eliminata.`);
        await loadVoices();
        onVoicesUpdated?.();
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-3 sm:p-4">
      <div className="w-full max-w-2xl max-h-[90vh] flex flex-col rounded-2xl bg-white shadow-xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-200">
          <div>
            <h2 className="text-base font-semibold text-zinc-900 flex items-center gap-2">
              <Mic className="h-4 w-4 text-purple-600" />
              Gestione Voci ({voices.length - hiddenCount} attive / {voices.length} totali)
            </h2>
            <p className="text-[11px] text-zinc-500">
              Nascondi le lingue che non usi, modifica la trascrizione delle voci clonate o elimina voci custom.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer"
            aria-label="Chiudi gestione voci"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-5 py-3 bg-[#FBFAF7] border-b border-[#ECE9E2] space-y-2.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-1.5 flex-wrap">
              {[
                { id: 'all', lbl: `Tutte (${voices.length})` },
                { id: 'custom', lbl: `Mie Voci (${customCount})` },
                { id: 'it', lbl: `Italiano / Qwen3 (${itCount})` },
                { id: 'qwen3', lbl: 'Qwen3 GPU' },
                { id: 'hidden', lbl: `Nascoste (${hiddenCount})` },
              ].map(tab => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilter(tab.id as typeof filter)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium cursor-pointer ${
                    filter === tab.id ? 'bg-zinc-900 text-white' : 'bg-white border border-zinc-200 text-zinc-700 hover:bg-zinc-50'
                  }`}
                >
                  {tab.lbl}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => void handleBulkVisibility('keep_only_italian')}
                disabled={busyId === 'bulk'}
                className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer disabled:opacity-50"
                title="Nasconde tutte le voci Edge in cinese, giapponese, spagnolo, russo, ecc."
              >
                Tieni solo IT + Qwen3 + Custom
              </button>
              {hiddenCount > 0 && (
                <button
                  type="button"
                  onClick={() => void handleBulkVisibility('show_all')}
                  disabled={busyId === 'bulk'}
                  className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-white border border-zinc-300 text-zinc-700 hover:bg-zinc-50 cursor-pointer"
                >
                  Mostra tutte
                </button>
              )}
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 flex-wrap text-[11px]">
            <div className="flex items-center gap-1.5 text-zinc-700">
              <Sparkles className="h-3.5 w-3.5 text-purple-600" />
              <span className="font-medium">Modello Qwen3 Voice Cloning:</span>
            </div>
            <div className="flex items-center gap-1 bg-white rounded-full p-0.5 border border-zinc-200">
              <button
                type="button"
                onClick={() => void handleCloneSizeChange('1.7B')}
                className={`px-2.5 py-0.5 rounded-full font-medium cursor-pointer ${
                  cloneSize === '1.7B' ? 'bg-purple-600 text-white' : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                1.7B Base {qwenStatus.clone_17b_downloaded ? '✓' : '(al 1° uso)'}
              </button>
              <button
                type="button"
                onClick={() => void handleCloneSizeChange('0.6B')}
                className={`px-2.5 py-0.5 rounded-full font-medium cursor-pointer ${
                  cloneSize === '0.6B' ? 'bg-purple-600 text-white' : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                0.6B Base {qwenStatus.clone_06b_downloaded ? '✓' : '(leggero)'}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 flex-wrap text-[11px]">
            <div className="flex items-center gap-1.5 text-zinc-700">
              <Volume2 className="h-3.5 w-3.5 text-emerald-600" />
              <span className="font-medium">LuxTTS (150× EN · &lt;1 GB VRAM · Apache 2.0):</span>
              <span className="text-zinc-500">
                {luxStatus.installed ? 'Pronto ✓' : luxStatus.installing ? 'Installazione…' : 'Opzionale (fallback Edge EN)'}
              </span>
            </div>
            {!luxStatus.installed && (
              <button
                type="button"
                onClick={() => void handleInstallLuxTTS()}
                disabled={busyId === 'luxtts-install' || Boolean(luxStatus.installing)}
                className="px-2.5 py-0.5 rounded-full font-medium bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer disabled:opacity-50"
              >
                {luxStatus.installing ? 'Installo…' : 'Installa LuxTTS'}
              </button>
            )}
          </div>

          {notice && (
            <div className="text-[11px] text-purple-900 bg-purple-100/70 border border-purple-200 rounded-lg px-2.5 py-1.5">
              {notice}
            </div>
          )}

          {previewUrl && (
            <div className="flex items-center gap-2 bg-white border border-zinc-200 rounded-xl px-2.5 py-1.5">
              <span className="text-[11px] font-medium text-zinc-700 truncate max-w-[180px]">{previewLabel}</span>
              <audio
                key={previewUrl}
                controls
                autoPlay
                src={previewUrl}
                onPlay={e => registerPreviewAudio(e.currentTarget)}
                className="h-8 flex-1"
              />
            </div>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2">
          {loading && voices.length === 0 ? (
            <div className="text-xs text-zinc-500 text-center py-8">Carico catalogo voci…</div>
          ) : filtered.length === 0 ? (
            <div className="text-xs text-zinc-500 text-center py-8">Nessuna voce in questo filtro.</div>
          ) : (
            filtered.map(v => (
              <div
                key={v.id}
                className={`rounded-xl border px-3.5 py-2.5 transition-colors ${
                  v.hidden ? 'bg-zinc-50 border-zinc-200/70 opacity-75' : 'bg-white border-zinc-200'
                }`}
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-xs font-semibold text-zinc-900">{v.label || v.name}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-600 font-mono">
                        {v.engine}
                      </span>
                      {v.lang && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 uppercase font-mono">
                          {v.lang}
                        </span>
                      )}
                      {v.downloaded === false ? (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-800">
                          Da scaricare
                        </span>
                      ) : (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">
                          Pronta
                        </span>
                      )}
                    </div>
                    {v.is_custom && v.ref_text && editingId !== v.id && (
                      <p className="text-[11px] text-zinc-500 mt-1 line-clamp-2">
                        Trascrizione campione: &ldquo;{v.ref_text}&rdquo;
                      </p>
                    )}
                  </div>

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => void handleTestVoice(v)}
                      disabled={busyId === `play:${v.id}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-zinc-200 bg-[#FBFAF7] hover:bg-[#F3F1EA] text-[11px] font-medium text-zinc-800 cursor-pointer disabled:opacity-50"
                      title="Prova questa voce (TTS)"
                    >
                      <Volume2 className="h-3 w-3" />
                      {busyId === `play:${v.id}` ? '…' : 'Prova'}
                    </button>

                    {v.is_custom && (
                      <button
                        type="button"
                        onClick={() => void handlePlayCustomSample(v)}
                        disabled={busyId === `clip:${v.id}`}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-purple-200 bg-purple-50 hover:bg-purple-100 text-[11px] font-medium text-purple-800 cursor-pointer disabled:opacity-50"
                        title="Ascolta la clip di riferimento salvata"
                      >
                        <Play className="h-3 w-3" />
                        {busyId === `clip:${v.id}` ? '…' : 'Clip'}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => void handleToggleHidden(v)}
                      disabled={busyId === v.id}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-zinc-200 hover:bg-zinc-50 text-[11px] text-zinc-600 cursor-pointer"
                      title={v.hidden ? 'Ripristina nei menu' : 'Nascondi dai menu'}
                    >
                      {v.hidden ? <Eye className="h-3.5 w-3.5 text-emerald-600" /> : <EyeOff className="h-3.5 w-3.5" />}
                    </button>

                    {v.is_custom && (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            if (editingId === v.id) {
                              setEditingId(null);
                            } else {
                              setEditingId(v.id);
                              setEditName(v.name || '');
                              setEditRefText(v.ref_text || '');
                            }
                          }}
                          className="p-1.5 rounded-lg border border-zinc-200 hover:bg-zinc-50 text-zinc-600 cursor-pointer"
                          title="Modifica nome e trascrizione audio"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDeleteCustom(v)}
                          disabled={busyId === `del:${v.id}`}
                          className="p-1.5 rounded-lg border border-red-200 hover:bg-red-50 text-red-600 cursor-pointer"
                          title="Elimina voce custom definitivamente"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {v.is_custom && editingId === v.id && (
                  <div className="mt-2.5 pt-2.5 border-t border-zinc-100 space-y-2">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <div>
                        <label className="block text-[10px] font-medium text-zinc-500 mb-0.5">Nome voce</label>
                        <input
                          value={editName}
                          onChange={e => setEditName(e.target.value)}
                          className="w-full px-2.5 py-1 rounded-lg border border-zinc-300 text-xs"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className="block text-[10px] font-medium text-zinc-500 mb-0.5">
                          Trascrizione esatta di ciò che viene detto nella clip (aiuta Qwen3 Base)
                        </label>
                        <input
                          value={editRefText}
                          onChange={e => setEditRefText(e.target.value)}
                          placeholder="Testo parlato nella clip campione..."
                          className="w-full px-2.5 py-1 rounded-lg border border-zinc-300 text-xs"
                        />
                      </div>
                    </div>
                    <div className="flex justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="px-2.5 py-1 rounded-lg text-[11px] border border-zinc-200 text-zinc-600 cursor-pointer"
                      >
                        Annulla
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleSaveCustomEdit(v.id)}
                        disabled={busyId === `save:${v.id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] bg-zinc-900 text-white font-medium cursor-pointer"
                      >
                        <Check className="h-3 w-3" />
                        Salva
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
