import assert from 'node:assert/strict';
import test from 'node:test';
import {
  applyChatOverridePatch,
  CHAT_SCOPED_KEYS,
  getUnsavedSettingKeys,
  resolveChatSettings,
  searchSettingsSections,
  SETTINGS_CENSUS,
  SETTINGS_GROUPS,
  SETTINGS_SECTIONS,
  splitSettingsPatch,
} from '../src/lib/settingsRegistry.ts';
import type { GlobalSettings } from '../src/types.ts';

function makeGlobalSettings(overrides: Partial<GlobalSettings> = {}): GlobalSettings {
  return {
    temperature: 0.7,
    max_tokens: 4096,
    context_window: 51200,
    reasoning_effort: 'medium',
    web_search: 'off',
    agent_mode: 'on',
    agent_access_level: 'full',
    pc_control: 'off',
    memory_enabled: 'on',
    tts_voice: 'edge:it-IT-IsabellaNeural',
    voice_language: 'it',
    default_chat_model: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf',
    persona: 'default',
    ...overrides,
  };
}

test('settingsRegistry espone esattamente 6 gruppi canonici senza duplicati nel censimento', () => {
  const groupIds = SETTINGS_GROUPS.filter(g => g.id !== 'tutto').map(g => g.id);
  assert.deepEqual(groupIds, ['connessione', 'modelli', 'voce', 'dati_permessi', 'aspetto', 'avanzate']);

  const sectionIds = SETTINGS_SECTIONS.map(s => s.id);
  assert.equal(new Set(sectionIds).size, sectionIds.length);
  assert.ok(sectionIds.includes('sec-aspetto'));

  const censusKeys = SETTINGS_CENSUS.map(entry => entry.key);
  assert.equal(new Set(censusKeys).size, censusKeys.length);
  for (const chatKey of CHAT_SCOPED_KEYS) {
    const found = SETTINGS_CENSUS.find(entry => entry.key === chatKey);
    assert.ok(found, `chiave chat ${chatKey} deve comparire nel censimento`);
    assert.equal(found.scope, 'chat');
  }
});

test('ricerca impostazioni trova sezioni tramite sinonimi IT/EN', () => {
  assert.ok(searchSettingsSections('temperatura').some(s => s.id === 'sec-inferenza'));
  assert.ok(searchSettingsSections('dark mode').some(s => s.id === 'sec-aspetto'));
  assert.ok(searchSettingsSections('lingua').some(s => s.id === 'sec-aspetto' || s.id === 'sec-voce'));
  assert.ok(searchSettingsSections('backup').some(s => s.id === 'sec-backup'));
  assert.ok(searchSettingsSections('endpoint').some(s => s.id === 'sec-server' || s.id === 'sec-provider'));
});

test('override per singola chat isola Chat A da Chat B senza sporcare il globale', () => {
  const global = makeGlobalSettings({ web_search: 'off', reasoning_effort: 'medium', persona: 'default' });
  let overrides = {};

  overrides = applyChatOverridePatch(overrides, 'conv-a', {
    web_search: 'on',
    reasoning_effort: 'high',
    persona: 'coach',
  });

  const resolvedA = resolveChatSettings(global, overrides, 'conv-a');
  const resolvedB = resolveChatSettings(global, overrides, 'conv-b');
  const resolvedDraft = resolveChatSettings(global, overrides, null);

  assert.equal(resolvedA.web_search, 'on');
  assert.equal(resolvedA.reasoning_effort, 'high');
  assert.equal(resolvedA.persona, 'coach');

  assert.equal(resolvedB.web_search, 'off');
  assert.equal(resolvedB.reasoning_effort, 'medium');
  assert.equal(resolvedB.persona, 'default');

  assert.equal(resolvedDraft.web_search, 'off');
  assert.equal(global.web_search, 'off');
});

test('splitSettingsPatch separa patch per chat vs patch globali', () => {
  const { chatPatch, globalPatch } = splitSettingsPatch({
    web_search: 'on',
    reasoning_effort: 'low',
    temperature: 0.4,
    tts_voice: 'edge:en-US-AriaNeural',
  });

  assert.deepEqual(chatPatch, { web_search: 'on', reasoning_effort: 'low' });
  assert.deepEqual(globalPatch, { temperature: 0.4, tts_voice: 'edge:en-US-AriaNeural' });
});

test('getUnsavedSettingKeys rileva modifiche non salvate e ritorna vuoto dopo ripristino', () => {
  const baseline = makeGlobalSettings();
  const dirty = makeGlobalSettings({ temperature: 0.9, memory_enabled: 'off' });

  assert.deepEqual(getUnsavedSettingKeys(dirty, baseline).sort(), ['memory_enabled', 'temperature']);
  assert.deepEqual(getUnsavedSettingKeys(baseline, baseline), []);
});
