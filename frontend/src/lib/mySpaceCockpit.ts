/**
 * Pure domain helpers, plain-language formatters, and local persistence utilities
 * for Omniko's My Space — Proposal B (Personal Command Cockpit).
 *
 * Zero React/DOM side effects outside guarded localStorage helpers so every
 * function can be directly unit-tested with `node --test`.
 */
import type {
  AdaptiveRole,
  AdaptiveSignalWeights,
  AppTab,
  CalendarEventItem,
  CraftCadenceItem,
  DecisionTrace,
  EnergyBudgetInsight,
  EnergyOverloadWarning,
  GiftMemoryLink,
  HybridInsightsResponse,
  OccasionPersonItem,
  OutfitSuggestion,
  PrepCascadeStep,
  SignalHistoryItem,
} from '../types.ts';

export type CockpitLang = 'en' | 'it';

export interface NormalizedPrepItem {
  id: string;
  kind: string;
  title: string;
  detail: string;
  priority: 'high' | 'medium' | 'low';
  actionTab: AppTab | null;
  sourceLabel: string;
}

export interface NormalizedHabitItem {
  roleId: string;
  label: string;
  category: string;
  sessions7d: number;
  targetPerWeek: number;
  streakDays: number;
  momentumScore: number;
  status: 'on_track' | 'warming_up' | 'needs_attention' | 'resting';
  statusLabel: string;
}

export interface NormalizedGiftCard {
  occasionId: string;
  personName: string;
  relationship: string;
  occasionType: string;
  occasionTypeLabel: string;
  daysUntil: number;
  countdownLabel: string;
  ideas: string[];
  evidenceHint: string;
  budgetHint: string;
}

export interface PrioritySliderValues {
  sleepRecovery: number;
  scheduleLoad: number;
  weeklyHabits: number;
  prepAndGifts: number;
}

export interface PlainExplanation {
  bullets: string[];
  summary: string;
}

const VALID_ACTION_TABS = new Set<AppTab>([
  'wardrobe',
  'calendar',
  'pantry',
  'journal',
  'health',
  'profile',
]);

const CHECKLIST_TTL_MS = 7 * 24 * 60 * 60 * 1000;

