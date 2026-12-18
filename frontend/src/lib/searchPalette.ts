/**
 * Indice unificato per la finestra di ricerca rapida Ctrl/Cmd+K (OL-17).
 * Indicizza esclusivamente:
 *  - destinazioni di navigazione reali
 *  - titoli e id delle chat recenti
 *  - nomi/percorsi dei progetti
 * Esclude intenzionalmente contenuti finanziari (saldi, movimenti, conti).
 */
import type { AppTab, Conversation, ProjectItem } from '../types.ts';
import { NAV_ROUTES } from './navigation.ts';

export type SearchResultKind = 'destination' | 'chat' | 'project';

export interface SearchPaletteItem {
  id: string;
  kind: SearchResultKind;
  label: string;
  subtitle: string;
  keywords: string;
  tab?: AppTab;
  conversationId?: string;
  projectId?: string;
}

const DESTINATION_LABELS: Partial<Record<AppTab, { label: string; subtitle: string; keywords: string }>> = {
  chat: { label: 'Chat AI', subtitle: 'Conversazione principale con modelli e agenti', keywords: 'nuova chat home messaggi' },
  media: { label: 'Studio Immagini', subtitle: 'Generazione, img2img e galleria', keywords: 'studio media flux immagini' },
  projects: { label: 'Progetti e Workspace', subtitle: 'Cartelle locali e dispositivi collegati', keywords: 'workspace cartelle codice file' },
  agents: { label: 'Agenti', subtitle: 'Profili personali, istruzioni e voci', keywords: 'agenti persona assistente' },
  apps: { label: 'App e strumenti', subtitle: 'Spese, dispensa, dashboard e impostazioni', keywords: 'app spese dispensa dashboard utility' },
  hub: { label: 'Modelli', subtitle: 'Catalogo GGUF, runtime GPU e locale', keywords: 'modelli hub gguf download vram' },
  settings: { label: 'Impostazioni', subtitle: 'Connessione, modelli, voce, dati e aspetto', keywords: 'settings preferenze tema lingua token' },
  pantry: { label: 'Dispensa', subtitle: 'Inventario cucina e scadenze', keywords: 'dispensa cucina alimenti' },
  dashboard: { label: 'Dashboard', subtitle: 'Metriche locali d’uso e prestazioni', keywords: 'statistiche tok metriche' },
  programs: { label: 'Programmi', subtitle: 'App integrate e web utility', keywords: 'programmi utility' },
};

export function buildSearchIndex(input: {
  conversations: Conversation[];
  projects: ProjectItem[];
  maxChats?: number;
  maxProjects?: number;
}): SearchPaletteItem[] {
  const { conversations, projects, maxChats = 25, maxProjects = 25 } = input;
  const items: SearchPaletteItem[] = [];

  for (const route of Object.values(NAV_ROUTES)) {
    const meta = DESTINATION_LABELS[route.id];
    if (!meta) continue;
    items.push({
      id: `dest:${route.id}`,
      kind: 'destination',
      label: meta.label,
      subtitle: meta.subtitle,
      keywords: `${route.id} ${meta.keywords}`,
      tab: route.id,
    });
  }

  for (const conv of conversations.slice(0, maxChats)) {
    const title = (conv.title || 'Chat senza titolo').trim();
    items.push({
      id: `chat:${conv.id}`,
      kind: 'chat',
      label: title,
      subtitle: conv.project_name ? `Progetto: ${conv.project_name}` : 'Conversazione recente',
      keywords: `${title} ${conv.project_name || ''} ${conv.model || ''}`.trim(),
      conversationId: conv.id,
    });
  }

  for (const proj of projects.slice(0, maxProjects)) {
    const name = (proj.name || 'Progetto').trim();
    items.push({
      id: `proj:${proj.id}`,
      kind: 'project',
      label: name,
      subtitle: proj.path || proj.device_origin || 'Workspace locale',
      keywords: `${name} ${proj.path || ''} ${proj.device_origin || ''}`.trim(),
      projectId: proj.id,
    });
  }

  return items;
}

export function filterSearchResults(
  items: readonly SearchPaletteItem[],
  query: string,
): SearchPaletteItem[] {
  const normalized = query.toLowerCase().trim();
  if (!normalized) {
    // Senza query mostra subito destinazioni principali + prime chat/progetti recenti
    const dest = items.filter(i => i.kind === 'destination').slice(0, 7);
    const chats = items.filter(i => i.kind === 'chat').slice(0, 5);
    const projs = items.filter(i => i.kind === 'project').slice(0, 4);
    return [...dest, ...chats, ...projs];
  }

  const tokens = normalized.split(/\s+/).filter(Boolean);
  const scored: Array<{ item: SearchPaletteItem; score: number }> = [];

  for (const item of items) {
    const haystack = `${item.label} ${item.subtitle} ${item.keywords}`.toLowerCase();
    if (!tokens.every(t => haystack.includes(t))) continue;
    const labelLower = item.label.toLowerCase();
    let score = 0;
    if (labelLower === normalized) score += 100;
    else if (labelLower.startsWith(normalized)) score += 60;
    else if (labelLower.includes(normalized)) score += 30;
    if (item.kind === 'destination') score += 5;
    scored.push({ item, score });
  }

  scored.sort((a, b) => b.score - a.score || a.item.label.localeCompare(b.item.label));
  return scored.map(s => s.item);
}
