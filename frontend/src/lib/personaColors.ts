export interface PersonaColorTheme {
  id: string;
  label: string;
  swatch: string;
  pill: string;
  badge: string;
  cardAccent: string;
  /** Sfondo/bordo del messaggio dell'agente in chat. */
  bubble: string;
  /** Cerchietto con l'icona/avatar dell'agente. */
  avatar: string;
}

const THEMES: Record<string, PersonaColorTheme> = {
  emerald: {
    id: 'emerald',
    label: 'Verde',
    swatch: 'bg-emerald-500',
    pill: 'bg-emerald-600/15 text-emerald-800 border border-emerald-600/35',
    badge: 'bg-emerald-50 text-emerald-800 border border-emerald-200',
    cardAccent: 'border-emerald-200/90 hover:border-emerald-300',
    bubble: 'rounded-2xl border border-emerald-200/80 bg-emerald-50/60 px-4 py-3',
    avatar: 'bg-emerald-100 text-emerald-700 border border-emerald-200',
  },
  amber: {
    id: 'amber',
    label: 'Ambra',
    swatch: 'bg-amber-500',
    pill: 'bg-amber-500/15 text-amber-900 border border-amber-500/35',
    badge: 'bg-amber-50 text-amber-900 border border-amber-200',
    cardAccent: 'border-amber-200/90 hover:border-amber-300',
    bubble: 'rounded-2xl border border-amber-200/80 bg-amber-50/60 px-4 py-3',
    avatar: 'bg-amber-100 text-amber-800 border border-amber-200',
  },
  sky: {
    id: 'sky',
    label: 'Azzurro',
    swatch: 'bg-sky-500',
    pill: 'bg-sky-500/15 text-sky-900 border border-sky-500/35',
    badge: 'bg-sky-50 text-sky-800 border border-sky-200',
    cardAccent: 'border-sky-200/90 hover:border-sky-300',
    bubble: 'rounded-2xl border border-sky-200/80 bg-sky-50/60 px-4 py-3',
    avatar: 'bg-sky-100 text-sky-700 border border-sky-200',
  },
  violet: {
    id: 'violet',
    label: 'Viola',
    swatch: 'bg-violet-500',
    pill: 'bg-violet-500/15 text-violet-900 border border-violet-500/35',
    badge: 'bg-violet-50 text-violet-800 border border-violet-200',
    cardAccent: 'border-violet-200/90 hover:border-violet-300',
    bubble: 'rounded-2xl border border-violet-200/80 bg-violet-50/60 px-4 py-3',
    avatar: 'bg-violet-100 text-violet-700 border border-violet-200',
  },
  blue: {
    id: 'blue',
    label: 'Blu',
    swatch: 'bg-blue-500',
    pill: 'bg-blue-600/15 text-blue-900 border border-blue-600/35',
    badge: 'bg-blue-50 text-blue-800 border border-blue-200',
    cardAccent: 'border-blue-200/90 hover:border-blue-300',
    bubble: 'rounded-2xl border border-blue-200/80 bg-blue-50/60 px-4 py-3',
    avatar: 'bg-blue-100 text-blue-700 border border-blue-200',
  },
  indigo: {
    id: 'indigo',
    label: 'Indaco',
    swatch: 'bg-indigo-500',
    pill: 'bg-indigo-500/15 text-indigo-900 border border-indigo-500/35',
    badge: 'bg-indigo-50 text-indigo-800 border border-indigo-200',
    cardAccent: 'border-indigo-200/90 hover:border-indigo-300',
    bubble: 'rounded-2xl border border-indigo-200/80 bg-indigo-50/60 px-4 py-3',
    avatar: 'bg-indigo-100 text-indigo-700 border border-indigo-200',
  },
  rose: {
    id: 'rose',
    label: 'Rosa',
    swatch: 'bg-rose-500',
    pill: 'bg-rose-500/15 text-rose-900 border border-rose-500/35',
    badge: 'bg-rose-50 text-rose-800 border border-rose-200',
    cardAccent: 'border-rose-200/90 hover:border-rose-300',
    bubble: 'rounded-2xl border border-rose-200/80 bg-rose-50/60 px-4 py-3',
    avatar: 'bg-rose-100 text-rose-700 border border-rose-200',
  },
  teal: {
    id: 'teal',
    label: 'Ottanio',
    swatch: 'bg-teal-500',
    pill: 'bg-teal-500/15 text-teal-900 border border-teal-500/35',
    badge: 'bg-teal-50 text-teal-800 border border-teal-200',
    cardAccent: 'border-teal-200/90 hover:border-teal-300',
    bubble: 'rounded-2xl border border-teal-200/80 bg-teal-50/60 px-4 py-3',
    avatar: 'bg-teal-100 text-teal-700 border border-teal-200',
  },
  cyan: {
    id: 'cyan',
    label: 'Ciano',
    swatch: 'bg-cyan-500',
    pill: 'bg-cyan-500/15 text-cyan-900 border border-cyan-500/35',
    badge: 'bg-cyan-50 text-cyan-800 border border-cyan-200',
    cardAccent: 'border-cyan-200/90 hover:border-cyan-300',
    bubble: 'rounded-2xl border border-cyan-200/80 bg-cyan-50/60 px-4 py-3',
    avatar: 'bg-cyan-100 text-cyan-700 border border-cyan-200',
  },
  slate: {
    id: 'slate',
    label: 'Ardesia',
    swatch: 'bg-slate-500',
    pill: 'bg-slate-500/15 text-slate-900 border border-slate-500/30',
    badge: 'bg-slate-100 text-slate-800 border border-slate-200',
    cardAccent: 'border-slate-200/90 hover:border-slate-300',
    bubble: 'rounded-2xl border border-slate-200/80 bg-slate-50/70 px-4 py-3',
    avatar: 'bg-slate-100 text-slate-700 border border-slate-200',
  },
  zinc: {
    id: 'zinc',
    label: 'Neutro',
    swatch: 'bg-zinc-500',
    pill: 'bg-[#F3F1EA] text-zinc-700',
    badge: 'bg-zinc-100 text-zinc-700 border border-zinc-200',
    cardAccent: 'border-zinc-200 hover:border-zinc-300',
    bubble: 'rounded-2xl border border-zinc-200 bg-white/70 px-4 py-3',
    avatar: 'bg-zinc-100 text-zinc-700 border border-zinc-200',
  },
};

export const PERSONA_COLOR_LIST: PersonaColorTheme[] = Object.values(THEMES);

export function getPersonaColorTheme(color?: string | null): PersonaColorTheme {
  const key = (color || 'zinc').trim().toLowerCase();
  return THEMES[key] || THEMES.zinc;
}