export function getTodayLocalIso(now: Date = new Date()): string {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function getTimeGreeting(hour: number, accountName: string | undefined, lang: CockpitLang): string {
  const cleanName = (accountName || '').trim();
  const h = Number.isFinite(hour) ? ((Math.floor(hour) % 24) + 24) % 24 : 9;
  let base: string;
  if (lang === 'it') {
    base = h < 12 ? 'Buongiorno' : h < 18 ? 'Buon pomeriggio' : 'Buonasera';
  } else {
    base = h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
  }
  return cleanName ? `${base}, ${cleanName}` : base;
}

export function formatCockpitDate(now: Date, lang: CockpitLang): string {
  try {
    return new Intl.DateTimeFormat(lang === 'it' ? 'it-IT' : 'en-US', {
      weekday: 'long',
      month: 'short',
      day: 'numeric',
    }).format(now);
  } catch {
    return getTodayLocalIso(now);
  }
}

export function formatFocusWindow(code: string | undefined, lang: CockpitLang): string {
  const key = String(code || '').trim().toLowerCase();
  if (key === 'morning_deep_work') {
    return lang === 'it' ? 'Focus migliore: lavoro profondo al mattino' : 'Best focus: morning deep work';
  }
  if (key === 'active_block_then_light_admin') {
    return lang === 'it'
      ? 'Ritmo consigliato: blocco attivo, poi attività leggere'
      : 'Best pace: active block first, light admin later';
  }
  if (key === 'low_friction_maintenance') {
    return lang === 'it'
      ? 'Ritmo consigliato: attività leggere e sostenibili'
      : 'Best pace: light, low-friction tasks today';
  }
  return lang === 'it' ? 'Ritmo giornaliero bilanciato' : 'Balanced daily rhythm';
}

export function formatEventTimeLabel(ev: Pick<CalendarEventItem, 'start_at' | 'all_day'>, lang: CockpitLang): string {
  const raw = String(ev.start_at || '').trim();
  if (ev.all_day || raw.length === 10) {
    return lang === 'it' ? 'Giorno' : 'All day';
  }
  const tIdx = raw.indexOf('T');
  if (tIdx !== -1 && raw.length >= tIdx + 6) {
    return raw.slice(tIdx + 1, tIdx + 6);
  }
  if (/^\d{2}:\d{2}/.test(raw)) {
    return raw.slice(0, 5);
  }
  return lang === 'it' ? 'Oggi' : 'Today';
}

export function formatDressCodeLabel(code: string | undefined, lang: CockpitLang): string {
  const c = String(code || '').trim().toLowerCase();
  if (c === 'smart_casual') return 'Smart Casual';
  if (c === 'formal') return lang === 'it' ? 'Formale' : 'Formal';
  if (c === 'sport') return lang === 'it' ? 'Sportivo' : 'Activewear';
  if (c === 'stage') return lang === 'it' ? 'Palco' : 'Stage';
  return 'Casual';
}

export function formatOccasionType(type: string | undefined, lang: CockpitLang): string {
  const t = String(type || '').trim().toLowerCase();
  if (t === 'birthday') return lang === 'it' ? 'Compleanno' : 'Birthday';
  if (t === 'anniversary') return lang === 'it' ? 'Anniversario' : 'Anniversary';
  if (t === 'milestone') return lang === 'it' ? 'Traguardo' : 'Milestone';
  return lang === 'it' ? 'Ricorrenza' : 'Occasion';
}

export function formatOccasionCountdown(daysUntil: number, lang: CockpitLang): string {
  const d = Math.max(0, Math.round(Number(daysUntil) || 0));
  if (d === 0) return lang === 'it' ? 'Oggi' : 'Today';
  if (d === 1) return lang === 'it' ? 'Domani' : 'Tomorrow';
  return lang === 'it' ? `Tra ${d} giorni` : `In ${d} days`;
}

export function buildHeroLead(params: {
  energy?: EnergyBudgetInsight | null;
  todayEvents: CalendarEventItem[];
  prepRemaining: number;
  lang: CockpitLang;
}): string {
  const { energy, todayEvents, prepRemaining, lang } = params;
  const focus = formatFocusWindow(energy?.recommended_focus_window, lang);
  const evCount = todayEvents.length;

  if (evCount > 0) {
    const nextEv = todayEvents[0];
    const timeStr = formatEventTimeLabel(nextEv, lang);
    if (lang === 'it') {
      const evSummary =
        evCount === 1
          ? `1 impegno oggi (${timeStr} · ${nextEv.title}).`
          : `${evCount} impegni oggi, prossimo alle ${timeStr} (${nextEv.title}).`;
      return `${evSummary} ${focus}.`;
    }
    const evSummary =
      evCount === 1
        ? `1 event today (${timeStr} · ${nextEv.title}).`
        : `${evCount} events today, starting at ${timeStr} (${nextEv.title}).`;
    return `${evSummary} ${focus}.`;
  }

  if (prepRemaining > 0) {
    return lang === 'it'
      ? `Agenda libera oggi e ${prepRemaining} preparativi in vista nelle prossime 72 ore. ${focus}.`
      : `Open schedule today with ${prepRemaining} prep items in the next 72 hours. ${focus}.`;
  }

  return lang === 'it'
    ? `Agenda libera oggi — spazio ideale per le tue priorità. ${focus}.`
    : `Clear schedule today — great window for your top priorities. ${focus}.`;
}

export function computeRingDash(pct: number, radius = 25): {
  pct: number;
  circumference: number;
  dashOffset: number;
} {
  const clamped = Math.max(0, Math.min(100, Math.round(Number.isFinite(pct) ? pct : 0)));
  const circumference = Number((2 * Math.PI * radius).toFixed(2));
  const dashOffset = Number((circumference * (1 - clamped / 100)).toFixed(2));
  return { pct: clamped, circumference, dashOffset };
}

export function extractOverloadWarning(
  energy: EnergyBudgetInsight | null | undefined,
  lang: CockpitLang,
): string | null {
  if (!energy || !Array.isArray(energy.overload_warnings) || energy.overload_warnings.length === 0) {
    return null;
  }
  const first = energy.overload_warnings[0] as EnergyOverloadWarning | string;
  if (typeof first === 'string') return first.trim() || null;
  const msg = lang === 'it' ? (first.message_it || first.message_en) : (first.message_en || first.message_it);
  return (msg || '').trim() || null;
}

function sourceLabelForTab(tab: AppTab | null, kind: string, lang: CockpitLang): string {
  if (tab === 'wardrobe' || kind.includes('outfit') || kind.includes('laundry') || kind.includes('weather')) {
    return lang === 'it' ? 'Guardaroba' : 'Wardrobe';
  }
  if (tab === 'pantry' || kind.includes('nutrition')) {
    return lang === 'it' ? 'Dispensa' : 'Pantry';
  }
  if (tab === 'calendar' || kind.includes('gift')) {
    return lang === 'it' ? 'Calendario' : 'Calendar';
  }
  if (tab === 'journal') {
    return lang === 'it' ? 'Diario' : 'Journal';
  }
  return lang === 'it' ? 'Preparazione' : 'Prep';
}

export function extractPrepChecklist(
  insights: HybridInsightsResponse | null | undefined,
  lang: CockpitLang,
): NormalizedPrepItem[] {
  const raw = insights?.prep_cascades;
  const list: PrepCascadeStep[] = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.cascades)
      ? raw.cascades
      : [];

  return list.map((step, idx) => {
    const rawTab = String(step.action_tab || '').trim().toLowerCase() as AppTab;
    const actionTab = VALID_ACTION_TABS.has(rawTab) ? rawTab : null;
    const title =
      lang === 'it'
        ? (step.title_it || step.title || step.title_en || step.source_event || step.kind || 'Preparazione')
        : (step.title_en || step.title || step.title_it || step.source_event || step.kind || 'Prep item');
    const detail =
      (lang === 'it' ? step.detail_it : step.detail_en) ||
      step.detail ||
      (Array.isArray(step.items) && step.items.length > 0 ? step.items.join(', ') : step.source_event || '');
    const prioRaw = String(step.priority || 'medium').toLowerCase();
    const priority: 'high' | 'medium' | 'low' =
      prioRaw === 'high' ? 'high' : prioRaw === 'low' ? 'low' : 'medium';

    return {
      id: String(step.id || `${step.kind || 'prep'}_${idx}_${title.slice(0, 24)}`),
      kind: String(step.kind || 'prep'),
      title: String(title).trim(),
      detail: String(detail).trim(),
      priority,
      actionTab,
      sourceLabel: sourceLabelForTab(actionTab, String(step.kind || ''), lang),
    };
  });
}

