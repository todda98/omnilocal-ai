import assert from 'node:assert/strict';
import test from 'node:test';
import { buildSearchIndex, filterSearchResults } from '../src/lib/searchPalette.ts';
import type { Conversation, ProjectItem } from '../src/types.ts';

function makeConv(id: string, title: string, project_name?: string): Conversation {
  return {
    id,
    title,
    model: 'qwen4',
    created_at: '2026-12-18T10:00:00Z',
    updated_at: '2026-12-18T10:00:00Z',
    project_name,
  };
}

function makeProject(id: string, name: string, path: string): ProjectItem {
  return {
    id,
    name,
    path,
    type: 'git',
    device_origin: 'Workstation',
    description: 'Repo locale',
    tech_stack: ['TypeScript'],
    is_favorite: 0,
  };
}

test('buildSearchIndex indicizza destinazioni, chat recenti e progetti escludendo dati finanziari', () => {
  const index = buildSearchIndex({
    conversations: [makeConv('c-1', 'Setup Docker Engine', 'OmniLocal')],
    projects: [makeProject('p-1', 'omnilocal.ai', '/workspace/omnilocal.ai')],
  });

  const kinds = new Set(index.map(i => i.kind));
  assert.deepEqual([...kinds].sort(), ['chat', 'destination', 'project']);
  assert.ok(index.some(i => i.id === 'dest:chat'));
  assert.ok(index.some(i => i.id === 'dest:settings'));
  assert.ok(index.some(i => i.id === 'chat:c-1' && i.label === 'Setup Docker Engine'));
  assert.ok(index.some(i => i.id === 'proj:p-1' && i.label === 'omnilocal.ai'));
  assert.equal(index.some(i => i.id.includes('tx') || i.id.includes('account') || i.id.includes('budget')), false);
});

test('filterSearchResults supporta ricerca multi-token e ranking prefisso esatto', () => {
  const index = buildSearchIndex({
    conversations: [
      makeConv('c-1', 'Debug GPU V100'),
      makeConv('c-2', 'Lista spesa'),
    ],
    projects: [
      makeProject('p-1', 'expense-tracker', '/workspace/programs/expense-tracker'),
    ],
  });

  const gpuMatches = filterSearchResults(index, 'debug v100');
  assert.equal(gpuMatches.length, 1);
  assert.equal(gpuMatches[0].conversationId, 'c-1');

  const settingsMatches = filterSearchResults(index, 'impostazioni');
  assert.ok(settingsMatches.length >= 1);
  assert.equal(settingsMatches[0].tab, 'settings');
});

test('filterSearchResults senza query mostra subito suggerimenti bilanciati senza crash', () => {
  const index = buildSearchIndex({
    conversations: [makeConv('c-1', 'Prima chat')],
    projects: [makeProject('p-1', 'DemoRepo', '/tmp/demo')],
  });
  const initial = filterSearchResults(index, '');
  assert.ok(initial.some(i => i.kind === 'destination'));
  assert.ok(initial.some(i => i.kind === 'chat'));
  assert.ok(initial.some(i => i.kind === 'project'));
});
