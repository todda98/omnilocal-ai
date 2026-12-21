import assert from 'node:assert/strict';
import test from 'node:test';
import {
  APP_FACTORY_CONSENT_EVENT,
  APP_FACTORY_CONSENT_KEY,
  isAppFactoryAllowed,
  setAppFactoryAllowed,
} from '../src/lib/appFactoryConsent.ts';
import { searchSettingsSections, SETTINGS_CENSUS } from '../src/lib/settingsRegistry.ts';

function installBrowserStubs() {
  const store = new Map<string, string>();
  const events: string[] = [];
  const previousStorage = (globalThis as any).localStorage;
  const previousWindow = (globalThis as any).window;
  const previousCustomEvent = (globalThis as any).CustomEvent;
  (globalThis as any).localStorage = {
    getItem: (key: string) => (store.has(key) ? store.get(key)! : null),
    setItem: (key: string, value: string) => { store.set(key, String(value)); },
    removeItem: (key: string) => { store.delete(key); },
  };
  (globalThis as any).window = {
    dispatchEvent: (event: any) => { events.push(event?.type ?? ''); return true; },
  };
  (globalThis as any).CustomEvent = class {
    type: string;
    constructor(type: string) { this.type = type; }
  };
  return {
    store,
    events,
    restore() {
      if (previousStorage === undefined) delete (globalThis as any).localStorage;
      else (globalThis as any).localStorage = previousStorage;
      if (previousWindow === undefined) delete (globalThis as any).window;
      else (globalThis as any).window = previousWindow;
      if (previousCustomEvent === undefined) delete (globalThis as any).CustomEvent;
      else (globalThis as any).CustomEvent = previousCustomEvent;
    },
  };
}

test('il consenso App Factory è opt-in e persiste solo come "on"', () => {
  const stubs = installBrowserStubs();
  try {
    assert.equal(isAppFactoryAllowed(), false);

    setAppFactoryAllowed(true);
    assert.equal(stubs.store.get(APP_FACTORY_CONSENT_KEY), 'on');
    assert.equal(isAppFactoryAllowed(), true);
    assert.ok(stubs.events.includes(APP_FACTORY_CONSENT_EVENT));

    setAppFactoryAllowed(false);
    assert.equal(stubs.store.has(APP_FACTORY_CONSENT_KEY), false);
    assert.equal(isAppFactoryAllowed(), false);
    assert.equal(stubs.events.filter(e => e === APP_FACTORY_CONSENT_EVENT).length, 2);
  } finally {
    stubs.restore();
  }
});

test('valori diversi da "on" o storage assente non sbloccano il consenso', () => {
  const stubs = installBrowserStubs();
  try {
    stubs.store.set(APP_FACTORY_CONSENT_KEY, 'true');
    assert.equal(isAppFactoryAllowed(), false);

    stubs.store.set(APP_FACTORY_CONSENT_KEY, 'on');
    assert.equal(isAppFactoryAllowed(), true);

    delete (globalThis as any).localStorage;
    assert.equal(isAppFactoryAllowed(), false);
  } finally {
    stubs.restore();
  }
});

test('impostazioni espongono la sezione App Factory e la chiave di consenso', () => {
  assert.ok(searchSettingsSections('app factory').some(s => s.id === 'sec-appfactory'));
  assert.ok(searchSettingsSections('consenso').some(s => s.id === 'sec-appfactory'));
  const entry = SETTINGS_CENSUS.find(item => item.key === 'appFactoryConsent');
  assert.ok(entry);
  assert.equal(entry.persistence, 'local_storage');
});