export function extractHabitCadence(
  insights: HybridInsightsResponse | null | undefined,
  profileRoles: AdaptiveRole[] | undefined,
  lang: CockpitLang,
): NormalizedHabitItem[] {
  const raw = insights?.craft_cadence;
  const cadenceList: CraftCadenceItem[] = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.roles)
      ? raw.roles
      : [];

  const mapStatus = (rawStatus: string): { status: NormalizedHabitItem['status']; label: string } => {
    const s = String(rawStatus || '').toLowerCase();
    if (s === 'on_track') {
      return { status: 'on_track', label: lang === 'it' ? 'In linea' : 'On track' };
    }
    if (s === 'drifting') {
      return { status: 'needs_attention', label: lang === 'it' ? 'Da riprendere' : 'Needs attention' };
    }
    if (s === 'warming_up') {
      return { status: 'warming_up', label: lang === 'it' ? 'In avvio' : 'Warming up' };
    }
    return { status: 'resting', label: lang === 'it' ? 'In pausa' : 'Resting' };
  };

  if (cadenceList.length > 0) {
    return cadenceList.map((c, idx) => {
      const mapped = mapStatus(c.status);
      return {
        roleId: String(c.role_id || c.id || `role_${idx}`),
        label: String(c.label || `Habit ${idx + 1}`),
        category: String(c.category || 'custom'),
        sessions7d: Math.max(0, Math.round(Number(c.sessions_last_7d) || 0)),
        targetPerWeek: Math.max(1, Math.round(Number(c.target_per_week) || 3)),
        streakDays: Math.max(0, Math.round(Number(c.streak_days) || 0)),
        momentumScore: Math.max(0, Math.min(100, Math.round(Number(c.momentum_score) || 0))),
        status: mapped.status,
        statusLabel: mapped.label,
      };
    });
  }

  return (profileRoles || []).map((r, idx) => ({
    roleId: String(r.id || `role_${idx}`),
    label: String(r.label || `Habit ${idx + 1}`),
    category: String(r.category || 'custom'),
    sessions7d: 0,
    targetPerWeek: Math.max(1, Math.round(Number(r.cadence_target_per_week) || 3)),
    streakDays: 0,
    momentumScore: 0,
    status: 'resting',
    statusLabel: lang === 'it' ? 'In pausa' : 'Resting',
  }));
}

