import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  buildHeroLead,
  buildSevenDayRhythmSeries,
  computeRingDash,
  extractGiftCards,
  extractHabitCadence,
  extractOverloadWarning,
  extractPrepChecklist,
  formatDecisionTracePlain,
  formatFocusWindow,
  formatPriorityLevel,
  getTimeGreeting,
  isOutfitAcceptedToday,
  pruneCheckedPrepMap,
  signalWeightsToSliders,
  slidersToSignalWeights,
  toggleCheckedPrepId,
} from '../src/lib/mySpaceCockpit.ts';
import type { DecisionTrace, HybridInsightsResponse } from '../src/types.ts';

test('Proposal B greetings, focus windows, and hero lead localize cleanly in EN and IT', () => {
  assert.equal(getTimeGreeting(8, 'Matteo', 'en'), 'Good morning, Matteo');
  assert.equal(getTimeGreeting(14, 'Matteo', 'it'), 'Buon pomeriggio, Matteo');
  assert.equal(getTimeGreeting(20, '', 'en'), 'Good evening');
  assert.equal(getTimeGreeting(21, '', 'it'), 'Buonasera');

  const enWin = formatFocusWindow('morning_deep_work', 'en');
  const itWin = formatFocusWindow('morning_deep_work', 'it');
  assert.ok(!enWin.includes('_'), 'Focus window must never leak raw snake_case token');
  assert.ok(!itWin.includes('_'), 'IT focus window must never leak raw snake_case token');
  assert.match(enWin, /morning deep work/i);
  assert.match(itWin, /lavoro profondo/i);

  const lead = buildHeroLead({
    energy: {
      energy_envelope: 80,
      physical_budget: 78,
      cognitive_budget: 84,
      creative_budget: 72,
      recommended_focus_window: 'morning_deep_work',
      overload_warnings: [],
    },
    todayEvents: [
      {
        id: 'e1',
        title: 'Product Sync',
        description: '',
        location: '',
        start_at: '2027-01-02T09:30:00Z',
        end_at: '2027-01-02T10:30:00Z',
        all_day: false,
        category: 'work',
        recurrence: '',
        reminder_minutes: 15,
        source: 'local',
        dress_code: 'smart_casual',
        energy_cost: 3,
      },
    ],
    prepRemaining: 2,
    lang: 'en',
  });
  assert.match(lead, /09:30/);
  assert.match(lead, /Product Sync/);
});

test('SVG ring dash math clamps invalid/out-of-bounds values cleanly', () => {
  const zero = computeRingDash(-10, 25);
  assert.equal(zero.pct, 0);
  assert.equal(zero.dashOffset, zero.circumference);

  const full = computeRingDash(140, 25);
  assert.equal(full.pct, 100);
  assert.equal(full.dashOffset, 0);

  const mid = computeRingDash(78.4, 25);
  assert.equal(mid.pct, 78);
  assert.ok(mid.dashOffset > 0 && mid.dashOffset < mid.circumference);

  const nan = computeRingDash(Number.NaN, 25);
  assert.equal(nan.pct, 0);
});

