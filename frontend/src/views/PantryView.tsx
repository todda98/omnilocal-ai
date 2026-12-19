import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, CalendarClock, Camera, Check, Loader2, Mic, Package, Plus, RefreshCw, ShoppingCart, Square, Trash2, X } from 'lucide-react';
import { imageFileToResizedDataUrl } from '../lib/imageResize';
import { ensureMicPermission, micBlockReason } from '../lib/micPermission';

interface Props {
  getApi: (path: string) => string;
}

const CARD = 'bg-white border border-[#E7E3DA] rounded-2xl';
const INPUT = 'rounded-xl border border-[#E7E3DA] bg-white px-3 py-2 text-sm outline-none focus:border-emerald-500 w-full';
const BTN = 'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer';
const BTN_DARK = `${BTN} bg-zinc-900 text-white hover:bg-zinc-700`;
const BTN_SOFT = `${BTN} bg-[#F3F1EA] text-zinc-700 hover:bg-[#E7E3DA]`;

function fmtQty(n: number) {
  return Number.isInteger(n) ? String(n) : n.toFixed(2).replace(/\.?0+$/, '');
}

interface DraftItem {
  name: string;
  quantity: string;
  unit: string;
  category: string;
  expires_on: string;
  existing?: boolean;
  existing_quantity?: number;
  existing_unit?: string;
}

function toDraftItem(raw: any): DraftItem {
  return {
    name: String(raw?.name || ''),
    quantity: fmtQty(Number(raw?.quantity) || 1),
    unit: String(raw?.unit || 'pz'),
    category: String(raw?.category || 'Altro'),
    expires_on: String(raw?.expires_on || ''),
    existing: Boolean(raw?.existing),
    existing_quantity: Number(raw?.existing_quantity) || 0,
    existing_unit: String(raw?.existing_unit || ''),
  };
}

