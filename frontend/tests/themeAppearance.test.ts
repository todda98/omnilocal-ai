import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEFAULT_HOME_APPEARANCE,
  isValidThemeAccent,
  normalizeHomeAppearance,
  THEME_ACCENTS,
} from '../src/lib/theme.ts';

test('THEME_ACCENTS include Foresta come predefinito e 5 palette valide', () => {
  assert.equal(THEME_ACCENTS.length, 5);
  assert.equal(THEME_ACCENTS[0].id, 'forest');
  assert.equal(isValidThemeAccent('forest'), true);
  assert.equal(isValidThemeAccent('ocean'), true);
  assert.equal(isValidThemeAccent('amber'), true);
  assert.equal(isValidThemeAccent('graphite'), true);
  assert.equal(isValidThemeAccent('lavender'), true);
  assert.equal(isValidThemeAccent('neon_invalid'), false);
});

test('normalizeHomeAppearance gestisce preset validi, foto data:image sicure e fallback su input corrotti', () => {
  assert.deepEqual(normalizeHomeAppearance(null), DEFAULT_HOME_APPEARANCE);

  // custom_image senza dataUrl valida torna in sicurezza ad alpine
  const noImg = normalizeHomeAppearance({ heroMode: 'custom_image', customImageDataUrl: 'javascript:alert(1)' });
  assert.equal(noImg.heroMode, 'alpine');
  assert.equal(noImg.customImageDataUrl, '');

  // custom_image con data:image valida viene conservata insieme a saluto e toggle
  const valid = normalizeHomeAppearance({
    heroMode: 'custom_image',
    customImageDataUrl: 'data:image/jpeg;base64,/9j/4AAQ',
    greetingTitle: 'Good morning, Alex.',
    greetingSubtitle: 'Pronto?',
    showSuggestions: false,
  });
  assert.equal(valid.heroMode, 'custom_image');
  assert.equal(valid.greetingTitle, 'Good morning, Alex.');
  assert.equal(valid.showSuggestions, false);
});