export function extractGiftCards(
  insights: HybridInsightsResponse | null | undefined,
  upcomingOccasions: OccasionPersonItem[] | undefined,
  lang: CockpitLang,
): NormalizedGiftCard[] {
  const raw = insights?.gift_links;
  const links: GiftMemoryLink[] = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.links)
      ? raw.links
      : [];

  const seenIds = new Set<string>();
  const cards: NormalizedGiftCard[] = [];

  for (const g of links) {
    const id = String(g.occasion_id || g.person_name);
    if (seenIds.has(id)) continue;
    seenIds.add(id);

    const ideas = [
      ...(Array.isArray(g.candidate_gifts) ? g.candidate_gifts : []),
      ...(Array.isArray(g.gift_ideas) ? g.gift_ideas : []),
    ]
      .map(s => String(s || '').trim())
      .filter(Boolean);

    const firstEvidence = g.evidence?.[0];
    const evidenceHint = firstEvidence?.snippet
      ? (firstEvidence.source === 'journal'
          ? (lang === 'it' ? 'Abbinata dal tuo Diario locale' : 'Matched from your local Journal')
          : (lang === 'it' ? 'Abbinata dai tuoi ricordi locali' : 'Matched from your local notes'))
      : (lang === 'it' ? 'Dagli interessi salvati in Calendario' : 'From saved interests in Calendar');

    cards.push({
      occasionId: id,
      personName: String(g.person_name || ''),
      relationship: String(g.relationship || ''),
      occasionType: String(g.occasion_type || 'birthday'),
      occasionTypeLabel: formatOccasionType(g.occasion_type, lang),
      daysUntil: Math.max(0, Math.round(Number(g.days_until) || 0)),
      countdownLabel: formatOccasionCountdown(Number(g.days_until) || 0, lang),
      ideas: Array.from(new Set(ideas)),
      evidenceHint,
      budgetHint: String(g.budget_hint || ''),
    });
  }

  for (const occ of upcomingOccasions || []) {
    const id = String(occ.id || occ.person_name);
    if (seenIds.has(id)) continue;
    if (occ.days_until === undefined || occ.days_until === null || occ.days_until > 30) continue;
    seenIds.add(id);

    const ideas = (Array.isArray(occ.gift_ideas) ? occ.gift_ideas : [])
      .map(s => String(s || '').trim())
      .filter(Boolean);

    cards.push({
      occasionId: id,
      personName: String(occ.person_name || ''),
      relationship: String(occ.relationship || ''),
      occasionType: String(occ.occasion_type || 'birthday'),
      occasionTypeLabel: formatOccasionType(occ.occasion_type, lang),
      daysUntil: Math.max(0, Math.round(Number(occ.days_until) || 0)),
      countdownLabel: formatOccasionCountdown(Number(occ.days_until) || 0, lang),
      ideas,
      evidenceHint:
        Array.isArray(occ.interests) && occ.interests.length > 0
          ? `${lang === 'it' ? 'Interessi:' : 'Interests:'} ${occ.interests.slice(0, 3).join(', ')}`
          : (lang === 'it' ? 'In arrivo nel tuo Calendario' : 'Coming up in your Calendar'),
      budgetHint: String(occ.budget_hint || ''),
    });
  }

  cards.sort((a, b) => a.daysUntil - b.daysUntil || a.personName.localeCompare(b.personName));
  return cards;
}

export function isOutfitAcceptedToday(
  recentAccepted: Array<{ date?: string; item_ids?: string[] }> | undefined,
  todayIso: string,
  suggestion?: OutfitSuggestion | null,
): boolean {
  if (!Array.isArray(recentAccepted) || recentAccepted.length === 0) return false;
  const todays = recentAccepted.filter(o => String(o?.date || '').slice(0, 10) === todayIso);
  if (todays.length === 0) return false;
  if (!suggestion) return true;
  const targetIds = (suggestion.item_ids || suggestion.items?.map(i => i.id) || [])
    .filter(Boolean)
    .slice()
    .sort()
    .join(',');
  if (!targetIds) return true;
  return todays.some(o => {
    const ids = (Array.isArray(o.item_ids) ? o.item_ids : []).filter(Boolean).slice().sort().join(',');
    return ids === targetIds;
  });
}

// ---------------------------------------------------------------------------
// Checklist Local Persistence (7-day auto-pruning per owner)
// ---------------------------------------------------------------------------

function checklistStorageKey(ownerId: string): string {
  return `omniko:myspace:checklist:${(ownerId || 'default').trim() || 'default'}`;
}

export function pruneCheckedPrepMap(
  raw: Record<string, number>,
  nowMs: number = Date.now(),
): Record<string, number> {
  const next: Record<string, number> = {};
  for (const [k, ts] of Object.entries(raw || {})) {
    if (typeof ts === 'number' && Number.isFinite(ts) && nowMs - ts <= CHECKLIST_TTL_MS) {
      next[k] = ts;
    }
  }
  return next;
}

