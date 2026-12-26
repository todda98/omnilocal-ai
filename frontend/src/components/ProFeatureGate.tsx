import { Lock, ArrowLeft, ExternalLink, Sparkles } from 'lucide-react';
import { useI18n } from '../lib/i18n';

export type ProFeatureKey = 'media' | 'projects' | 'agents' | 'apps' | 'memory' | 'integrations';

const LICENSE_URL = 'https://github.com/todda98/omnilocal-ai/blob/main/LICENSE-COMMERCIAL.md';

const FEATURE_COPY: Record<
  ProFeatureKey,
  {
    titleIt: string;
    titleEn: string;
    descIt: string;
    descEn: string;
    bulletsIt: string[];
    bulletsEn: string[];
  }
> = {
  media: {
    titleIt: 'Media Studio & Generazione Immagini',
    titleEn: 'Media Studio & Image Generation',
    descIt:
      'Generazione immagini locale con Diffusers/FLUX, inpainting, LoRA, prompt enhancer e galleria multimediale sono inclusi in OmniLocal Pro.',
    descEn:
      'Local Diffusers/FLUX image generation, inpainting, LoRA support, prompt enhancer and media gallery are included in OmniLocal Pro.',
    bulletsIt: [
      'Generazione immagini locale PyTorch CUDA + Diffusers (senza ComfyUI)',
      'Img2Img, Inpainting con maschera, LoRA e miglioramento automatico del prompt',
      'Endpoint OpenAI-compatible /v1/images/generations e galleria persistente',
    ],
    bulletsEn: [
      'Local PyTorch CUDA + Diffusers image generation (no ComfyUI needed)',
      'Img2Img, mask inpainting, LoRA support and automatic prompt enhancement',
      'OpenAI-compatible /v1/images/generations endpoint and persistent gallery',
    ],
  },
  projects: {
    titleIt: 'Progetti & Workspace Multi-Dispositivo',
    titleEn: 'Multi-Device Projects & Workspaces',
    descIt:
      'Esplorazione codebase, contesto profondo di progetto, clonazione Git e chat dedicate per repository sono inclusi in OmniLocal Pro.',
    descEn:
      'Codebase exploration, deep project context injection, Git cloning and per-repository chats are included in OmniLocal Pro.',
    bulletsIt: [
      'Scansione cartelle locali, share di rete e repository Git privati',
      'File explorer integrato con contesto file automatico in chat',
      'Indicizzazione semantica dedicata per ogni progetto',
    ],
    bulletsEn: [
      'Scan local folders, network shares and private Git repositories',
      'Built-in file explorer with automatic file context in chat',
      'Dedicated semantic indexing per project',
    ],
  },
  agents: {
    titleIt: 'Agenti di Dominio & Controllo PC',
    titleEn: 'Domain Agents & PC Computer-Use',
    descIt:
      'Agenti specializzati (@tag multipli), scheduler autonomo, loop supervisionato (/loop) e controllo desktop PC sono inclusi in OmniLocal Pro.',
    descEn:
      'Specialized domain agents (@mentions), autonomous scheduler, supervised /loop and desktop PC control are included in OmniLocal Pro.',
    bulletsIt: [
      'Agenti di dominio personalizzabili con trigger pianificati e notifiche',
      'Controllo PC desktop con widget dedicato, action gate e conferme di sicurezza',
      'Connettori verticali ed esecuzione multi-agente in chat',
    ],
    bulletsEn: [
      'Custom domain agents with scheduled runs and notifications',
      'Desktop PC control with dedicated widget, action gate and confirmations',
      'Vertical connectors and multi-agent collaboration in chat',
    ],
  },
  apps: {
    titleIt: 'App Factory & Personal OS',
    titleEn: 'App Factory & Personal OS',
    descIt:
      'App Factory, Expense Tracker, Allenamento Pro, Dispensa, Finanza, Salute e micro-app web interne con stato sincronizzato sono inclusi in OmniLocal Pro.',
    descEn:
      'App Factory, Expense Tracker, Workout Pro, Pantry, Finance, Health and internal web micro-apps with synced SQLite state are included in OmniLocal Pro.',
    bulletsIt: [
      'Crea e modifica micro-app web interne direttamente dalla chat',
      'Stato SQLite condiviso tra micro-app, browser e agenti AI',
      'Suite Personal OS integrata (Spese, Dispensa, Allenamento, Dashboard)',
    ],
    bulletsEn: [
      'Create and update internal web micro-apps directly from chat',
      'Shared SQLite state across micro-apps, browser and AI agents',
      'Integrated Personal OS suite (Expenses, Pantry, Workouts, Dashboard)',
    ],
  },
  memory: {
    titleIt: 'Memoria Semantica v2 & RAG',
    titleEn: 'Semantic Memory v2 & RAG',
    descIt:
      'Memoria persistente cross-chat/progetti con embeddings neurali, FTS5 + supersede, export cifrato e RAG su allegati grandi sono inclusi in OmniLocal Pro.',
    descEn:
      'Persistent cross-chat/project memory with neural embeddings, FTS5 + supersede, encrypted export and large-file RAG are included in OmniLocal Pro.',
    bulletsIt: [
      'Estrazione automatica e ricerca semantica ibrida (FTS5 + vettori)',
      'Export/import cifrato con passphrase e cronologia revisioni',
      'RAG automatico su documenti e allegati lunghi',
    ],
    bulletsEn: [
      'Automatic extraction and hybrid semantic retrieval (FTS5 + vectors)',
      'Passphrase-encrypted export/import and revision history',
      'Automatic RAG over large attachments and documents',
    ],
  },
  integrations: {
    titleIt: 'Integrazioni Esterne, MCP & Mesh',
    titleEn: 'External Integrations, MCP & Mesh',
    descIt:
      'Email IMAP/SMTP, Google Calendar/Gmail, Samsung Health, server MCP, plugin/skills, Device Bridge e GPU Mesh sono inclusi in OmniLocal Pro.',
    descEn:
      'Email IMAP/SMTP, Google Calendar/Gmail, Samsung Health, MCP servers, plugins/skills, Device Bridge and GPU Mesh are included in OmniLocal Pro.',
    bulletsIt: [
      'Hub connessioni: Email, Google OAuth, Salute & Fitness',
      'Server MCP (stdio/HTTP/SSE) con lazy schema, Plugin, SKILL.md e Hooks',
      'Device Bridge mobile/Watch e GPU Mesh distribuita',
    ],
    bulletsEn: [
      'Connections hub: Email, Google OAuth, Health & Fitness',
      'MCP servers (stdio/HTTP/SSE) with lazy schemas, Plugins, SKILL.md and Hooks',
      'Mobile/Watch Device Bridge and distributed GPU Mesh',
    ],
  },
};