test('Cockpit extractors unwrap nested /api/hybrid/insights payloads and retire Drift jargon', () => {
  const insights: HybridInsightsResponse = {
    energy_budget: {
      energy_envelope: 76,
      physical_budget: 78,
      cognitive_budget: 84,
      creative_budget: 72,
      overload_warnings: [
        {
          kind: 'cognitive_overload',
          severity: 'medium',
          message_en: 'Protect a buffer block.',
          message_it: 'Proteggi una pausa.',
        },
      ],
    },
    prep_cascades: {
      cascades: [
        {
          id: 'c1',
          kind: 'laundry_needed',
          title_en: 'Prep navy blazer',
          title_it: 'Prepara blazer blu',
          items: ['Navy Blazer'],
          priority: 'high',
          action_tab: 'wardrobe',
        },
      ],
    },
    craft_cadence: {
      roles: [
        {
          role_id: 'guitar',
          label: 'Guitar Practice',
          category: 'music',
          sessions_last_7d: 0,
          target_per_week: 4,
          streak_days: 0,
          momentum_score: 12,
          drift_days: 5,
          status: 'drifting',
        },
      ],
    },
    gift_links: {
      links: [
        {
          occasion_id: 'occ-1',
          person_name: 'Luca Rossi',
          occasion_type: 'birthday',
          days_until: 2,
          candidate_gifts: ['Pour-over ceramic dripper'],
          evidence: [{ source: 'journal', snippet: 'Loves pour-over coffee' }],
        },
      ],
    },
  };

  assert.equal(extractOverloadWarning(insights.energy_budget, 'en'), 'Protect a buffer block.');
  assert.equal(extractOverloadWarning(insights.energy_budget, 'it'), 'Proteggi una pausa.');

  const prepEn = extractPrepChecklist(insights, 'en');
  assert.equal(prepEn.length, 1);
  assert.equal(prepEn[0].title, 'Prep navy blazer');
  assert.equal(prepEn[0].actionTab, 'wardrobe');
  assert.equal(prepEn[0].sourceLabel, 'Wardrobe');

  const prepIt = extractPrepChecklist(insights, 'it');
  assert.equal(prepIt[0].title, 'Prepara blazer blu');
  assert.equal(prepIt[0].sourceLabel, 'Guardaroba');

  const habitsEn = extractHabitCadence(insights, undefined, 'en');
  assert.equal(habitsEn[0].status, 'needs_attention');
  assert.equal(habitsEn[0].statusLabel, 'Needs attention');
  const habitsIt = extractHabitCadence(insights, undefined, 'it');
  assert.equal(habitsIt[0].statusLabel, 'Da riprendere');

  // Merges additional upcoming occasions within 30d without duplicating occ-1
  const gifts = extractGiftCards(
    insights,
    [
      {
        id: 'occ-1',
        person_name: 'Luca Rossi',
        relationship: 'friend',
        occasion_type: 'birthday',
        month_day: '01-04',
        lead_days: 14,
        interests: ['coffee'],
        notes: '',
        budget_hint: '',
        gift_ideas: [],
        days_until: 2,
      },
      {
        id: 'occ-2',
        person_name: 'Sara',
        relationship: 'sister',
        occasion_type: 'anniversary',
        month_day: '01-12',
        lead_days: 14,
        interests: ['vinyl'],
        notes: '',
        budget_hint: '',
        gift_ideas: ['Jazz LP'],
        days_until: 10,
      },
    ],
    'en',
  );
  assert.equal(gifts.length, 2);
  assert.equal(gifts[0].countdownLabel, 'In 2 days');
  assert.equal(gifts[1].personName, 'Sara');
  assert.equal(gifts[1].occasionTypeLabel, 'Anniversary');
});

test('Checklist toggle, 7-day pruning, outfit acceptance, and priority sliders behave deterministically', () => {
  const now = 1_700_000_000_000;
  const eightDaysAgo = now - 8 * 24 * 60 * 60 * 1000;
  const pruned = pruneCheckedPrepMap({ stale: eightDaysAgo, fresh: now - 1000 }, now);
  assert.equal(pruned.stale, undefined);
  assert.equal(pruned.fresh, now - 1000);

  const checked = toggleCheckedPrepId({}, 'step-1', now);
  assert.equal(checked['step-1'], now);
  const unchecked = toggleCheckedPrepId(checked, 'step-1', now + 500);
  assert.equal(unchecked['step-1'], undefined);

  assert.equal(
    isOutfitAcceptedToday(
      [{ date: '2027-01-02', item_ids: ['b', 'a'] }],
      '2027-01-02',
      { items: [], item_ids: ['a', 'b'], score: 90, reason: '' },
    ),
    true,
  );
  assert.equal(
    isOutfitAcceptedToday(
      [{ date: '2027-01-01', item_ids: ['a', 'b'] }],
      '2027-01-02',
      { items: [], item_ids: ['a', 'b'], score: 90, reason: '' },
    ),
    false,
  );

  const sliders = signalWeightsToSliders({
    sleep: 1.4,
    recovery: 1.6,
    calendar_load: 0.7,
    craft_cadence: 1.0,
    wardrobe_weather: 1.2,
    gift_lookahead: 1.4,
  });
  assert.equal(sliders.sleepRecovery, 1.5);
  assert.equal(formatPriorityLevel(sliders.sleepRecovery, 'en'), 'High');
  assert.equal(formatPriorityLevel(sliders.scheduleLoad, 'it'), 'Leggera');

  const weights = slidersToSignalWeights(sliders, { activity: 1.2 });
  assert.equal(weights.sleep, 1.5);
  assert.equal(weights.recovery, 1.5);
  assert.equal(weights.activity, 1.2);
  assert.equal(weights.calendar_load, 0.7);
});

test('Plain-language "Why this tip?" mapper translates technical traces cleanly', () => {
  const trace: DecisionTrace = {
    engine_mode: 'deterministic',
    latency_ms: 1.4,
    ai_augmented: false,
    deterministic_factors: [
      { name: 'sleep', value: 435, detail: 'sleep_min=435' },
      { name: 'calendar_load', value: { events: 3, busy_min: 150 } as any },
      { name: 'memory_scan_bound', value: { memories_scanned: 18, journals_scanned: 6 } as any },
    ],
  };

  const en = formatDecisionTracePlain(trace, 'energy', 'en');
  assert.ok(en.bullets.some(b => b.includes('7h 15m')));
  assert.ok(en.bullets.some(b => b.includes('3 events')));
  assert.ok(en.bullets.every(b => !b.includes('sleep_min=')));

  const it = formatDecisionTracePlain(trace, 'gift', 'it');
  assert.ok(it.bullets.some(b => b.includes('18 ricordi')));
});