export function PantryView({ getApi }: Props) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ name: '', quantity: '1', unit: 'pz', min_threshold: '0', expires_on: '', category: 'Altro' });
  const [shoppingName, setShoppingName] = useState('');
  const [shoppingQty, setShoppingQty] = useState('1');
  const [filter, setFilter] = useState<'all' | 'alerts' | 'ok'>('all');
  // Caricamento da foto / comando vocale: prima bozza, poi conferma esplicita.
  const [drafts, setDrafts] = useState<DraftItem[] | null>(null);
  const [draftSource, setDraftSource] = useState<'photo' | 'voice'>('photo');
  const [draftText, setDraftText] = useState('');
  const [draftNote, setDraftNote] = useState('');
  const [scanning, setScanning] = useState(false);
  const [micRecording, setMicRecording] = useState(false);
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const micRecRef = useRef<{ stop: () => void } | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/pantry/overview'));
      if (!res.ok) throw new Error(`Errore ${res.status}`);
      setData(await res.json());
      setError('');
    } catch (e: any) {
      setError(e?.message || 'Impossibile caricare la dispensa');
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  useEffect(() => { void load(); }, [load]);

  const mutate = async (path: string, method: string, body?: any) => {
    setBusy(true);
    try {
      const res = await fetch(getApi(`/api/pantry${path}`), {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
      await load();
      return json;
    } catch (e: any) {
      setError(e?.message || 'Operazione non riuscita');
      return null;
    } finally {
      setBusy(false);
    }
  };

  const addItem = async () => {
    if (!form.name.trim()) return;
    const rawQty = form.quantity.trim().replace(',', '.');
    const parsedQty = rawQty === '' ? 1 : Number(rawQty);
    const qty = Number.isFinite(parsedQty) && parsedQty >= 0 ? parsedQty : 1;
    const rawMin = form.min_threshold.trim().replace(',', '.');
    const parsedMin = rawMin === '' ? 0 : Number(rawMin);
    const minThreshold = Number.isFinite(parsedMin) && parsedMin >= 0 ? parsedMin : 0;
    const ok = await mutate('/items', 'POST', {
      name: form.name.trim(),
      quantity: qty,
      unit: form.unit.trim() || 'pz',
      min_threshold: minThreshold,
      expires_on: form.expires_on,
      category: form.category || 'Altro',
    });
    if (ok) setForm({ ...form, name: '', quantity: '1', min_threshold: '0', expires_on: '' });
  };

  const consume = async (item: any, qty: number) => {
    const label = fmtQty(qty);
    if (!window.confirm(`Confermi di consumare ${label} ${item.unit} di "${item.name}"?`)) return;
    await mutate(`/items/${item.id}/consume`, 'POST', { quantity: qty, confirmed: true });
  };

  const removeItem = async (item: any) => {
    if (!window.confirm(`Eliminare "${item.name}" dalla dispensa?`)) return;
    await mutate(`/items/${item.id}`, 'DELETE');
  };

  const addShopping = async () => {
    if (!shoppingName.trim()) return;
    const rawQty = shoppingQty.trim().replace(',', '.');
    const parsedQty = rawQty === '' ? 1 : Number(rawQty);
    const qty = Number.isFinite(parsedQty) && parsedQty >= 0 ? parsedQty : 1;
    const ok = await mutate('/shopping', 'POST', {
      name: shoppingName.trim(),
      quantity: qty,
    });
    if (ok) { setShoppingName(''); setShoppingQty('1'); }
  };

  const postImport = async (path: 'photo' | 'text', body: any, source: 'photo' | 'voice') => {
    setScanning(true);
    setError('');
    setDraftNote('');
    setDrafts(null);
    try {
      const res = await fetch(getApi(`/api/pantry/import/${path}`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
      const list: DraftItem[] = (json?.items || []).map(toDraftItem).filter((d: DraftItem) => d.name.trim());
      if (list.length === 0) {
        setDraftNote(
          source === 'photo'
            ? 'Nessun prodotto riconosciuto nella foto. Prova con una foto più nitida o aggiungi a mano.'
            : 'Nessun articolo da aggiungere riconosciuto nel comando. Prova a dire ad esempio: "aggiungi 2 confezioni di pasta e 1 litro di latte".',
        );
        setDrafts(list);
      } else {
        setDrafts(list);
      }
      setDraftSource(source);
    } catch (e: any) {
      setError(e?.message || 'Analisi non riuscita');
    } finally {
      setScanning(false);
    }
  };

  const handlePhotoChosen = async (file: File | undefined) => {
    if (!file) return;
    if (!/^image\//i.test(file.type || '') && !/\.(png|jpe?g|webp|gif|heic|heif)$/i.test(file.name)) {
      setError('Il file selezionato non è un\'immagine.');
      return;
    }
    setScanning(true);
    setError('');
    try {
      const resized = await imageFileToResizedDataUrl(file, 1280, 0.85);
      await postImport('photo', { image_data_url: resized.dataUrl }, 'photo');
    } catch (e: any) {
      setScanning(false);
      setError(e?.message || 'Impossibile leggere l\'immagine selezionata.');
    }
  };

  const handleMicToggle = async () => {
    if (micRecording && micRecRef.current) {
      micRecRef.current.stop();
      micRecRef.current = null;
      setMicRecording(false);
      return;
    }
    if (scanning) return;
    const insecureHint = await micBlockReason();
    if (insecureHint) { alert(insecureHint); return; }
    const micOk = await ensureMicPermission();
    if (!micOk) { alert('Permesso microfono negato. Consenti il microfono al sito e riprova.'); return; }
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      alert('Microfono non disponibile in questo browser.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeCandidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
      const chosenMime = mimeCandidates.find(m => MediaRecorder.isTypeSupported(m)) || '';
      const rec = chosenMime ? new MediaRecorder(stream, { mimeType: chosenMime }) : new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = e => { if (e.data.size > 0) chunks.push(e.data); };
      rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        setMicRecording(false);
        const blob = new Blob(chunks, { type: rec.mimeType || chosenMime || 'audio/webm' });
        if (blob.size < 800) {
          setError('Registrazione troppo corta: parla più a lungo e vicino al microfono.');
          return;
        }
        setScanning(true);
        try {
          const buf = await blob.arrayBuffer();
          const res = await fetch(getApi(`/api/voice/stt?language=it&mime=${encodeURIComponent(blob.type)}`), {
            method: 'POST',
            headers: { 'Content-Type': blob.type || 'audio/webm' },
            body: buf,
          });
          const data = await res.json().catch(() => null);
          if (!res.ok) throw new Error(data?.detail || `Trascrizione fallita (HTTP ${res.status})`);
          const text = String(data?.text || '').trim();
          if (!text) {
            setScanning(false);
            setError('Nessuna parola riconosciuta: riprova parlando più vicino al microfono.');
            return;
          }
          setDraftText(text);
          await postImport('text', { text }, 'voice');
        } catch (e: any) {
          setScanning(false);
          setError(e?.message || 'Trascrizione non riuscita');
        }
      };
      micRecRef.current = rec;
      rec.start(150);
      setMicRecording(true);
      setDrafts(null);
      setDraftNote('');
      setDraftText('');
      setError('');
    } catch (err: any) {
      setMicRecording(false);
      const name = String(err?.name || '');
      alert(
        name === 'NotFoundError' || name === 'OverconstrainedError'
          ? 'Nessun microfono trovato.'
          : name === 'NotAllowedError'
            ? 'Permesso microfono negato per questo sito.'
            : `Microfono non avviato${name ? ` (${name})` : ''}.`,
      );
    }
  };

  const updateDraft = (idx: number, field: keyof DraftItem, value: string) => {
    setDrafts(prev => (prev ? prev.map((d, i) => (i === idx ? { ...d, [field]: value } : d)) : prev));
  };

  const removeDraft = (idx: number) => {
    setDrafts(prev => (prev ? prev.filter((_, i) => i !== idx) : prev));
  };

  const cancelDrafts = () => {
    setDrafts(null);
    setDraftText('');
    setDraftNote('');
  };

  const confirmDrafts = async () => {
    if (!drafts || drafts.length === 0) return;
    const items = drafts
      .filter(d => d.name.trim() && Number(d.quantity.replace(',', '.')) > 0)
      .map(d => ({
        name: d.name.trim(),
        quantity: Number(d.quantity.replace(',', '.')) || 1,
        unit: d.unit.trim() || 'pz',
        category: d.category || 'Altro',
        expires_on: d.expires_on,
      }));
    if (items.length === 0) { setError('Nessun articolo valido da aggiungere.'); return; }
    const ok = await mutate('/import/confirm', 'POST', { items, source: draftSource, confirmed: true });
    if (ok) cancelDrafts();
  };

  const items: any[] = data?.items || [];
  const shown = useMemo(() => {
    if (filter === 'alerts') return items.filter(i => i.low || i.out_of_stock || i.expired || i.expiring);
    if (filter === 'ok') return items.filter(i => !i.low && !i.out_of_stock && !i.expired && !i.expiring);
    return items;
  }, [items, filter]);
  const alerts: any[] = data?.alerts || [];
  const shopping: any[] = data?.shopping_list || [];
  const summary = data?.summary || { total_items: 0, out_of_stock: 0, low_stock: 0, expiring: 0, expired: 0 };
  const totalItems = summary.total_items ?? summary.total ?? 0;
  const lowStock = summary.low_stock ?? summary.low ?? 0;
  const categories: string[] = data?.categories || [];
  const movements: any[] = data?.movements || [];

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-4 md:px-8 py-6 pb-24 md:pb-8">
      <div className="max-w-6xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-zinc-900">Dispensa</h2>
            <p className="text-sm text-zinc-500">Scorte di casa, scadenze e lista della spesa. Le quantità cambiano solo dopo la tua conferma.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={photoInputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={e => {
                const f = e.target.files?.[0];
                e.target.value = '';
                void handlePhotoChosen(f);
              }}
            />
            <button type="button" className={BTN_DARK} onClick={() => photoInputRef.current?.click()} disabled={scanning || busy} title="Carica una foto di dispensa, frigo o scontrino">
              {scanning && draftSource === 'photo' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Camera className="h-3.5 w-3.5" />} Foto
            </button>
            <button
              type="button"
              className={micRecording ? `${BTN} bg-red-600 text-white hover:bg-red-700` : BTN_DARK}
              onClick={() => void handleMicToggle()}
              disabled={scanning && !micRecording}
              title={micRecording ? 'Ferma e analizza il comando' : 'Dì cosa aggiungere in dispensa (es. "aggiungi 2 confezioni di pasta")'}
            >
              {micRecording ? <Square className="h-3.5 w-3.5" /> : scanning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mic className="h-3.5 w-3.5" />}
              {micRecording ? 'Ferma' : 'Voce'}
            </button>
            <button type="button" className={BTN_SOFT} onClick={() => void load()} disabled={busy}>
              <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Aggiorna
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between gap-3">
            <span>{error}</span>
            <button type="button" onClick={() => setError('')} className="cursor-pointer"><X className="h-4 w-4" /></button>
          </div>
        )}

        {draftNote && !drafts && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 flex items-center justify-between gap-3">
            <span>{draftNote}</span>
            <button type="button" onClick={() => setDraftNote('')} className="cursor-pointer"><X className="h-4 w-4" /></button>
          </div>
        )}

        {drafts && (
          <div className={`${CARD} p-4 space-y-3 border-emerald-200`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-semibold text-zinc-900">
                  {draftSource === 'photo' ? 'Prodotti trovati nella foto' : 'Articoli dal comando vocale'}
                </h3>
                <p className="text-xs text-zinc-500">
                  Controlla e correggi le bozze, poi conferma: la dispensa viene aggiornata solo dopo la conferma.
                </p>
              </div>
              <button type="button" onClick={cancelDrafts} className={BTN_SOFT}><X className="h-3.5 w-3.5" /> Annulla</button>
            </div>
            {draftSource === 'voice' && draftText && (
              <div className="rounded-xl bg-[#F3F1EA] px-3 py-2 text-xs text-zinc-600">
                <span className="text-zinc-400">Ha sentito:</span> “{draftText}”
              </div>
            )}
            {drafts.length === 0 ? (
              <div className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2">
                {draftNote || 'Nessun articolo riconosciuto.'}
              </div>
            ) : (
              <div className="space-y-2">
                {drafts.map((d, idx) => {
                  const qty = Number(d.quantity.replace(',', '.')) || 1;
                  const resulting = (d.existing ? Number(d.existing_quantity) || 0 : 0) + qty;
                  return (
                    <div key={idx} className="grid grid-cols-2 md:grid-cols-12 gap-2 items-center rounded-xl border border-[#ECE9E2] p-2">
                      <input className={`${INPUT} col-span-2 md:col-span-4`} placeholder="Nome" value={d.name}
                        onChange={e => updateDraft(idx, 'name', e.target.value)} />
                      <input className={`${INPUT} md:col-span-1`} placeholder="Qtà" inputMode="decimal" value={d.quantity}
                        onChange={e => updateDraft(idx, 'quantity', e.target.value)} />
                      <input className={`${INPUT} md:col-span-1`} placeholder="Unità" value={d.unit}
                        onChange={e => updateDraft(idx, 'unit', e.target.value)} />
                      <select className={`${INPUT} md:col-span-2`} value={d.category} onChange={e => updateDraft(idx, 'category', e.target.value)}>
                        {(categories.length ? categories : ['Altro']).map(c => <option key={c} value={c}>{c}</option>)}
                      </select>
                      <input className={`${INPUT} md:col-span-2`} type="date" value={d.expires_on}
                        onChange={e => updateDraft(idx, 'expires_on', e.target.value)} />
                      <div className="flex items-center justify-between gap-1 md:col-span-2">
                        <span className="text-[11px] text-zinc-500 leading-tight">
                          {d.existing ? `già ${fmtQty(Number(d.existing_quantity))} ${d.existing_unit || d.unit} → ${fmtQty(resulting)}` : 'nuovo'}
                        </span>
                        <button type="button" onClick={() => removeDraft(idx)} className="text-zinc-400 hover:text-red-600 cursor-pointer shrink-0" title="Togli dalla bozza">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
                <div className="flex items-center justify-end gap-2 pt-1">
                  <button type="button" className={BTN_SOFT} onClick={cancelDrafts} disabled={busy}>Annulla</button>
                  <button type="button" className={BTN_DARK} onClick={() => void confirmDrafts()} disabled={busy}>
                    {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                    Conferma e aggiungi in dispensa
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {loading ? (
          <div className={`${CARD} p-8 text-sm text-zinc-500`}>Caricamento dispensa…</div>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
              {[
                { label: 'Articoli', value: totalItems, Icon: Package },
                { label: 'Esauriti', value: summary.out_of_stock ?? 0, Icon: AlertTriangle, red: (summary.out_of_stock ?? 0) > 0 },
                { label: 'Sotto soglia', value: lowStock, Icon: AlertTriangle, red: lowStock > 0 },
                { label: 'In scadenza', value: summary.expiring ?? 0, Icon: CalendarClock, amber: (summary.expiring ?? 0) > 0 },
                { label: 'Scaduti', value: summary.expired ?? 0, Icon: CalendarClock, red: (summary.expired ?? 0) > 0 },
              ].map(({ label, value, Icon, red, amber }) => (
                <div key={label} className={`${CARD} p-4`}>
                  <div className={`flex items-center gap-1.5 text-xs ${red ? 'text-red-600' : amber ? 'text-amber-600' : 'text-zinc-500'}`}>
                    <Icon className="h-3.5 w-3.5" /> {label}
                  </div>
                  <div className="mt-1 text-2xl font-semibold text-zinc-900">{value}</div>
                </div>
              ))}
            </div>

            {alerts.length > 0 && (
              <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
                <div className="text-sm font-medium text-amber-900 mb-2">Avvisi ({alerts.length})</div>
                <ul className="space-y-1 text-sm text-amber-900">
                  {alerts.slice(0, 6).map((a, idx) => <li key={idx}>• {a.message}</li>)}
                  {alerts.length > 6 && <li className="text-amber-700">…e altri {alerts.length - 6} avvisi</li>}
                </ul>
              </div>
            )}

            <div className="grid lg:grid-cols-3 gap-5">
              <div className={`${CARD} p-4 lg:col-span-2 space-y-4`}>
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-semibold text-zinc-900">Articoli</h3>
                  <div className="flex gap-1">
                    {(['all', 'alerts', 'ok'] as const).map(f => (
                      <button key={f} type="button" onClick={() => setFilter(f)}
                        className={`${BTN} ${filter === f ? 'bg-zinc-900 text-white' : 'bg-[#F3F1EA] text-zinc-600'}`}>
                        {f === 'all' ? 'Tutti' : f === 'alerts' ? 'Da controllare' : 'In ordine'}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid md:grid-cols-6 gap-2">
                  <input className={`${INPUT} md:col-span-2`} placeholder="Nuovo articolo" value={form.name}
                    onChange={e => setForm({ ...form, name: e.target.value })} onKeyDown={e => { if (e.key === 'Enter') void addItem(); }} />
                  <input className={INPUT} placeholder="Qtà" inputMode="decimal" value={form.quantity}
                    onChange={e => setForm({ ...form, quantity: e.target.value })} />
                  <input className={INPUT} placeholder="Unità" value={form.unit}
                    onChange={e => setForm({ ...form, unit: e.target.value })} />
                  <input className={INPUT} placeholder="Soglia min" inputMode="decimal" value={form.min_threshold}
                    onChange={e => setForm({ ...form, min_threshold: e.target.value })} />
                  <input className={INPUT} type="date" value={form.expires_on}
                    onChange={e => setForm({ ...form, expires_on: e.target.value })} />
                  <select className={`${INPUT} md:col-span-2`} value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
                    {(categories.length ? categories : ['Altro']).map(c => <option key={c} value={c}>{c}</option>)}
                  </select>
                  <button type="button" className={`${BTN_DARK} md:col-span-1 justify-center`} onClick={() => void addItem()} disabled={busy || !form.name.trim()}>
                    <Plus className="h-3.5 w-3.5" /> Aggiungi
                  </button>
                </div>

                {shown.length === 0 ? (
                  <div className="text-sm text-zinc-500 py-6 text-center">Nessun articolo da mostrare.</div>
                ) : (
                  <div className="divide-y divide-[#ECE9E2]">
                    {shown.map((it: any) => (
                      <div key={it.id} className="py-2.5 flex flex-wrap items-center gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="font-medium text-sm text-zinc-900 flex items-center gap-2">
                            <span className="truncate">{it.name}</span>
                            {it.out_of_stock && <span className="rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px]">Esaurito</span>}
                            {!it.out_of_stock && it.low && <span className="rounded-full bg-amber-100 text-amber-700 px-2 py-0.5 text-[10px]">Sotto soglia</span>}
                            {it.expired && <span className="rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px]">Scaduto</span>}
                            {!it.expired && it.expiring && <span className="rounded-full bg-amber-100 text-amber-700 px-2 py-0.5 text-[10px]">Scade in {it.days_left}g</span>}
                          </div>
                          <div className="text-xs text-zinc-500">
                            {it.category}{it.expires_on ? ` · scade ${it.expires_on}` : ''}{it.min_threshold > 0 ? ` · soglia ${fmtQty(it.min_threshold)}` : ''}
                          </div>
                        </div>
                        <div className="text-sm font-semibold text-zinc-800 tabular-nums">{fmtQty(Number(it.quantity))} {it.unit}</div>
                        <div className="flex items-center gap-1">
                          <button type="button" className={BTN_SOFT} disabled={busy || Number(it.quantity) <= 0} onClick={() => void consume(it, 1)} title="Consuma 1 e conferma">−1</button>
                          <button type="button" className={BTN_SOFT} disabled={busy} onClick={() => void removeItem(it)} title="Elimina"><Trash2 className="h-3.5 w-3.5" /></button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-5">
                <div className={`${CARD} p-4 space-y-3`}>
                  <div className="flex items-center justify-between">
                    <h3 className="font-semibold text-zinc-900 flex items-center gap-1.5"><ShoppingCart className="h-4 w-4" /> Lista della spesa</h3>
                    <button type="button" className={BTN_SOFT} disabled={busy} onClick={() => void mutate('/shopping/from-low', 'POST')}>
                      Da scorte basse
                    </button>
                  </div>
                  <div className="flex gap-2">
                    <input className={INPUT} placeholder="Aggiungi alla lista" value={shoppingName}
                      onChange={e => setShoppingName(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') void addShopping(); }} />
                    <input className={`${INPUT} w-16`} value={shoppingQty} inputMode="decimal" onChange={e => setShoppingQty(e.target.value)} />
                    <button type="button" className={BTN_DARK} onClick={() => void addShopping()} disabled={busy || !shoppingName.trim()}><Plus className="h-3.5 w-3.5" /></button>
                  </div>
                  {shopping.length === 0 ? (
                    <div className="text-sm text-zinc-500 py-2">Lista vuota.</div>
                  ) : (
                    <div className="space-y-1">
                      {shopping.map((s: any) => (
                        <div key={s.id} className="flex items-center gap-2 py-1.5 border-b border-[#ECE9E2] last:border-0">
                          <button type="button" disabled={busy} onClick={() => void mutate(`/shopping/${s.id}`, 'PATCH', { checked: !s.checked })}
                            className={`h-5 w-5 rounded-md border flex items-center justify-center cursor-pointer ${s.checked ? 'bg-emerald-600 border-emerald-600 text-white' : 'border-[#D8D4CA] bg-white'}`}
                            aria-label={s.checked ? 'Segna da comprare' : 'Segna comprato'}>
                            {s.checked && <Check className="h-3 w-3" />}
                          </button>
                          <span className={`flex-1 text-sm truncate ${s.checked ? 'line-through text-zinc-400' : 'text-zinc-800'}`}>
                            {s.name} <span className="text-xs text-zinc-500">· {fmtQty(Number(s.quantity))} {s.unit}</span>
                          </span>
                          <button type="button" disabled={busy} onClick={() => void mutate(`/shopping/${s.id}`, 'DELETE')} className="text-zinc-400 hover:text-red-600 cursor-pointer" title="Rimuovi">
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                      <button type="button" className={`${BTN_SOFT} mt-2`} disabled={busy || !shopping.some((s: any) => s.checked)}
                        onClick={() => void mutate('/shopping/clear-checked', 'POST')}>
                        Rimuovi spuntati
                      </button>
                    </div>
                  )}
                </div>

                <div className={`${CARD} p-4`}>
                  <h3 className="font-semibold text-zinc-900 mb-2">Ultimi movimenti</h3>
                  {movements.length === 0 ? (
                    <div className="text-sm text-zinc-500">Nessun movimento.</div>
                  ) : (
                    <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                      {movements.map((m: any) => {
                        const rawDelta = m.delta ?? m.quantity ?? 0;
                        const numDelta = Number(rawDelta);
                        const signed = Number.isFinite(numDelta)
                          ? `${numDelta > 0 ? '+' : ''}${fmtQty(numDelta)}`
                          : '0';
                        const kindLabel =
                          m.kind === 'add' ? 'Carico' : m.kind === 'consume' ? 'Consumo' : m.kind === 'update' ? 'Modifica' : m.kind;
                        return (
                          <div key={m.id} className="text-xs text-zinc-600 flex items-center justify-between gap-2">
                            <span className="truncate">{m.item_name || m.name} · {kindLabel} {signed} {m.unit}</span>
                            <span className="text-zinc-400 shrink-0">{(m.created_at || '').slice(5, 16).replace('T', ' ')}</span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