export function ProBadge({ compact = false }: { compact?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-0.5 rounded-full border border-amber-300/80 bg-amber-50 font-semibold uppercase tracking-wide text-amber-800 shrink-0 ${
        compact ? 'px-1 py-[1px] text-[8px] leading-none' : 'px-1.5 py-0.5 text-[9px] leading-none'
      }`}
      title="Disponibile in OmniLocal Pro"
    >
      <Lock className={compact ? 'h-2 w-2' : 'h-2.5 w-2.5'} aria-hidden="true" />
      PRO
    </span>
  );
}

export function ProFeatureGate({
  feature,
  onBackToChat,
}: {
  feature: ProFeatureKey;
  onBackToChat?: () => void;
}) {
  const { L } = useI18n();
  const copy = FEATURE_COPY[feature];
  const bullets = L('it', 'en') === 'it' ? copy.bulletsIt : copy.bulletsEn;

  return (
    <div className="flex-1 min-h-0 overflow-y-auto bg-[#FBFAF7] flex items-center justify-center p-6">
      <div className="w-full max-w-xl rounded-3xl border border-[#E7E3DA] bg-white p-6 sm:p-8 shadow-[0_2px_12px_rgba(16,16,16,0.04)] space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-2xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-700 shrink-0">
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base sm:text-lg font-semibold text-zinc-900">
                  {L(copy.titleIt, copy.titleEn)}
                </h2>
                <ProBadge />
              </div>
              <p className="text-xs text-zinc-500 mt-0.5">
                {L('Modulo OmniLocal Pro non installato in questa istanza Core (AGPL-3.0).', 'OmniLocal Pro module is not installed in this Core (AGPL-3.0) instance.')}
              </p>
            </div>
          </div>
        </div>

        <p className="text-sm text-zinc-700 leading-relaxed">
          {L(copy.descIt, copy.descEn)}
        </p>

        <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-4 space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-zinc-800">
            <Sparkles className="h-3.5 w-3.5 text-amber-600" />
            {L('Incluso nel modulo Pro', 'Included in the Pro module')}
          </div>
          <ul className="space-y-1.5 text-xs text-zinc-600 list-disc pl-4">
            {bullets.map((b, idx) => (
              <li key={idx}>{b}</li>
            ))}
          </ul>
        </div>

        <div className="text-xs text-zinc-500 leading-relaxed">
          {L(
            'Questa installazione usa il Core open-source (Chat locale, Modelli locali/API, Voce e Impostazioni base). Per sbloccare questa sezione installa il pacchetto privato ',
            'This installation runs the open-source Core (local Chat, local/API Models, Voice and base Settings). To unlock this section, install the private ',
          )}
          <code className="font-mono text-zinc-700">omnilocal_pro/</code>
          {L(' con licenza commerciale.', ' package under a commercial license.')}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          {onBackToChat && (
            <button
              type="button"
              onClick={onBackToChat}
              className="inline-flex items-center gap-1.5 rounded-full bg-zinc-900 hover:bg-zinc-800 text-white px-4 py-2 text-xs font-medium cursor-pointer transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              {L('Torna alla Chat', 'Back to Chat')}
            </button>
          )}
          <a
            href={LICENSE_URL}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-[#E3E0D6] bg-white hover:bg-[#F3F1EA] text-zinc-800 px-4 py-2 text-xs font-medium transition-colors"
          >
            {L('Scopri la Licenza Commerciale / Pro', 'View Commercial / Pro License')}
            <ExternalLink className="h-3.5 w-3.5 text-zinc-500" />
          </a>
        </div>
      </div>
    </div>
  );
}

export function ProSettingsCard({
  id,
  title,
  description,
}: {
  id: string;
  title: string;
  description: string;
}) {
  const { L } = useI18n();
  return (
    <div
      id={id}
      className="rounded-3xl border border-[#ECE9E2] bg-white/80 p-4 space-y-2.5 shadow-[0_1px_2px_rgba(16,16,16,0.03)] scroll-mt-6"
    >
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 min-w-0">
          <Lock className="h-4 w-4 text-amber-600 shrink-0" />
          <span className="text-xs font-semibold text-zinc-800 truncate">{title}</span>
          <ProBadge />
        </div>
        <a
          href={LICENSE_URL}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 rounded-full border border-amber-300/80 bg-amber-50 hover:bg-amber-100/80 px-2.5 py-1 text-[11px] font-medium text-amber-900 transition-colors shrink-0"
        >
          {L('Richiedi Pro', 'Get Pro')}
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>
      <p className="text-[11px] text-zinc-500 leading-relaxed">{description}</p>
      <div className="rounded-xl border border-dashed border-[#E3E0D6] bg-[#FBFAF7] px-3 py-2 text-[11px] text-zinc-500 flex items-center gap-2">
        <Lock className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
        <span>
          {L(
            'Funzione bloccata nella versione Open-Source Core (AGPL-3.0). Richiede il modulo privato omnilocal_pro/.',
            'Locked in the Open-Source Core edition (AGPL-3.0). Requires the private omnilocal_pro/ module.',
          )}
        </span>
      </div>
    </div>
  );
}