test('Proposal B production audit: zero legacy jargon and all 1-click native actions wired', () => {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const files = [
    '../src/views/ProfileStudioView.tsx',
    '../src/components/MySpaceCustomizeDrawer.tsx',
    '../src/components/WhyTipModal.tsx',
    '../src/components/BriefingBanner.tsx',
    '../src/components/AdaptiveInsightCards.tsx',
  ];

  const bannedJargon = [
    'Preparation Cascades',
    'Cascate di Preparazione',
    'Serendipity Gift-Memory Linker',
    'Serendipity Regali',
    'Energy & Cognitive Budgeter',
    'Budget Energia & Cognitivo',
    'Energy Envelope',
    'Craft & Passion Cadence',
    'Hybrid Engine Explainability',
    'Spiegabilità Motore Ibrido',
  ];

  for (const rel of files) {
    const src = fs.readFileSync(path.resolve(here, rel), 'utf8');
    for (const term of bannedJargon) {
      assert.ok(!src.includes(term), `Banned legacy jargon "${term}" found in ${rel}`);
    }
  }

  const cockpitSrc = fs.readFileSync(path.resolve(here, '../src/views/ProfileStudioView.tsx'), 'utf8');
  assert.ok(cockpitSrc.includes('/api/wardrobe/outfits/accept'), 'Wear Today must call /api/wardrobe/outfits/accept');
  assert.ok(cockpitSrc.includes('/api/journal/notes'), 'Quick Capture must call /api/journal/notes');
  assert.ok(cockpitSrc.includes('/api/journal/signals/ingest'), 'Habit +1 must call /api/journal/signals/ingest');
  assert.ok(cockpitSrc.includes('/suggest-gifts'), 'Gift Ideas must call suggest-gifts endpoint');
  assert.ok(cockpitSrc.includes('/api/hybrid/explain'), 'Why? must call /api/hybrid/explain');
  assert.ok(cockpitSrc.includes('formatBriefingForSpeech'), 'Hero briefing listen must preserve R2 TTS normalization');

  const drawerSrc = fs.readFileSync(path.resolve(here, '../src/components/MySpaceCustomizeDrawer.tsx'), 'utf8');
  assert.ok(drawerSrc.includes('registerBackHandler'), 'Customize drawer must register back navigation handler');
  const whySrc = fs.readFileSync(path.resolve(here, '../src/components/WhyTipModal.tsx'), 'utf8');
  assert.ok(whySrc.includes('registerBackHandler'), 'Why modal must register back navigation handler');
  assert.ok(cockpitSrc.includes('/api/journal/overview?days=7'), '7-Day Rhythm chart must fetch /api/journal/overview?days=7');
});

test('Proposal B+ 7-Day Rhythm & Load SVG series builder handles sparse snapshots and live today overlay', () => {
  const series = buildSevenDayRhythmSeries({
    snapshots: [
      { date: '2026-12-29', readiness_index: 72, load_index: 40, craft_minutes: 45, sleep_min: 450 },
      { date: '2027-01-01', readiness_index: 84, load_index: 55, craft_minutes: 60, sleep_min: 480 },
    ],
    todayIndices: { readiness_index: 79, load_index: 48, rhythm_index: 81 },
    todaySignals: { craft_minutes: 30, sleep_min: 420 },
    todayIso: '2027-01-02',
    lang: 'en',
  });

  assert.equal(series.days.length, 7);
  assert.equal(series.days[0].date, '2026-12-27');
  assert.equal(series.days[6].date, '2027-01-02');
  assert.equal(series.days[6].readiness, 79);
  assert.equal(series.days[6].load, 48);
  assert.equal(series.days[6].focusMinutes, 30);
  assert.equal(series.days[6].sleepHours, 7);
  assert.equal(series.observedDays, 3);
  assert.equal(series.totalFocusMinutes, 135);
  assert.ok(series.readinessPolyline.split(' ').length === 7);
  assert.ok(series.loadPolyline.split(' ').length === 7);
  assert.ok(series.readinessAreaPath.startsWith('M ') && series.readinessAreaPath.endsWith(' Z'));
  for (const pt of series.days) {
    assert.ok(Number.isFinite(pt.x) && Number.isFinite(pt.readinessY) && Number.isFinite(pt.loadY));
  }

  const itSeries = buildSevenDayRhythmSeries({
    snapshots: [],
    todayIndices: null,
    todaySignals: null,
    todayIso: '2027-01-02',
    lang: 'it',
  });
  assert.equal(itSeries.days.length, 7);
  assert.equal(itSeries.days[6].dayLabel, 'Sab');
});
