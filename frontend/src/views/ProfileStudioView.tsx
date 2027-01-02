import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  BookOpen,
  Calendar,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  CloudSun,
  Gift,
  HeartPulse,
  Lock,
  Plus,
  RefreshCw,
  Shirt,
  Sliders,
  Sparkles,
  Square,
  UserCog,
  Volume2,
} from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { useI18n } from '../lib/i18n';
import {
  buildHeroLead,
  buildSevenDayRhythmSeries,
  computeRingDash,
  extractGiftCards,
  extractHabitCadence,
  extractOverloadWarning,
  extractPrepChecklist,
  formatCockpitDate,
  formatDressCodeLabel,
  formatEventTimeLabel,
  formatFocusWindow,
  getTimeGreeting,
  getTodayLocalIso,
  isOutfitAcceptedToday,
  loadCheckedPrepIds,
  saveCheckedPrepIds,
  toggleCheckedPrepId,
  type JournalSnapshotLike,
} from '../lib/mySpaceCockpit';
import { formatBriefingForSpeech } from '../lib/ttsPlayer';
import type {
  AdaptiveProfile,
  AdaptiveUiManifest,
  AppTab,
  CalendarEventItem,
  DecisionTrace,
  HybridInsightsResponse,
  MorningBriefing,
  OccasionPersonItem,
  OutfitSuggestion,
  SignalHistoryItem,
} from '../types';
import { MySpaceCustomizeDrawer } from '../components/MySpaceCustomizeDrawer';
import { WhyTipModal } from '../components/WhyTipModal';

interface ProfileStudioViewProps {
  getApi: ApiUrlResolver;
  profile: AdaptiveProfile | null;
  manifest: AdaptiveUiManifest;
  insights?: HybridInsightsResponse | null;
  briefing?: MorningBriefing | null;
  onBriefingUpdated?: (next: MorningBriefing | null) => void;
  onOpenTab?: (tab: AppTab) => void;
  currentAccountName?: string;
  onOpenAccountModal?: () => void;
  signalHistory: SignalHistoryItem[];
  loading: boolean;
  saving: boolean;
  error: string | null;
  onRefresh: () => Promise<void>;
  onApplyPreset: (presetId: string, merge?: boolean) => Promise<any>;
  onUpdateProfile: (patch: Partial<AdaptiveProfile>) => Promise<any>;
  onEvolveWeights: (dryRun?: boolean) => Promise<any>;
}

interface QuickNotePreview {
  id: string;
  kind: string;
  content: string;
  tags: string[];
  justSaved?: boolean;
}

type QuickCaptureTag = 'idea' | 'focus' | 'reflection' | 'gift';

const CARD = 'bg-white border border-[#ECE9E2] rounded-2xl p-4 sm:p-5 space-y-3.5 shadow-[0_1px_2px_rgba(16,16,16,0.03)]';
const BTN_SOFT =
  'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold bg-[#F3F1EA] text-zinc-700 hover:bg-[#ECE9E2] border border-[#ECE9E2] transition-colors cursor-pointer disabled:opacity-50';
const WHY_BTN =
  'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-[#FBFAF7] text-zinc-600 hover:bg-[#F3F1EA] border border-[#ECE9E2] transition-colors cursor-pointer shrink-0';

function eventDotColor(category: string | undefined): string {
  const c = String(category || '').toLowerCase();
  if (c === 'work') return 'var(--ol-primary)';
  if (c === 'fitness') return '#10b981';
  if (c === 'music' || c === 'creative') return '#6366f1';
  if (c === 'social') return '#f59e0b';
  if (c === 'formal') return '#ec4899';
  return 'var(--ol-accent)';
}

function EnergyRing({
  label,
  value,
  strokeColor,
}: {
  label: string;
  value: number;
  strokeColor: string;
}) {
  const { pct, circumference, dashOffset } = computeRingDash(value, 25);
  return (
    <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-2 py-2.5 flex flex-col items-center gap-1.5">
      <svg width="64" height="64" viewBox="0 0 64 64" role="img" aria-label={`${label}: ${pct}%`}>
        <circle
          cx="32"
          cy="32"
          r="25"
          fill="none"
          stroke="var(--ol-surface-2)"
          strokeWidth="6"
        />
        <circle
          cx="32"
          cy="32"
          r="25"
          fill="none"
          stroke={strokeColor}
          strokeWidth="6"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          strokeLinecap="round"
          transform="rotate(-90 32 32)"
          style={{ transition: 'stroke-dashoffset 0.35s ease' }}
        />
        <text
          x="32"
          y="36"
          textAnchor="middle"
          fontSize="13"
          fontWeight="700"
          fill="var(--ol-text)"
          style={{ fontVariantNumeric: 'tabular-nums' }}
        >
          {pct}%
        </text>
      </svg>
      <span className="text-[11px] font-semibold text-zinc-600 text-center leading-tight">{label}</span>
    </div>
  );
}