export function toggleCheckedPrepId(
  prev: Record<string, number>,
  stepId: string,
  nowMs: number = Date.now(),
): Record<string, number> {
  const next = pruneCheckedPrepMap(prev, nowMs);
  if (next[stepId]) {
    delete next[stepId];
  } else {
    next[stepId] = nowMs;
  }
  return next;
}

export function loadCheckedPrepIds(ownerId: string, nowMs: number = Date.now()): Record<string, number> {
  try {
    if (typeof localStorage === 'undefined') return {};
    const raw = localStorage.getItem(checklistStorageKey(ownerId));
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return {};
    return pruneCheckedPrepMap(parsed as Record<string, number>, nowMs);
  } catch {
    return {};
  }
}

export function saveCheckedPrepIds(ownerId: string, map: Record<string, number>): void {
  try {
    if (typeof localStorage === 'undefined') return;
    localStorage.setItem(checklistStorageKey(ownerId), JSON.stringify(map));
  } catch {
    /* ignore quota/privacy mode errors */
  }
}

// ---------------------------------------------------------------------------
// Plain-Language Priority Sliders <-> AdaptiveSignalWeights
// ---------------------------------------------------------------------------

function clampWeight(val: number): number {
  if (!Number.isFinite(val)) return 1.0;
  return Math.round(Math.max(0.4, Math.min(1.8, val)) * 100) / 100;
}

export function signalWeightsToSliders(weights?: Partial<AdaptiveSignalWeights> | null): PrioritySliderValues {
  const w = weights || {};
  const sleep = Number(w.sleep ?? 1.0);
  const recovery = Number(w.recovery ?? 1.0);
  const calendarLoad = Number(w.calendar_load ?? 1.0);
  const craft = Number(w.craft_cadence ?? 1.0);
  const wardrobe = Number(w.wardrobe_weather ?? 1.0);
  const gift = Number(w.gift_lookahead ?? 1.0);

  return {
    sleepRecovery: clampWeight((sleep + recovery) / 2),
    scheduleLoad: clampWeight(calendarLoad),
    weeklyHabits: clampWeight(craft),
    prepAndGifts: clampWeight((wardrobe + gift) / 2),
  };
}

export function slidersToSignalWeights(
  sliders: PrioritySliderValues,
  existing?: Partial<AdaptiveSignalWeights> | null,
): AdaptiveSignalWeights {
  return {
    sleep: clampWeight(sliders.sleepRecovery),
    recovery: clampWeight(sliders.sleepRecovery),
    activity: clampWeight(Number(existing?.activity ?? 1.0)),
    calendar_load: clampWeight(sliders.scheduleLoad),
    craft_cadence: clampWeight(sliders.weeklyHabits),
    wardrobe_weather: clampWeight(sliders.prepAndGifts),
    gift_lookahead: clampWeight(sliders.prepAndGifts),
  };
}

export function formatPriorityLevel(val: number, lang: CockpitLang): string {
  if (val >= 1.3) return lang === 'it' ? 'Alta' : 'High';
  if (val <= 0.75) return lang === 'it' ? 'Leggera' : 'Light';
  return lang === 'it' ? 'Bilanciata' : 'Balanced';
}

export function formatSignalHistoryPlain(item: SignalHistoryItem, lang: CockpitLang): string {
  const names: Record<string, { en: string; it: string }> = {
    sleep: { en: 'Sleep balance', it: 'Equilibrio sonno' },
    recovery: { en: 'Recovery cues', it: 'Segnali di recupero' },
    activity: { en: 'Daily movement', it: 'Movimento quotidiano' },
    calendar_load: { en: 'Schedule load', it: 'Carico agenda' },
    craft_cadence: { en: 'Weekly habits', it: 'Abitudini settimanali' },
    wardrobe_weather: { en: 'Outfit & weather', it: 'Outfit e meteo' },
    gift_lookahead: { en: 'Birthday reminders', it: 'Promemoria ricorrenze' },
  };
  const label = names[item.signal_type]?.[lang] || item.signal_type.replace(/_/g, ' ');
  const direction =
    item.delta > 0.01
      ? (lang === 'it' ? 'priorità aumentata' : 'priority increased')
      : item.delta < -0.01
        ? (lang === 'it' ? 'priorità alleggerita' : 'priority relaxed')
        : (lang === 'it' ? 'confermata stabile' : 'kept steady');
  return `${label}: ${direction}`;
}

// ---------------------------------------------------------------------------
// Plain-Language "Why this tip?" Explanation Mapper
// ---------------------------------------------------------------------------

