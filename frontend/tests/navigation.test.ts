import assert from 'node:assert/strict';
import test from 'node:test';
import {
  APP_TABS,
  BOTTOM_NAV_ENTRIES,
  canOpenModelPicker,
  getNavBackTarget,
  getNavRoute,
  hasNavAction,
  isAppTab,
  isBottomNavActive,
  NAV_ROUTES,
  PRIMARY_NAV_ORDER,
  resolveProgramNavigation,
  validateTabNavigation,
} from '../src/lib/navigation.ts';

test('OL-14 & OL-15: mappa navigazione esaustiva e gerarchia identica desktop/mobile', () => {
  for (const tab of APP_TABS) {
    const route = NAV_ROUTES[tab];
    assert.ok(route, `Manca la definizione di rotta per ${tab}`);
    assert.equal(route.id, tab);
    assert.equal(route.kind, 'internal');
    assert.ok(route.titleKey, `Manca titleKey per ${tab}`);
    assert.ok(route.iconKey, `Manca iconKey per ${tab}`);
    assert.ok(Array.isArray(route.actions));
  }
  // Stesso ordine primario: Chat, Studio, Progetti, Agenti, App
  assert.deepEqual(PRIMARY_NAV_ORDER, ['chat', 'media', 'projects', 'agents', 'apps']);
  assert.deepEqual(
    BOTTOM_NAV_ENTRIES.map(e => e.id),
    [...PRIMARY_NAV_ORDER],
  );
  // Sotto-pagine di App tornano ad App
  assert.equal(getNavBackTarget('pantry'), 'apps');
  assert.equal(getNavBackTarget('health'), 'apps');
  assert.equal(getNavBackTarget('dashboard'), 'apps');
  assert.equal(getNavBackTarget('programs'), 'apps');
  assert.equal(getNavBackTarget('hub'), 'apps');
  assert.equal(getNavRoute('programs').titleKey, 'navPrograms');
  assert.equal(getNavRoute('dashboard').titleKey, 'navDashboard');
  assert.equal(getNavRoute('pantry').titleKey, 'navPantry');
});

test('OL-14 & OL-15: selettore modelli contestuale solo su chat/studio (mai attivo su App/Dashboard/Dispensa/Programmi)', () => {
  assert.equal(canOpenModelPicker('chat'), true);
  assert.equal(canOpenModelPicker('media'), true);
  for (const noPickerTab of ['apps', 'hub', 'projects', 'agents', 'dashboard', 'pantry', 'health', 'programs', 'settings'] as const) {
    assert.equal(canOpenModelPicker(noPickerTab), false, `${noPickerTab} non deve aprire il selettore modelli`);
    assert.equal(hasNavAction(noPickerTab, 'model_picker'), false);
    assert.equal(hasNavAction(noPickerTab, 'image_model_picker'), false);
  }
});

test('OL-14: al massimo una voce attiva in BottomNav per ciascun tab', () => {
  for (const tab of APP_TABS) {
    const activeCount = BOTTOM_NAV_ENTRIES.filter(entry => isBottomNavActive(entry.id, tab)).length;
    assert.ok(activeCount <= 1, `Piu' voci BottomNav attive per ${tab}: ${activeCount}`);
  }
});

test('OL-14: resolveProgramNavigation distingue viste interne, webapp e target sconosciuti senza cast ciechi', () => {
  const internalOk = resolveProgramNavigation({ kind: 'internal', target_tab: 'pantry', name: 'Dispensa' });
  assert.deepEqual(internalOk, { type: 'internal', tab: 'pantry' });

  const internalInvalid = resolveProgramNavigation({ kind: 'internal', target_tab: 'not-a-tab', name: 'Rotto' });
  assert.equal(internalInvalid.type, 'invalid');
  if (internalInvalid.type === 'invalid') {
    assert.equal(internalInvalid.fallbackTab, 'programs');
    assert.match(internalInvalid.message, /not-a-tab/);
  }

  const webappOk = resolveProgramNavigation({ kind: 'webapp', target_url: '/apps/expense-tracker/', name: 'Spese' });
  assert.deepEqual(webappOk, { type: 'webapp', url: '/apps/expense-tracker/', title: 'Spese' });

  const webappInvalid = resolveProgramNavigation({ kind: 'webapp', target_url: 'javascript:alert(1)', name: 'XSS' });
  assert.equal(webappInvalid.type, 'invalid');

  assert.equal(isAppTab('finance'), false);
  const safe = validateTabNavigation('unknown-page', 'programs');
  assert.equal(safe.ok, false);
  assert.equal(safe.tab, 'programs');
});