export function ProfileStudioView({
  getApi,
  profile,
  manifest,
  insights,
  briefing,
  onBriefingUpdated,
  onOpenTab,
  currentAccountName,
  onOpenAccountModal,
  signalHistory,
  loading,
  saving,
  error,
  onRefresh,
  onApplyPreset,
  onUpdateProfile,
  onEvolveWeights,
}: ProfileStudioViewProps) {
  const { L, lang } = useI18n();
  const cLang = lang === 'it' ? 'it' : 'en';
  const ownerId = profile?.owner_id || manifest.owner_id || 'default';
  const todayIso = getTodayLocalIso();

  // Cockpit live domain state (Calendar today, Wardrobe outfit, recent Journal notes)
  const [calendarEvents, setCalendarEvents] = useState<CalendarEventItem[] | null>(null);
  const [upcomingOccasions, setUpcomingOccasions] = useState<OccasionPersonItem[]>([]);
  const [wardrobeOutfits, setWardrobeOutfits] = useState<OutfitSuggestion[] | null>(null);
  const [wardrobeWeather, setWardrobeWeather] = useState<Record<string, any> | null>(null);
  const [wardrobeItemCount, setWardrobeItemCount] = useState<number | null>(null);
  const [recentAcceptedOutfits, setRecentAcceptedOutfits] = useState<
    Array<{ date?: string; item_ids?: string[] }>
  >([]);
  const [outfitIdx, setOutfitIdx] = useState(0);
  const [wearingBusy, setWearingBusy] = useState(false);
  const [acceptedLocalOverride, setAcceptedLocalOverride] = useState<string | null>(null);
  const [recentNotes, setRecentNotes] = useState<QuickNotePreview[]>([]);
  const [rhythmSnapshots, setRhythmSnapshots] = useState<JournalSnapshotLike[]>([]);
  const [todayJournalIndices, setTodayJournalIndices] = useState<{
    readiness_index?: number;
    rhythm_index?: number;
    load_index?: number;
  } | null>(null);
  const [todayJournalSignals, setTodayJournalSignals] = useState<{
    craft_minutes?: number | null;
    sleep_min?: number | null;
  } | null>(null);
  const [selectedRhythmIdx, setSelectedRhythmIdx] = useState<number>(6);
  const [cockpitNotice, setCockpitNotice] = useState<string | null>(null);

  // Hero Briefing Audio & Reader controls
  const [briefingExpanded, setBriefingExpanded] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [briefingBusy, setBriefingBusy] = useState<'speak' | 'ack' | 'regen' | null>(null);
  const [audioNote, setAudioNote] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  // Checklist completion persisted per owner
  const [checkedPrepByOwner, setCheckedPrepByOwner] = useState<Record<string, Record<string, number>>>(() => ({
    [ownerId]: loadCheckedPrepIds(ownerId),
  }));
  const checkedPrep = useMemo(
    () => checkedPrepByOwner[ownerId] ?? loadCheckedPrepIds(ownerId),
    [checkedPrepByOwner, ownerId],
  );

  // Quick Journal Capture
  const [noteDraft, setNoteDraft] = useState('');
  const [noteTag, setNoteTag] = useState<QuickCaptureTag>('idea');
  const [savingNote, setSavingNote] = useState(false);

  // Habits +1 logging
  const [loggingHabitId, setLoggingHabitId] = useState<string | null>(null);
  const [justLoggedHabitId, setJustLoggedHabitId] = useState<string | null>(null);

  // Gift suggestions per occasion
  const [giftBusyId, setGiftBusyId] = useState<string | null>(null);
  const [giftExtraIdeas, setGiftExtraIdeas] = useState<Record<string, string[]>>({});
  const [giftIdeaCursor, setGiftIdeaCursor] = useState<Record<string, number>>({});

  // Slide-over Customize Drawer & Why Modal
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerFocus, setDrawerFocus] = useState<'profile' | 'habits' | 'privacy'>('profile');
  const [whyModal, setWhyModal] = useState<{
    open: boolean;
    title: string;
    decisionType: string;
    trace: DecisionTrace | null;
    loading: boolean;
  }>({ open: false, title: '', decisionType: 'energy', trace: null, loading: false });

  const stopAudio = useCallback(() => {
    if (audioRef.current) {
      try {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      } catch {
        /* noop */
      }
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      try {
        URL.revokeObjectURL(audioUrlRef.current);
      } catch {
        /* noop */
      }
      audioUrlRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        /* noop */
      }
    }
    setSpeaking(false);
  }, []);

  useEffect(() => () => stopAudio(), [stopAudio]);

  const loadCockpitDomains = useCallback(async () => {
    const cityParam = profile?.preferences?.city?.trim() || '';
    const wParams = new URLSearchParams({ lang });
    if (cityParam) wParams.set('city', cityParam);

    const [calRes, wardRes, journalRes, briefRes] = await Promise.all([
      fetch(getApi(`/api/calendar/overview?start=${todayIso}&end=${todayIso}&days=30`)).catch(() => null),
      fetch(getApi(`/api/wardrobe/overview?${wParams.toString()}`)).catch(() => null),
      fetch(getApi('/api/journal/overview?days=7')).catch(() => null),
      !briefing
        ? fetch(getApi(`/api/briefing/today?lang=${encodeURIComponent(lang)}`)).catch(() => null)
        : Promise.resolve(null),
    ]);

    if (calRes && calRes.ok) {
      const calData = await calRes.json().catch(() => null);
      if (Array.isArray(calData?.events)) setCalendarEvents(calData.events);
      if (Array.isArray(calData?.upcoming_occasions)) setUpcomingOccasions(calData.upcoming_occasions);
    }
    if (wardRes && wardRes.ok) {
      const wData = await wardRes.json().catch(() => null);
      const rawOutfits = wData?.outfits ?? wData?.suggestions;
      if (Array.isArray(rawOutfits)) setWardrobeOutfits(rawOutfits);
      if (wData?.weather) setWardrobeWeather(wData.weather);
      if (Array.isArray(wData?.items)) setWardrobeItemCount(wData.items.length);
      if (Array.isArray(wData?.recent_accepted_outfits)) {
        setRecentAcceptedOutfits(wData.recent_accepted_outfits);
      }
    }
    if (journalRes && journalRes.ok) {
      const jData = await journalRes.json().catch(() => null);
      if (Array.isArray(jData?.notes)) {
        setRecentNotes(
          jData.notes.slice(0, 3).map((n: any) => ({
            id: String(n.id),
            kind: String(n.kind || 'note'),
            content: String(n.content || n.title || ''),
            tags: Array.isArray(n.tags) ? n.tags : [],
          })),
        );
      }
      if (Array.isArray(jData?.snapshots)) setRhythmSnapshots(jData.snapshots);
      if (jData?.indices) setTodayJournalIndices(jData.indices);
      if (jData?.today_signals) setTodayJournalSignals(jData.today_signals);
    }
    if (briefRes && briefRes.ok) {
      const bData = await briefRes.json().catch(() => null);
      const resolvedBrief = bData?.briefing || (bData?.id ? bData : null);
      if (resolvedBrief) onBriefingUpdated?.(resolvedBrief);
    }
  }, [getApi, lang, todayIso, profile?.preferences?.city, briefing, onBriefingUpdated]);

  useEffect(() => {
    let active = true;
    const run = async () => {
      if (!active) return;
      await loadCockpitDomains();
    };
    void run();
    return () => {
      active = false;
    };
  }, [loadCockpitDomains]);

  const handleRefreshAll = async () => {
    setCockpitNotice(null);
    await Promise.all([onRefresh(), loadCockpitDomains()]);
  };

  // Derived cockpit data (prefer live domain fetch, fallback cleanly to briefing payload)
  const todayEvents: CalendarEventItem[] = useMemo(() => {
    if (calendarEvents !== null) return calendarEvents;
    const fromBrief = briefing?.payload?.agenda;
    return Array.isArray(fromBrief) ? fromBrief : [];
  }, [calendarEvents, briefing]);

  const availableOutfits: OutfitSuggestion[] = useMemo(() => {
    if (wardrobeOutfits !== null && wardrobeOutfits.length > 0) return wardrobeOutfits;
    const briefOutfits = briefing?.payload?.outfit?.outfits;
    if (Array.isArray(briefOutfits) && briefOutfits.length > 0) return briefOutfits;
    const briefItems = briefing?.payload?.outfit?.items;
    if (Array.isArray(briefItems) && briefItems.length > 0) {
      return [
        {
          items: briefItems,
          item_ids: briefItems.map(i => i.id),
          occasion_label: briefing?.payload?.outfit?.target_dress_code || 'casual',
          score: 85,
          reason: '',
        },
      ];
    }
    return [];
  }, [wardrobeOutfits, briefing]);

  const activeOutfit = availableOutfits.length > 0 ? availableOutfits[outfitIdx % availableOutfits.length] : null;
  const activeOutfitKey = activeOutfit
    ? (activeOutfit.item_ids || activeOutfit.items?.map(i => i.id) || []).join(',')
    : '';
  const isWearingCurrent =
    (acceptedLocalOverride !== null && acceptedLocalOverride === activeOutfitKey) ||
    isOutfitAcceptedToday(recentAcceptedOutfits, todayIso, activeOutfit);

  const weather = wardrobeWeather?.available
    ? wardrobeWeather
    : briefing?.payload?.weather?.available
      ? briefing.payload.weather
      : wardrobeWeather || briefing?.payload?.weather || null;

  const energy = insights?.energy_budget || briefing?.payload?.energy_budget || null;
  const overloadMsg = extractOverloadWarning(energy, cLang);
  const rhythmSeries = useMemo(
    () =>
      buildSevenDayRhythmSeries({
        snapshots: rhythmSnapshots,
        todayIndices: todayJournalIndices,
        todaySignals: todayJournalSignals,
        todayIso,
        lang: cLang,
      }),
    [rhythmSnapshots, todayJournalIndices, todayJournalSignals, todayIso, cLang],
  );
  const selectedRhythmDay = rhythmSeries.days[Math.max(0, Math.min(6, selectedRhythmIdx))] || rhythmSeries.days[6];
  const prepItems = useMemo(() => extractPrepChecklist(insights, cLang), [insights, cLang]);
  const prepRemaining = useMemo(
    () => prepItems.filter(item => !checkedPrep[item.id]).length,
    [prepItems, checkedPrep],
  );
  const habitItems = useMemo(
    () => extractHabitCadence(insights, profile?.roles, cLang),
    [insights, profile?.roles, cLang],
  );
  const giftCards = useMemo(
    () => extractGiftCards(insights, upcomingOccasions, cLang),
    [insights, upcomingOccasions, cLang],
  );

  const [nowDate] = useState(() => new Date());
  const greetingText = getTimeGreeting(nowDate.getHours(), currentAccountName, cLang);
  const formattedDate = formatCockpitDate(nowDate, cLang);
  const heroLead = buildHeroLead({
    energy,
    todayEvents,
    prepRemaining,
    lang: cLang,
  });

  // Actions
  const handleGenerateBriefing = async (force = true): Promise<MorningBriefing | null> => {
    setBriefingBusy('regen');
    setAudioNote(null);
    try {
      const res = await fetch(
        getApi(`/api/briefing/generate?force=${force ? 'true' : 'false'}&lang=${encodeURIComponent(lang)}`),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ force, lang }),
        },
      );
      if (res.ok) {
        const data = await res.json().catch(() => null);
        const nextBrief = (data?.briefing || (data?.id ? data : null)) as MorningBriefing | null;
        if (nextBrief) {
          onBriefingUpdated?.(nextBrief);
          return nextBrief;
        }
      }
    } catch {
      setAudioNote(L('Impossibile generare il briefing in questo momento.', 'Unable to generate briefing right now.'));
    } finally {
      setBriefingBusy(null);
    }
    return null;
  };

  const handleListenBriefing = async () => {
    if (speaking) {
      stopAudio();
      return;
    }
    setAudioNote(null);
    let targetBriefing = briefing || null;
    if (!targetBriefing) {
      targetBriefing = await handleGenerateBriefing(false);
      if (!targetBriefing) return;
    }

    setBriefingBusy('speak');
    try {
      const res = await fetch(getApi(`/api/briefing/${encodeURIComponent(targetBriefing.id)}/speak`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: lang }),
      });
      const ct = res.headers.get('content-type') || '';
      if (res.ok && ct.includes('audio/')) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        audioUrlRef.current = url;
        const el = new Audio(url);
        audioRef.current = el;
        el.onended = () => stopAudio();
        el.onerror = () => stopAudio();
        setSpeaking(true);
        await el.play();
        return;
      }
      const data = await res.json().catch(() => null);
      const b64 = data?.wav_b64 || data?.audio_b64 || '';
      if (res.ok && b64) {
        const bin = atob(b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const blob = new Blob([bytes], { type: 'audio/wav' });
        const url = URL.createObjectURL(blob);
        audioUrlRef.current = url;
        const el = new Audio(url);
        audioRef.current = el;
        el.onended = () => stopAudio();
        el.onerror = () => stopAudio();
        setSpeaking(true);
        await el.play();
        return;
      }
      if (data?.reason === 'audio_unavailable_local_only') {
        setAudioNote(
          L(
            'Motore vocale locale non installato in modalità Local-Only: uso la voce di sistema.',
            'Local TTS engine not installed in Local-Only mode: falling back to system speech.',
          ),
        );
      }
      const rawSpeech = targetBriefing.spoken_script || targetBriefing.text_md || '';
      const speechText = formatBriefingForSpeech(rawSpeech, cLang);
      if (typeof window !== 'undefined' && 'speechSynthesis' in window && speechText) {
        const utter = new SpeechSynthesisUtterance(speechText);
        utter.lang = cLang === 'it' ? 'it-IT' : 'en-US';
        utter.onend = () => setSpeaking(false);
        utter.onerror = () => setSpeaking(false);
        setSpeaking(true);
        window.speechSynthesis.speak(utter);
      }
    } catch {
      setAudioNote(L('Impossibile riprodurre il briefing vocale.', 'Unable to play voice briefing.'));
    } finally {
      setBriefingBusy(null);
    }
  };

  const handleAckBriefing = async () => {
    if (!briefing) return;
    setBriefingBusy('ack');
    try {
      const res = await fetch(getApi(`/api/briefing/${encodeURIComponent(briefing.id)}/ack`), {
        method: 'POST',
      });
      if (res.ok) {
        const data = await res.json().catch(() => null);
        onBriefingUpdated?.(
          data?.briefing || { ...briefing, acknowledged_at: new Date().toISOString() },
        );
      }
    } catch {
      /* noop */
    } finally {
      setBriefingBusy(null);
    }
  };

  const handleWearToday = async () => {
    if (!activeOutfit || wearingBusy) return;
    const itemIds = (activeOutfit.item_ids || activeOutfit.items?.map(i => i.id) || []).filter(Boolean);
    if (itemIds.length === 0) {
      onOpenTab?.('wardrobe');
      return;
    }
    setWearingBusy(true);
    try {
      const res = await fetch(getApi('/api/wardrobe/outfits/accept'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          date: todayIso,
          occasion_label: activeOutfit.occasion_label || 'daily',
          item_ids: itemIds,
          weather_summary: activeOutfit.weather_summary || weather?.summary_text || '',
          score: Number(activeOutfit.score) || 85,
          reason: activeOutfit.reason || 'Accepted from My Space cockpit',
        }),
      });
      if (res.ok) {
        setAcceptedLocalOverride(itemIds.join(','));
        setRecentAcceptedOutfits(prev => [{ date: todayIso, item_ids: itemIds }, ...prev]);
        setCockpitNotice(L('Outfit registrato per oggi nel Guardaroba.', 'Outfit logged for today in Wardrobe.'));
      }
    } catch {
      /* noop */
    } finally {
      setWearingBusy(false);
    }
  };

  const handleTogglePrepCheck = (stepId: string) => {
    const next = toggleCheckedPrepId(checkedPrep, stepId);
    setCheckedPrepByOwner(prev => ({ ...prev, [ownerId]: next }));
    saveCheckedPrepIds(ownerId, next);
  };

  const handleSaveQuickNote = async () => {
    const text = noteDraft.trim();
    if (!text || savingNote) return;
    setSavingNote(true);
    const kind = noteTag === 'idea' ? 'idea' : noteTag === 'reflection' ? 'reflection' : 'note';
    const tags = [noteTag];
    try {
      const res = await fetch(getApi('/api/journal/notes'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind,
          title: '',
          content: text,
          tags,
          pinned: false,
        }),
      });
      if (res.ok) {
        const data = await res.json().catch(() => null);
        const created = data?.note;
        setNoteDraft('');
        setRecentNotes(prev => [
          {
            id: String(created?.id || `local_${Date.now()}`),
            kind,
            content: text,
            tags,
            justSaved: true,
          },
          ...prev.slice(0, 2),
        ]);
      }
    } catch {
      /* noop */
    } finally {
      setSavingNote(false);
    }
  };

  const handleLogHabitSession = async (roleId: string) => {
    if (loggingHabitId) return;
    setLoggingHabitId(roleId);
    try {
      const res = await fetch(getApi('/api/journal/signals/ingest'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          date: todayIso,
          source: 'my_space_habit',
          extra: {
            habit_role_id: roleId,
            habit_increment: 1,
          },
        }),
      });
      if (res.ok) {
        setJustLoggedHabitId(roleId);
        await onRefresh();
        window.setTimeout(() => {
          setJustLoggedHabitId(prev => (prev === roleId ? null : prev));
        }, 1600);
      }
    } catch {
      /* noop */
    } finally {
      setLoggingHabitId(null);
    }
  };

  const handleSuggestMoreGifts = async (occasionId: string) => {
    if (!occasionId || giftBusyId) return;
    // If we already fetched extra ideas for this occasion, cycle to the next idea immediately if more than 1
    const existing = giftExtraIdeas[occasionId];
    if (existing && existing.length > 1) {
      setGiftIdeaCursor(prev => ({
        ...prev,
        [occasionId]: ((prev[occasionId] || 0) + 1) % existing.length,
      }));
      return;
    }

    setGiftBusyId(occasionId);
    try {
      const res = await fetch(
        getApi(`/api/calendar/occasions/${encodeURIComponent(occasionId)}/suggest-gifts`),
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ lang, use_ai: true, save: true }),
        },
      );
      if (res.ok) {
        const data = await res.json().catch(() => null);
        const rawIdeas = Array.isArray(data?.ideas)
          ? data.ideas
          : Array.isArray(data?.gift_ideas)
            ? data.gift_ideas
            : [];
        const titles: string[] = rawIdeas
          .map((item: any) =>
            typeof item === 'string'
              ? item.trim()
              : `${String(item?.title || '').trim()}${item?.rationale ? ` — ${String(item.rationale).trim()}` : ''}`,
          )
          .filter(Boolean);
        if (titles.length > 0) {
          setGiftExtraIdeas(prev => ({ ...prev, [occasionId]: titles }));
          setGiftIdeaCursor(prev => ({ ...prev, [occasionId]: 0 }));
        }
      }
    } catch {
      /* noop */
    } finally {
      setGiftBusyId(null);
    }
  };

  const openWhyModal = async (decisionType: string, title: string, localTrace?: DecisionTrace | null) => {
    setWhyModal({
      open: true,
      title,
      decisionType,
      trace: localTrace || insights?.trace || null,
      loading: true,
    });
    try {
      const res = await fetch(getApi('/api/hybrid/explain'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision_type: decisionType, lang }),
      });
      if (res.ok) {
        const data = await res.json().catch(() => null);
        const resolved = (data?.trace || (data?.deterministic_factors ? data : null)) as DecisionTrace | null;
        if (resolved) {
          setWhyModal(prev => (prev.open ? { ...prev, trace: resolved, loading: false } : prev));
          return;
        }
      }
    } catch {
      /* keep local trace fallback */
    }
    setWhyModal(prev => (prev.open ? { ...prev, loading: false } : prev));
  };

  const weatherBadgeText = weather?.available
    ? `${weather.city || profile?.preferences?.city || ''} ${weather.temp_c !== undefined && weather.temp_c !== null ? `${Math.round(Number(weather.temp_c))}°C` : ''}${weather.summary_text ? ` · ${weather.summary_text}` : ''}`.trim()
    : profile?.local_only
      ? L('Solo locale · Meteo offline', 'Local-Only · Weather offline')
      : profile?.preferences?.city
        ? `${profile.preferences.city} · ${L('Meteo offline', 'Weather offline')}`
        : L('Imposta città per il meteo', 'Set city for weather');

  const isBriefingAcked = Boolean(briefing?.acknowledged_at);

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-3 sm:px-6 md:px-8 py-4 sm:py-5 pb-24 md:pb-8">
      <div className="max-w-6xl mx-auto space-y-4">
        {/* TOP HERO COMMAND STRIP */}
        <section className="bg-white border border-[#ECE9E2] rounded-2xl p-4 sm:p-5 shadow-[0_1px_2px_rgba(16,16,16,0.03)] space-y-3.5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5 min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setDrawerFocus('profile');
                    setDrawerOpen(true);
                  }}
                  className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold cursor-pointer transition-opacity hover:opacity-90"
                  style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
                >
                  <CloudSun className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate max-w-[240px]">{weatherBadgeText}</span>
                </button>

                <span className="text-[11.5px] text-zinc-500 capitalize">
                  {formattedDate}
                  {briefing
                    ? ` · ${isBriefingAcked ? L('Briefing letto', 'Briefing read') : L('Briefing del giorno pronto', 'Morning Briefing ready')}`
                    : ''}
                </span>

                {profile?.local_only && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-[#F3F1EA] text-zinc-700 border border-[#ECE9E2]">
                    <Lock className="h-3 w-3" />
                    {L('Local-Only', 'Local-Only')}
                  </span>
                )}
              </div>

              <h1 className="ol-display-serif text-2xl sm:text-[28px] font-semibold text-zinc-900 leading-tight">
                {greetingText}
              </h1>
              <p className="text-xs sm:text-[13px] text-zinc-600 leading-relaxed max-w-2xl">
                {heroLead}
              </p>
            </div>

            {/* Hero Primary Action Bar */}
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={briefingBusy === 'speak' || briefingBusy === 'regen'}
                onClick={() => void handleListenBriefing()}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50 ${
                  speaking ? 'bg-rose-600 text-white hover:bg-rose-700' : 'ol-btn-primary'
                }`}
              >
                {speaking ? <Square className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
                <span>
                  {speaking
                    ? L('Stop Voce', 'Stop Audio')
                    : briefing
                      ? L('Ascolta Briefing', 'Listen to Briefing')
                      : L('Genera & Ascolta', 'Generate & Listen')}
                </span>
              </button>

              {briefing && (
                <button
                  type="button"
                  onClick={() => setBriefingExpanded(v => !v)}
                  className={BTN_SOFT}
                  aria-expanded={briefingExpanded}
                >
                  <span>{briefingExpanded ? L('Nascondi testo', 'Hide brief') : L('Leggi', 'Read brief')}</span>
                  {briefingExpanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  setDrawerFocus('profile');
                  setDrawerOpen(true);
                }}
                className={BTN_SOFT}
              >
                <Sliders className="h-3.5 w-3.5" />
                <span>{L('Personalizza Spazio', 'Customize Space')}</span>
              </button>

              {onOpenAccountModal && (
                <button
                  type="button"
                  onClick={onOpenAccountModal}
                  className="h-8 w-8 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-zinc-700 inline-flex items-center justify-center cursor-pointer transition-colors"
                  title={L('Account locale', 'Local account')}
                  aria-label={L('Account locale', 'Local account')}
                >
                  <UserCog className="h-3.5 w-3.5" />
                </button>
              )}

              <button
                type="button"
                disabled={loading}
                onClick={() => void handleRefreshAll()}
                className="h-8 w-8 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-zinc-700 inline-flex items-center justify-center cursor-pointer transition-colors disabled:opacity-50"
                title={L('Aggiorna tutto', 'Refresh all')}
                aria-label={L('Aggiorna tutto', 'Refresh all')}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          {/* Compact Quick-Jump App Bar + Active Focus Profile Pill */}
          <div className="pt-2.5 border-t border-[#ECE9E2] flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {onOpenTab && (
                <>
                  <button
                    type="button"
                    onClick={() => onOpenTab('journal')}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[#FBFAF7] text-zinc-700 hover:bg-[#F3F1EA] border border-[#ECE9E2] transition-colors cursor-pointer"
                  >
                    <BookOpen className="h-3 w-3" /> {L('Diario & Idee', 'Journal & Ideas')}
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenTab('calendar')}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[#FBFAF7] text-zinc-700 hover:bg-[#F3F1EA] border border-[#ECE9E2] transition-colors cursor-pointer"
                  >
                    <Calendar className="h-3 w-3" /> {L('Calendario', 'Calendar')}
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenTab('wardrobe')}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[#FBFAF7] text-zinc-700 hover:bg-[#F3F1EA] border border-[#ECE9E2] transition-colors cursor-pointer"
                  >
                    <Shirt className="h-3 w-3" /> {L('Guardaroba', 'Wardrobe')}
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenTab('health')}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[#FBFAF7] text-zinc-700 hover:bg-[#F3F1EA] border border-[#ECE9E2] transition-colors cursor-pointer"
                  >
                    <HeartPulse className="h-3 w-3" /> {L('Salute', 'Health')}
                  </button>
                </>
              )}
            </div>

            <button
              type="button"
              onClick={() => {
                setDrawerFocus('profile');
                setDrawerOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[#FBFAF7] text-zinc-600 hover:text-zinc-900 border border-[#ECE9E2] cursor-pointer"
            >
              <Sparkles className="h-3 w-3" style={{ color: 'var(--ol-accent)' }} />
              <span>{manifest.display_role_summary || manifest.archetype}</span>
            </button>
          </div>

          {audioNote && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
              {audioNote}
            </div>
          )}

          {/* Expandable Briefing Reader */}
          {briefing && briefingExpanded && (
            <div className="rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                  {L('Sintesi del Giorno', "Today's Full Briefing")} · {briefing.date}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={briefingBusy === 'regen'}
                    onClick={() => void handleGenerateBriefing(true)}
                    className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-white text-zinc-700 hover:bg-[#F3F1EA] border border-[#ECE9E2] cursor-pointer disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3 w-3 ${briefingBusy === 'regen' ? 'animate-spin' : ''}`} />
                    {L('Rigenera', 'Regenerate')}
                  </button>
                  {!isBriefingAcked && (
                    <button
                      type="button"
                      disabled={briefingBusy === 'ack'}
                      onClick={() => void handleAckBriefing()}
                      className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-100 cursor-pointer disabled:opacity-50"
                    >
                      <Check className="h-3 w-3" />
                      {L('Segna letto', 'Mark read')}
                    </button>
                  )}
                </div>
              </div>
              <div className="text-xs text-zinc-700 leading-relaxed prose prose-sm max-w-none max-h-64 overflow-y-auto">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {briefing.text_md || briefing.spoken_script}
                </ReactMarkdown>
              </div>
            </div>
          )}
        </section>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
            {error}
          </div>
        )}

        {cockpitNotice && (
          <div
            className="rounded-2xl px-4 py-2 text-xs font-medium flex items-center justify-between gap-2"
            style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
          >
            <span>{cockpitNotice}</span>
            <button
              type="button"
              onClick={() => setCockpitNotice(null)}
              className="text-[11px] font-semibold opacity-75 hover:opacity-100 cursor-pointer"
            >
              ✕
            </button>
          </div>
        )}

        {/* 2-COLUMN PERSONAL COMMAND COCKPIT */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* LEFT COLUMN (7/12): TODAY'S ACTIONS */}
          <div className="lg:col-span-7 space-y-4">
            {/* CARD 1: TODAY'S PLAN & OUTFIT */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Piano di Oggi & Outfit', "Today's Plan & Outfit")}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L(
                      "Agenda in ordine orario abbinata all'outfit adatto al meteo",
                      "Chronological schedule paired with today's weather-ready outfit",
                    )}
                  </p>
                </div>
                <button
                  type="button"
                  className={WHY_BTN}
                  onClick={() =>
                    void openWhyModal(
                      'outfit',
                      L('Piano di Oggi & Outfit', "Today's Plan & Outfit"),
                      activeOutfit?.trace || null,
                    )
                  }
                >
                  {L('Perché?', 'Why?')}
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
                {/* Timeline Box */}
                <div className="sm:col-span-7 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3 flex flex-col justify-between gap-2.5">
                  {todayEvents.length === 0 ? (
                    <div className="py-3 space-y-2">
                      <p className="text-xs text-zinc-600 leading-relaxed">
                        {L(
                          'Nessun evento in programma oggi — giornata libera per le tue priorità.',
                          'No events scheduled today — open canvas for deep focus.',
                        )}
                      </p>
                      {onOpenTab && (
                        <button
                          type="button"
                          onClick={() => onOpenTab('calendar')}
                          className="inline-flex items-center gap-1 text-[11.5px] font-semibold cursor-pointer hover:underline"
                          style={{ color: 'var(--ol-accent)' }}
                        >
                          <Plus className="h-3.5 w-3.5" />
                          {L('Aggiungi nel Calendario', 'Add in Calendar')}
                        </button>
                      )}
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {todayEvents.slice(0, 5).map(ev => (
                        <div
                          key={ev.id}
                          className="grid grid-cols-[50px_12px_1fr] items-center gap-2 text-xs"
                        >
                          <span className="font-mono text-[11px] text-zinc-500 tabular-nums">
                            {formatEventTimeLabel(ev, cLang)}
                          </span>
                          <span
                            className="h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: eventDotColor(ev.category) }}
                          />
                          <div className="min-w-0">
                            <div className="font-medium text-zinc-900 truncate">{ev.title}</div>
                            {ev.location && (
                              <div className="text-[10.5px] text-zinc-500 truncate">{ev.location}</div>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {onOpenTab && todayEvents.length > 0 && (
                    <div className="pt-1.5 border-t border-[#ECE9E2] flex justify-between items-center text-[11px]">
                      <span className="text-zinc-500">
                        {todayEvents.length}{' '}
                        {todayEvents.length === 1 ? L('impegno', 'event') : L('impegni', 'events')}
                      </span>
                      <button
                        type="button"
                        onClick={() => onOpenTab('calendar')}
                        className="font-semibold hover:underline cursor-pointer inline-flex items-center gap-0.5"
                        style={{ color: 'var(--ol-accent)' }}
                      >
                        {L('Apri Calendario', 'Open Calendar')}
                        <ChevronRight className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Outfit Box */}
                <div className="sm:col-span-5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3 flex flex-col justify-between gap-3">
                  {activeOutfit && activeOutfit.items?.length > 0 ? (
                    <>
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-1.5">
                          <span
                            className="inline-flex items-center gap-1 text-[10.5px] font-bold uppercase tracking-wide"
                            style={{ color: 'var(--ol-accent)' }}
                          >
                            <Shirt className="h-3.5 w-3.5" />
                            {formatDressCodeLabel(activeOutfit.occasion_label, cLang)}
                            {weather?.available && weather?.temp_c !== undefined && weather?.temp_c !== null
                              ? ` · ${Math.round(Number(weather.temp_c))}°C`
                              : ''}
                          </span>
                          {availableOutfits.length > 1 && (
                            <button
                              type="button"
                              onClick={() => setOutfitIdx(i => (i + 1) % availableOutfits.length)}
                              className="text-[10.5px] font-semibold text-zinc-500 hover:text-zinc-900 cursor-pointer"
                            >
                              {L('Altro', 'Swap')}
                            </button>
                          )}
                        </div>
                        <div className="text-xs font-semibold text-zinc-900 leading-snug">
                          {activeOutfit.items.map(it => it.name).join(' + ')}
                        </div>
                        <p className="text-[11px] text-zinc-500 leading-snug">
                          {weather?.available && weather?.is_rain_likely
                            ? L('Pioggia prevista: porta uno strato impermeabile.', 'Rain likely: add a waterproof layer.')
                            : L('Abbinato al meteo e agli impegni di oggi.', "Matched to today's weather & schedule.")}
                        </p>
                      </div>

                      <button
                        type="button"
                        disabled={wearingBusy}
                        onClick={() => void handleWearToday()}
                        className={`w-full rounded-full px-3 py-2 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50 ${
                          isWearingCurrent ? '' : 'ol-btn-primary'
                        }`}
                        style={
                          isWearingCurrent
                            ? { backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }
                            : undefined
                        }
                      >
                        {wearingBusy
                          ? L('Salvataggio...', 'Saving...')
                          : isWearingCurrent
                            ? L('Scelto per Oggi ✓', 'Wearing Today ✓')
                            : L('Indossa Oggi', 'Wear Today')}
                      </button>
                    </>
                  ) : (
                    <div className="space-y-2.5 flex flex-col justify-between h-full">
                      <div className="space-y-1">
                        <div
                          className="inline-flex items-center gap-1 text-[10.5px] font-bold uppercase tracking-wide"
                          style={{ color: 'var(--ol-accent)' }}
                        >
                          <Shirt className="h-3.5 w-3.5" />
                          {L('Outfit del Giorno', "Today's Outfit")}
                        </div>
                        <p className="text-[11.5px] text-zinc-500 leading-relaxed">
                          {wardrobeItemCount === 0
                            ? L(
                                'Aggiungi alcuni capi nel Guardaroba per ricevere abbinamenti adatti al meteo.',
                                'Add a few garments in Wardrobe to get weather-matched daily outfits.',
                              )
                            : L(
                                'Apri il Guardaroba per generare o scegliere il tuo outfit di oggi.',
                                "Open Wardrobe to pick or customize today's outfit.",
                              )}
                        </p>
                      </div>
                      {onOpenTab && (
                        <button
                          type="button"
                          onClick={() => onOpenTab('wardrobe')}
                          className="w-full rounded-full px-3 py-1.5 text-xs font-semibold bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 border border-[#ECE9E2] cursor-pointer transition-colors"
                        >
                          {L('Apri Guardaroba', 'Open Wardrobe')}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </section>

            {/* CARD 2: NEXT 72 HOURS: ACTION CHECKLIST */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Prossime 72 Ore: Cosa Preparare', 'Next 72 Hours: Action Checklist')}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L(
                      'Cose utili da anticipare tra Calendario, Guardaroba e Dispensa',
                      'Things worth preparing ahead across Calendar, Wardrobe & Pantry',
                    )}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span
                    className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold tabular-nums"
                    style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
                  >
                    {prepRemaining === 0
                      ? L('Tutto pronto ✓', 'All clear ✓')
                      : L(`${prepRemaining} rimaste`, `${prepRemaining} left`)}
                  </span>
                  <button
                    type="button"
                    className={WHY_BTN}
                    onClick={() =>
                      void openWhyModal(
                        'cascade',
                        L('Prossime 72 Ore: Cosa Preparare', 'Next 72 Hours: Action Checklist'),
                        null,
                      )
                    }
                  >
                    {L('Perché?', 'Why?')}
                  </button>
                </div>
              </div>

              {prepItems.length === 0 ? (
                <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3.5 py-3 text-xs text-zinc-600">
                  {L(
                    'Nessuna preparazione urgente nelle prossime 72 ore — sei già in anticipo.',
                    'All clear — nothing urgent to prepare in the next 72 hours.',
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  {prepItems.slice(0, 6).map(item => {
                    const done = Boolean(checkedPrep[item.id]);
                    return (
                      <div
                        key={item.id}
                        className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2.5 flex items-center justify-between gap-2.5"
                      >
                        <div className="flex items-start gap-2.5 min-w-0 flex-1">
                          <button
                            type="button"
                            role="checkbox"
                            aria-checked={done}
                            aria-label={item.title}
                            onClick={() => handleTogglePrepCheck(item.id)}
                            className="mt-0.5 h-[18px] w-[18px] rounded-[6px] border flex items-center justify-center shrink-0 cursor-pointer transition-colors"
                            style={
                              done
                                ? {
                                    backgroundColor: 'var(--ol-primary)',
                                    borderColor: 'var(--ol-primary)',
                                    color: 'var(--ol-primary-fg)',
                                  }
                                : {
                                    backgroundColor: 'var(--ol-surface-3)',
                                    borderColor: 'var(--ol-border-soft)',
                                  }
                            }
                          >
                            {done && <Check className="h-3 w-3" strokeWidth={3} />}
                          </button>
                          <div className="min-w-0 flex-1">
                            <div
                              className={`text-xs font-semibold text-zinc-900 leading-snug ${
                                done ? 'line-through opacity-55' : ''
                              }`}
                            >
                              {item.title}
                            </div>
                            <div className="text-[11px] text-zinc-500 mt-0.5 truncate">
                              {item.sourceLabel}
                              {item.detail ? ` · ${item.detail}` : ''}
                            </div>
                          </div>
                        </div>

                        {item.actionTab && onOpenTab && (
                          <button
                            type="button"
                            onClick={() => onOpenTab(item.actionTab!)}
                            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer shrink-0"
                            title={`${L('Apri', 'Open')} ${item.sourceLabel}`}
                            aria-label={`${L('Apri', 'Open')} ${item.sourceLabel}`}
                          >
                            <ChevronRight className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* CARD 3: QUICK CAPTURE TO JOURNAL */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Cattura Rapida nel Diario', 'Quick Capture to Journal')}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L(
                      "Salva un pensiero, un appunto o un'idea regalo senza uscire dallo Spazio Personale",
                      'Save a thought, meeting takeaway, or gift idea without leaving My Space',
                    )}
                  </p>
                </div>
                {onOpenTab && (
                  <button
                    type="button"
                    onClick={() => onOpenTab('journal')}
                    className="text-[11.5px] font-semibold hover:underline cursor-pointer shrink-0 inline-flex items-center gap-0.5"
                    style={{ color: 'var(--ol-accent)' }}
                  >
                    {L('Apri Diario', 'Open Journal')}
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              <textarea
                rows={2}
                value={noteDraft}
                onChange={e => setNoteDraft(e.target.value)}
                onKeyDown={e => {
                  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                    e.preventDefault();
                    void handleSaveQuickNote();
                  }
                }}
                placeholder={L(
                  "Scrivi un pensiero, un'idea o uno stato rapido...",
                  'Jot down a thought, spark, or quick check-in...',
                )}
                className="w-full rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] px-3 py-2.5 text-xs sm:text-[13px] text-zinc-900 outline-none focus:border-[var(--ol-accent)] resize-y min-h-[68px]"
              />

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  {(
                    [
                      { id: 'idea', label: L('Idea', 'Idea') },
                      { id: 'focus', label: L('Focus', 'Focus') },
                      { id: 'reflection', label: L('Riflessione', 'Reflection') },
                      { id: 'gift', label: L('Regalo', 'Gift') },
                    ] as const
                  ).map(chip => {
                    const active = noteTag === chip.id;
                    return (
                      <button
                        key={chip.id}
                        type="button"
                        onClick={() => setNoteTag(chip.id)}
                        className="rounded-full px-2.5 py-1 text-[11px] font-semibold border transition-colors cursor-pointer"
                        style={
                          active
                            ? {
                                backgroundColor: 'var(--ol-mint)',
                                color: 'var(--ol-accent)',
                                borderColor: 'transparent',
                              }
                            : {
                                backgroundColor: 'var(--ol-bg)',
                                color: 'var(--ol-text-muted)',
                                borderColor: 'var(--ol-border)',
                              }
                        }
                      >
                        {chip.label}
                      </button>
                    );
                  })}
                </div>

                <button
                  type="button"
                  disabled={!noteDraft.trim() || savingNote}
                  onClick={() => void handleSaveQuickNote()}
                  className="ol-btn-primary inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50"
                >
                  {savingNote ? L('Salvataggio...', 'Saving...') : L('Salva nel Diario', 'Save to Journal')}
                </button>
              </div>

              {recentNotes.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  {recentNotes.map(n => (
                    <div
                      key={n.id}
                      className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2 flex items-center justify-between gap-2 text-xs"
                    >
                      <span className="truncate text-zinc-800">
                        <span className="font-semibold text-zinc-500 mr-1.5">
                          [{(n.tags[0] || n.kind).toUpperCase()}]
                        </span>
                        {n.content}
                      </span>
                      {n.justSaved && (
                        <span
                          className="px-2 py-0.5 rounded-full text-[10.5px] font-semibold shrink-0"
                          style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
                        >
                          ✓ {L('Salvato', 'Saved')}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* RIGHT COLUMN (5/12): CAPACITY, HABITS & RELATIONSHIPS */}
          <div className="lg:col-span-5 space-y-4">
            {/* CARD 4: TODAY'S ENERGY & FOCUS RINGS */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Energia & Focus Oggi', "Today's Energy & Focus")}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L('Calcolato da riposo e impegni di oggi', "Balanced from rest & today's schedule")}
                  </p>
                </div>
                <button
                  type="button"
                  className={WHY_BTN}
                  onClick={() =>
                    void openWhyModal(
                      'energy',
                      L('Energia & Focus Oggi', "Today's Energy & Focus"),
                      energy?.trace || null,
                    )
                  }
                >
                  {L('Perché?', 'Why?')}
                </button>
              </div>

              {energy ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-3 gap-2">
                    <EnergyRing
                      label={L('Fisico', 'Physical')}
                      value={energy.physical_budget}
                      strokeColor="var(--ol-primary)"
                    />
                    <EnergyRing
                      label={L('Focus Mentale', 'Mental Focus')}
                      value={energy.cognitive_budget}
                      strokeColor="var(--ol-accent)"
                    />
                    <EnergyRing
                      label={L('Creativo', 'Creative')}
                      value={energy.creative_budget}
                      strokeColor="#6366f1"
                    />
                  </div>

                  <div
                    className="rounded-xl px-3 py-2 text-[11.5px] font-medium flex items-center gap-2"
                    style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
                  >
                    <Sparkles className="h-3.5 w-3.5 shrink-0" />
                    <span>{formatFocusWindow(energy.recommended_focus_window, cLang)}</span>
                  </div>

                  {overloadMsg && (
                    <div className="rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-[11.5px] text-amber-900 leading-snug">
                      {overloadMsg}
                    </div>
                  )}
                </div>
              ) : (
                <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3.5 py-3 text-xs text-zinc-500">
                  {L(
                    'Aggiungi eventi in Calendario o registra uno stato nel Diario per stimare la tua energia di oggi.',
                    "Add events in Calendar or log a check-in in Journal to estimate today's energy.",
                  )}
                </div>
              )}
            </section>

            {/* CARD 4B: 7-DAY RHYTHM & LOAD INTERACTIVE SVG CHART (B+) */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Ritmo & Carico 7 Giorni', '7-Day Rhythm & Load')}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L('Tocca un giorno per vedere prontezza, carico e focus', 'Select any day to inspect readiness, load & focus')}
                  </p>
                </div>
                <div className="flex items-center gap-2 text-[10.5px] font-semibold text-zinc-500 shrink-0">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full" style={{ backgroundColor: 'var(--ol-primary)' }} />
                    {L('Prontezza', 'Readiness')}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-amber-500" />
                    {L('Carico', 'Load')}
                  </span>
                </div>
              </div>

              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3 space-y-2">
                <svg
                  viewBox="0 0 280 96"
                  className="w-full h-24 overflow-visible"
                  role="img"
                  aria-label={L('Grafico ritmo e carico ultimi 7 giorni', '7-day rhythm and load chart')}
                >
                  {[22, 49, 76].map(y => (
                    <line
                      key={y}
                      x1="12"
                      y1={y}
                      x2="268"
                      y2={y}
                      stroke="var(--ol-surface-2)"
                      strokeWidth="1"
                      strokeDasharray="3 3"
                    />
                  ))}
                  {rhythmSeries.readinessAreaPath && (
                    <path
                      d={rhythmSeries.readinessAreaPath}
                      fill="var(--ol-primary)"
                      fillOpacity="0.11"
                    />
                  )}
                  <polyline
                    fill="none"
                    stroke="#f59e0b"
                    strokeWidth="2"
                    strokeDasharray="4 3"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={rhythmSeries.loadPolyline}
                  />
                  <polyline
                    fill="none"
                    stroke="var(--ol-primary)"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={rhythmSeries.readinessPolyline}
                  />
                  {rhythmSeries.days.map((day, idx) => {
                    const active = idx === selectedRhythmIdx;
                    return (
                      <g
                        key={day.date}
                        role="button"
                        tabIndex={0}
                        aria-label={`${day.dayLabel} ${day.date}: ${day.readiness}%`}
                        aria-pressed={active}
                        onClick={() => setSelectedRhythmIdx(idx)}
                        onKeyDown={e => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedRhythmIdx(idx);
                          }
                        }}
                        className="cursor-pointer outline-none"
                      >
                        <rect
                          x={day.x - 16}
                          y={4}
                          width={32}
                          height={88}
                          rx={6}
                          fill={active ? 'var(--ol-primary)' : 'transparent'}
                          fillOpacity={active ? 0.08 : 0}
                        />
                        <circle
                          cx={day.x}
                          cy={day.loadY}
                          r={active ? 3.6 : 2.5}
                          fill="#f59e0b"
                        />
                        <circle
                          cx={day.x}
                          cy={day.readinessY}
                          r={active ? 4.8 : 3.2}
                          fill="var(--ol-primary)"
                          stroke="var(--ol-surface)"
                          strokeWidth="1.6"
                        />
                        <text
                          x={day.x}
                          y={94}
                          textAnchor="middle"
                          fontSize="9.5"
                          fontWeight={active ? '700' : '500'}
                          fill={active ? 'var(--ol-text)' : 'var(--ol-text-muted)'}
                        >
                          {day.dayLabel}
                        </text>
                      </g>
                    );
                  })}
                </svg>

                {selectedRhythmDay && (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-[#ECE9E2] text-[11px] text-zinc-700">
                    <span className="font-semibold text-zinc-900">
                      {selectedRhythmDay.dayLabel} · {selectedRhythmDay.date.slice(5)}
                    </span>
                    <div className="flex flex-wrap items-center gap-2.5 tabular-nums">
                      <span>
                        {L('Prontezza', 'Readiness')}{' '}
                        <strong style={{ color: 'var(--ol-accent)' }}>{selectedRhythmDay.readiness}%</strong>
                      </span>
                      <span>
                        {L('Carico', 'Load')}{' '}
                        <strong className="text-amber-700">{selectedRhythmDay.load}%</strong>
                      </span>
                      {selectedRhythmDay.focusMinutes > 0 && (
                        <span>
                          {L('Focus', 'Focus')} <strong>{selectedRhythmDay.focusMinutes}m</strong>
                        </span>
                      )}
                      {selectedRhythmDay.sleepHours !== null && (
                        <span>
                          {L('Sonno', 'Sleep')} <strong>{selectedRhythmDay.sleepHours}h</strong>
                        </span>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </section>

            {/* CARD 5: WEEKLY HABITS & GOALS */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Obiettivi & Ritmo Settimanale', 'Weekly Habits & Goals')}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L('Registra una sessione completata con un tocco', 'Log a completed session with one tap')}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setDrawerFocus('habits');
                    setDrawerOpen(true);
                  }}
                  className={WHY_BTN}
                >
                  {L('Modifica', 'Edit')}
                </button>
              </div>

              {habitItems.length === 0 ? (
                <button
                  type="button"
                  onClick={() => {
                    setDrawerFocus('habits');
                    setDrawerOpen(true);
                  }}
                  className="w-full text-left rounded-xl border border-dashed border-[#ECE9E2] bg-[#FBFAF7] hover:bg-[#F3F1EA] px-3.5 py-3 text-xs text-zinc-600 transition-colors cursor-pointer"
                >
                  {L(
                    'Aggiungi una routine o passione in Personalizza Spazio per monitorare le tue sessioni settimanali.',
                    'Add a habit or passion in Customize Space to track your weekly sessions.',
                  )}
                </button>
              ) : (
                <div className="space-y-2.5">
                  {habitItems.slice(0, 5).map(habit => {
                    const pct = Math.min(100, Math.round((habit.sessions7d / habit.targetPerWeek) * 100));
                    const isBusy = loggingHabitId === habit.roleId;
                    const justLogged = justLoggedHabitId === habit.roleId;
                    return (
                      <div
                        key={habit.roleId}
                        className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2.5 flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex items-center justify-between gap-2 text-xs">
                            <span className="font-semibold text-zinc-900 truncate">{habit.label}</span>
                            <span className="font-mono text-[11.5px] text-zinc-600 tabular-nums shrink-0">
                              {habit.sessions7d} / {habit.targetPerWeek}
                            </span>
                          </div>
                          <div className="h-1.5 rounded-full bg-[#ECE9E2] overflow-hidden">
                            <div
                              className="h-full rounded-full transition-all duration-300"
                              style={{
                                width: `${Math.max(habit.sessions7d > 0 ? 8 : 0, pct)}%`,
                                backgroundColor:
                                  habit.status === 'on_track'
                                    ? 'var(--ol-primary)'
                                    : habit.status === 'needs_attention'
                                      ? '#f59e0b'
                                      : 'var(--ol-accent)',
                              }}
                            />
                          </div>
                          <div className="flex items-center gap-2 text-[10.5px] text-zinc-500">
                            <span>{habit.statusLabel}</span>
                            {habit.streakDays > 0 && (
                              <span>
                                · {habit.streakDays}d {L('di fila', 'streak')}
                              </span>
                            )}
                          </div>
                        </div>

                        <button
                          type="button"
                          disabled={Boolean(loggingHabitId)}
                          onClick={() => void handleLogHabitSession(habit.roleId)}
                          className="rounded-full px-3 py-1.5 text-xs font-semibold border transition-colors cursor-pointer disabled:opacity-50 shrink-0"
                          style={
                            justLogged
                              ? {
                                  backgroundColor: 'var(--ol-mint)',
                                  color: 'var(--ol-accent)',
                                  borderColor: 'transparent',
                                }
                              : {
                                  backgroundColor: 'var(--ol-surface)',
                                  color: 'var(--ol-text)',
                                  borderColor: 'var(--ol-border)',
                                }
                          }
                          aria-label={`${L('Registra una sessione per', 'Log 1 session for')} ${habit.label}`}
                        >
                          {isBusy ? '…' : justLogged ? '✓' : '+1'}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* CARD 6: BIRTHDAYS & GIFT IDEAS */}
            <section className={CARD}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-zinc-900">
                    {L('Ricorrenze & Idee Regalo', 'Birthdays & Gift Ideas')}
                  </h2>
                  <p className="text-[11.5px] text-zinc-500 mt-0.5">
                    {L(
                      'Abbinate dai tuoi appunti e conversazioni locali',
                      'Matched from your local notes & conversations',
                    )}
                  </p>
                </div>
                <button
                  type="button"
                  className={WHY_BTN}
                  onClick={() =>
                    void openWhyModal(
                      'gift',
                      L('Ricorrenze & Idee Regalo', 'Birthdays & Gift Ideas'),
                      null,
                    )
                  }
                >
                  {L('Perché?', 'Why?')}
                </button>
              </div>

              {giftCards.length === 0 ? (
                <button
                  type="button"
                  onClick={() => onOpenTab?.('calendar')}
                  className="w-full text-left rounded-xl border border-dashed border-[#ECE9E2] bg-[#FBFAF7] hover:bg-[#F3F1EA] px-3.5 py-3 text-xs text-zinc-600 transition-colors cursor-pointer flex items-center gap-2.5"
                >
                  <Gift className="h-4 w-4 text-rose-500 shrink-0" />
                  <span>
                    {L(
                      'Aggiungi compleanni o ricorrenze nel Calendario per ricevere idee regalo dai tuoi appunti locali.',
                      'Add birthdays or special dates in Calendar to get gift ideas from your local notes.',
                    )}
                  </span>
                </button>
              ) : (
                <div className="space-y-2.5">
                  {giftCards.slice(0, 3).map(card => {
                    const extra = giftExtraIdeas[card.occasionId];
                    const cursor = giftIdeaCursor[card.occasionId] || 0;
                    const activeIdea =
                      extra && extra.length > 0
                        ? extra[cursor % extra.length]
                        : card.ideas[0] || '';
                    const isBusy = giftBusyId === card.occasionId;
                    return (
                      <div
                        key={card.occasionId}
                        className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="min-w-0">
                            <span className="text-xs font-semibold text-zinc-900">
                              {card.personName}
                            </span>
                            <span className="text-[11px] text-zinc-500">
                              {' '}
                              · {card.occasionTypeLabel}
                            </span>
                          </div>
                          <span className="px-2.5 py-0.5 rounded-full text-[10.5px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 shrink-0">
                            {card.countdownLabel}
                          </span>
                        </div>

                        <div className="text-xs text-zinc-700 leading-snug">
                          {activeIdea ? (
                            <>
                              <span className="font-semibold text-zinc-500">
                                {L('Idea:', 'Idea:')}{' '}
                              </span>
                              {activeIdea}
                            </>
                          ) : (
                            <span className="text-zinc-500">{card.evidenceHint}</span>
                          )}
                        </div>

                        {activeIdea && (
                          <div className="text-[10.5px] text-zinc-500">{card.evidenceHint}</div>
                        )}

                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleSuggestMoreGifts(card.occasionId)}
                            className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-[11px] font-semibold bg-[#F3F1EA] text-zinc-700 hover:bg-[#ECE9E2] border border-[#ECE9E2] transition-colors cursor-pointer disabled:opacity-50"
                          >
                            <Sparkles className="h-3 w-3" />
                            {isBusy
                              ? L('Cerco idee...', 'Finding ideas...')
                              : extra && extra.length > 1
                                ? L(`Altra idea (${(cursor % extra.length) + 1}/${extra.length})`, `Next idea (${(cursor % extra.length) + 1}/${extra.length})`)
                                : L('Altre idee regalo', 'Suggest more ideas')}
                          </button>

                          {onOpenTab && (
                            <button
                              type="button"
                              onClick={() => onOpenTab('calendar')}
                              className="text-[11px] font-semibold text-zinc-500 hover:text-zinc-900 cursor-pointer"
                            >
                              {L('Apri Calendario', 'Open Calendar')}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        </div>
      </div>

      {/* SLIDE-OVER CUSTOMIZE SPACE & PRIVACY DRAWER */}
      <MySpaceCustomizeDrawer
        open={drawerOpen}
        initialFocusSection={drawerFocus}
        profile={profile}
        manifest={manifest}
        signalHistory={signalHistory}
        saving={saving}
        onClose={() => setDrawerOpen(false)}
        onApplyPreset={onApplyPreset}
        onUpdateProfile={onUpdateProfile}
        onEvolveWeights={onEvolveWeights}
      />

      {/* PLAIN-LANGUAGE "WHY THIS TIP?" MODAL */}
      <WhyTipModal
        open={whyModal.open}
        title={whyModal.title}
        decisionType={whyModal.decisionType}
        trace={whyModal.trace}
        loading={whyModal.loading}
        onClose={() => setWhyModal(prev => ({ ...prev, open: false }))}
      />
    </div>
  );
}