function formatDurationMinutes(min: number): string {
  const total = Math.max(0, Math.round(min));
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m}m`;
  if (m === 0) return `${h}h`;
  return `${h}h ${m}m`;
}

export function formatDecisionTracePlain(
  trace: DecisionTrace | null | undefined,
  decisionType: string,
  lang: CockpitLang,
): PlainExplanation {
  const factors = Array.isArray(trace?.deterministic_factors) ? trace.deterministic_factors : [];
  const bullets: string[] = [];

  for (const f of factors) {
    const name = String(f.name || '').toLowerCase();
    const val = f.value as any;
    const detail = String(f.detail || '');

    if (name === 'sleep') {
      if (typeof val === 'number' && val > 0) {
        bullets.push(
          lang === 'it'
            ? `Sonno registrato: ${formatDurationMinutes(val)}.`
            : `Sleep logged: ${formatDurationMinutes(val)}.`,
        );
      } else {
        bullets.push(
          lang === 'it'
            ? 'Nessun dato sul sonno oggi: usata una stima equilibrata di partenza.'
            : 'No sleep data logged today — using a balanced starting baseline.',
        );
      }
      continue;
    }

    if (name === 'recovery') {
      if (val && typeof val === 'object' && (val.hrv_ms || val.resting_hr)) {
        const parts: string[] = [];
        if (val.hrv_ms) parts.push(`HRV ${Math.round(Number(val.hrv_ms))} ms`);
        if (val.resting_hr) parts.push(lang === 'it' ? `FC riposo ${Math.round(Number(val.resting_hr))} bpm` : `resting HR ${Math.round(Number(val.resting_hr))} bpm`);
        bullets.push(
          lang === 'it'
            ? `Indicatori di recupero osservati: ${parts.join(', ')}.`
            : `Recovery cues observed: ${parts.join(', ')}.`,
        );
      } else {
        bullets.push(
          lang === 'it'
            ? 'Recupero stimato su base neutra (nessun dato biometrico collegato oggi).'
            : 'Recovery uses a neutral baseline (no biometric readings logged today).',
        );
      }
      continue;
    }

    if (name === 'activity') {
      if (val && typeof val === 'object' && (val.steps || val.workout_min)) {
        const parts: string[] = [];
        if (val.steps) parts.push(`${Math.round(Number(val.steps))} ${lang === 'it' ? 'passi' : 'steps'}`);
        if (val.workout_min) parts.push(`${Math.round(Number(val.workout_min))} min ${lang === 'it' ? 'attività' : 'workout'}`);
        bullets.push(
          lang === 'it'
            ? `Movimento di oggi: ${parts.join(', ')}.`
            : `Today's activity: ${parts.join(', ')}.`,
        );
      }
      continue;
    }

    if (name === 'calendar_load' || name === 'calendar_energy_cost') {
      const evCount = Number(val?.events ?? 0);
      const busyMin = Number(val?.busy_min ?? 0);
      if (evCount > 0 || busyMin > 0) {
        bullets.push(
          lang === 'it'
            ? `${evCount} impegni oggi in agenda (${formatDurationMinutes(busyMin)} occupati).`
            : `${evCount} events on today's schedule (${formatDurationMinutes(busyMin)} committed).`,
        );
      } else {
        bullets.push(
          lang === 'it'
            ? 'Agenda leggera oggi: più margine per lavoro profondo e routine.'
            : 'Light schedule today — extra bandwidth for deep work and habits.',
        );
      }
      continue;
    }

    if (name === 'target_dress_code') {
      const styleLabel = formatDressCodeLabel(String(val || 'casual'), lang);
      bullets.push(
        lang === 'it'
          ? `Stile consigliato dagli impegni e profilo di oggi: ${styleLabel}.`
          : `Dress style matched to today's schedule and profile: ${styleLabel}.`,
      );
      continue;
    }

    if (name === 'weather_target') {
      const rain = Boolean(val?.rain_likely);
      bullets.push(
        lang === 'it'
          ? rain
            ? `Strati calibrati sul meteo locale (${detail || 'pioggia probabile'}) con preferenza per capi anti-pioggia.`
            : `Strati calibrati sulle condizioni meteo locali (${detail || 'clima mite'}).`
          : rain
            ? `Layering adjusted for local weather (${detail || 'rain likely'}) with rain protection prioritized.`
            : `Layering matched to local weather conditions (${detail || 'mild'}).`,
      );
      continue;
    }

    if (name === 'usable_wardrobe_items') {
      const count = Number(val ?? 0);
      bullets.push(
        lang === 'it'
          ? `Selezione effettuata tra ${count} capi puliti nel tuo Guardaroba locale.`
          : `Picked from ${count} clean items available in your local Wardrobe.`,
      );
      continue;
    }

    if (name === 'events_in_horizon') {
      const count = Number(val ?? 0);
      bullets.push(
        lang === 'it'
          ? `Analizzati ${count} impegni in arrivo nelle prossime 72 ore.`
          : `Checked ${count} upcoming events over the next 72 hours.`,
      );
      continue;
    }

    if (name === 'cascades_emitted') {
      const count = Number(val ?? 0);
      bullets.push(
        lang === 'it'
          ? `Individuati ${count} preparativi utili tra Calendario, Guardaroba e Dispensa.`
          : `Found ${count} actionable prep steps across Calendar, Wardrobe, and Pantry.`,
      );
      continue;
    }

    if (name === 'memory_scan_bound') {
      const mems = Number(val?.memories_scanned ?? 0);
      const journals = Number(val?.journals_scanned ?? 0);
      bullets.push(
        lang === 'it'
          ? `Abbinamento eseguito in locale su ${mems} ricordi e ${journals} voci del Diario (nessun dato inviato online).`
          : `Matched locally across ${mems} saved notes and ${journals} Journal entries (zero cloud uploads).`,
      );
      continue;
    }
  }

  const deduped = Array.from(new Set(bullets)).slice(0, 5);
  if (deduped.length === 0) {
    if (decisionType === 'outfit') {
      deduped.push(
        lang === 'it'
          ? 'L’outfit è scelto localmente combinando il meteo della tua città, gli impegni di oggi e i capi puliti nel Guardaroba.'
          : 'Your outfit is matched locally from your city weather, today’s schedule, and clean items in your Wardrobe.',
      );
    } else if (decisionType === 'gift') {
      deduped.push(
        lang === 'it'
          ? 'Le idee regalo collegano le ricorrenze nel Calendario agli interessi e agli appunti salvati sul tuo dispositivo.'
          : 'Gift ideas connect upcoming dates in your Calendar with interests and local notes saved on your device.',
      );
    } else if (decisionType === 'cascade') {
      deduped.push(
        lang === 'it'
          ? 'La checklist controlla automaticamente i prossimi 3 giorni tra Calendario, Guardaroba e Dispensa.'
          : 'This checklist automatically scans the next 72 hours across Calendar, Wardrobe, and Pantry.',
      );
    } else {
      deduped.push(
        lang === 'it'
          ? 'I livelli di Energia & Focus combinano localmente riposo, attività recente e densità dell’agenda.'
          : 'Today’s Energy & Focus balances your recent rest, activity, and schedule density locally on your device.',
      );
    }
  }

  const summary =
    lang === 'it'
      ? 'Calcolato istantaneamente sul tuo dispositivo dai dati salvati in Omniko.'
      : 'Computed locally on your device from your Omniko workspace data.';

  return { bullets: deduped, summary };
}

// ---------------------------------------------------------------------------
// 7-Day Rhythm & Load SVG Series Builder (Proposal B -> B+)
// ---------------------------------------------------------------------------

export interface JournalSnapshotLike {
  date?: string;
  readiness_index?: number | null;
  rhythm_index?: number | null;
  load_index?: number | null;
  craft_minutes?: number | null;
  sleep_min?: number | null;
}

export interface RhythmDayPoint {
  date: string;
  dayLabel: string;
  readiness: number;
  load: number;
  rhythm: number;
  focusMinutes: number;
  sleepHours: number | null;
  hasData: boolean;
  x: number;
  readinessY: number;
  loadY: number;
}

export interface SevenDayRhythmSeries {
  days: RhythmDayPoint[];
  readinessPolyline: string;
  loadPolyline: string;
  readinessAreaPath: string;
  avgReadiness: number;
  avgLoad: number;
  totalFocusMinutes: number;
  observedDays: number;
}

function clampPct(val: unknown, fallback = 50): number {
  const n = Number(val);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(0, Math.min(100, Math.round(n)));
}

function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const parts = String(isoDate || '').slice(0, 10).split('-').map(Number);
  const dt =
    parts.length === 3 && parts.every(Number.isFinite)
      ? new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + deltaDays))
      : new Date(Date.now() + deltaDays * 86_400_000);
  const y = dt.getUTCFullYear();
  const m = String(dt.getUTCMonth() + 1).padStart(2, '0');
  const d = String(dt.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function shortWeekdayLabel(isoDate: string, lang: CockpitLang): string {
  const parts = isoDate.split('-').map(Number);
  const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  const enDays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const itDays = ['Dom', 'Lun', 'Mar', 'Mer', 'Gio', 'Ven', 'Sab'];
  const idx = dt.getUTCDay();
  return lang === 'it' ? itDays[idx] : enDays[idx];
}

export function buildSevenDayRhythmSeries(params: {
  snapshots?: JournalSnapshotLike[] | null;
  todayIndices?: { readiness_index?: number; rhythm_index?: number; load_index?: number } | null;
  todaySignals?: { craft_minutes?: number | null; sleep_min?: number | null } | null;
  todayIso: string;
  lang: CockpitLang;
  width?: number;
  height?: number;
}): SevenDayRhythmSeries {
  const {
    snapshots,
    todayIndices,
    todaySignals,
    todayIso,
    lang,
    width = 280,
    height = 88,
  } = params;
  const padX = 16;
  const padTop = 10;
  const padBottom = 10;
  const plotW = Math.max(40, width - padX * 2);
  const plotH = Math.max(24, height - padTop - padBottom);

  const byDate = new Map<string, JournalSnapshotLike>();
  for (const s of snapshots || []) {
    const key = String(s?.date || '').slice(0, 10);
    if (key) byDate.set(key, s);
  }

  const days: RhythmDayPoint[] = [];
  for (let i = 0; i < 7; i += 1) {
    const iso = shiftIsoDate(todayIso, i - 6);
    const snap = byDate.get(iso);
    const isToday = iso === todayIso;
    const hasSnap = Boolean(
      snap &&
        (snap.readiness_index != null ||
          snap.load_index != null ||
          snap.rhythm_index != null ||
          (snap.craft_minutes != null && Number(snap.craft_minutes) > 0)),
    );
    const hasTodayLive = Boolean(
      isToday && todayIndices && (todayIndices.readiness_index != null || todayIndices.load_index != null),
    );
    const hasData = hasSnap || hasTodayLive;

    const readiness = hasSnap
      ? clampPct(snap?.readiness_index, 65)
      : hasTodayLive
        ? clampPct(todayIndices?.readiness_index, 65)
        : 60;
    const load = hasSnap
      ? clampPct(snap?.load_index, 35)
      : hasTodayLive
        ? clampPct(todayIndices?.load_index, 35)
        : 30;
    const rhythm = hasSnap
      ? clampPct(snap?.rhythm_index, readiness)
      : hasTodayLive
        ? clampPct(todayIndices?.rhythm_index, readiness)
        : readiness;
    const focusMinutes = Math.max(
      0,
      Math.round(
        Number(
          snap?.craft_minutes != null
            ? snap.craft_minutes
            : isToday
              ? (todaySignals?.craft_minutes ?? 0)
              : 0,
        ) || 0,
      ),
    );
    const rawSleep =
      snap?.sleep_min != null ? snap.sleep_min : isToday ? todaySignals?.sleep_min : null;
    const sleepHours =
      rawSleep != null && Number.isFinite(Number(rawSleep)) && Number(rawSleep) > 0
        ? Math.round((Number(rawSleep) / 60) * 10) / 10
        : null;

    const x = Number((padX + (plotW * i) / 6).toFixed(1));
    const readinessY = Number((padTop + plotH * (1 - readiness / 100)).toFixed(1));
    const loadY = Number((padTop + plotH * (1 - load / 100)).toFixed(1));

    days.push({
      date: iso,
      dayLabel: shortWeekdayLabel(iso, lang),
      readiness,
      load,
      rhythm,
      focusMinutes,
      sleepHours,
      hasData,
      x,
      readinessY,
      loadY,
    });
  }

  const readinessPolyline = days.map(d => `${d.x},${d.readinessY}`).join(' ');
  const loadPolyline = days.map(d => `${d.x},${d.loadY}`).join(' ');
  const baseY = Number((padTop + plotH).toFixed(1));
  const readinessAreaPath =
    days.length > 0
      ? `M ${days[0].x},${baseY} ` +
        days.map(d => `L ${d.x},${d.readinessY}`).join(' ') +
        ` L ${days[days.length - 1].x},${baseY} Z`
      : '';

  const activeDays = days.filter(d => d.hasData);
  const pool = activeDays.length > 0 ? activeDays : days;
  const avgReadiness = Math.round(pool.reduce((acc, d) => acc + d.readiness, 0) / pool.length);
  const avgLoad = Math.round(pool.reduce((acc, d) => acc + d.load, 0) / pool.length);
  const totalFocusMinutes = days.reduce((acc, d) => acc + d.focusMinutes, 0);

  return {
    days,
    readinessPolyline,
    loadPolyline,
    readinessAreaPath,
    avgReadiness,
    avgLoad,
    totalFocusMinutes,
    observedDays: activeDays.length,
  };
}
