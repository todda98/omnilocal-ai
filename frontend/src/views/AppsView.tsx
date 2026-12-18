import { useCallback, useEffect, useState } from 'react';
import { AppWindow, Boxes, ChevronRight, ExternalLink, LayoutDashboard, Package, Receipt, Settings, XCircle } from 'lucide-react';
import type { AppTab } from '../types';
import { useI18n } from '../lib/i18n';

interface Props {
  getApi: (path: string) => string;
  onOpenTab: (tab: AppTab) => void;
  autoOpenExpense?: boolean;
  onAutoOpenConsumed?: () => void;
}

/**
 * Vista "App" (OL-15): raccoglie Dashboard, Spese (app web integrata),
 * Dispensa, Programmi e gli accessi rapidi a Modelli e Impostazioni.
 */
export function AppsView({ getApi, onOpenTab, autoOpenExpense, onAutoOpenConsumed }: Props) {
  const { t } = useI18n();
  const [programs, setPrograms] = useState<any[]>([]);
  const [expenseWebApp, setExpenseWebApp] = useState<any>(null);
  const [notice, setNotice] = useState('');

  const loadPrograms = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/programs/overview'));
      if (!res.ok) return;
      const json = await res.json();
      setPrograms(json.programs || []);
    } catch {
      /* fallback statico sui tile */
    }
  }, [getApi]);

  useEffect(() => {
    void loadPrograms();
  }, [loadPrograms]);

  const openExpenseTracker = useCallback(() => {
    const exp = programs.find(
      p => p.id === 'builtin-expense-tracker' || p.target_tab === 'expense-tracker',
    );
    if (exp && exp.available === false) {
      setNotice(exp.unavailable_reason || 'App Spese non disponibile in questo profilo.');
      return;
    }
    setNotice('');
    setExpenseWebApp(
      exp || {
        id: 'builtin-expense-tracker',
        name: t('navExpenses'),
        target_url: '/apps/expense-tracker/',
      },
    );
  }, [programs, t]);

  useEffect(() => {
    if (autoOpenExpense) {
      openExpenseTracker();
      onAutoOpenConsumed?.();
    }
  }, [autoOpenExpense, openExpenseTracker, onAutoOpenConsumed]);

  const tiles: Array<{
    id: string;
    title: string;
    desc: string;
    Icon: typeof LayoutDashboard;
    onClick: () => void;
  }> = [
    {
      id: 'dashboard',
      title: t('navDashboard'),
      desc: 'Stato sistema, GPU, VRAM e attività recenti',
      Icon: LayoutDashboard,
      onClick: () => onOpenTab('dashboard'),
    },
    {
      id: 'expense-tracker',
      title: t('navExpenses'),
      desc: 'Movimenti, budget, conti e investimenti sincronizzati',
      Icon: Receipt,
      onClick: openExpenseTracker,
    },
    {
      id: 'pantry',
      title: t('navPantry'),
      desc: 'Scorte di casa, scadenze e lista spesa condivisa',
      Icon: Package,
      onClick: () => onOpenTab('pantry'),
    },
    {
      id: 'programs',
      title: t('navPrograms'),
      desc: `${programs.length > 0 ? `${programs.length} registrati · ` : ''}App web, CLI allowlist e connettori MCP`,
      Icon: AppWindow,
      onClick: () => onOpenTab('programs'),
    },
  ];

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-3 sm:px-6 md:px-8 py-5 pb-24 md:pb-8">
      <div className="max-w-3xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">{t('navApps')}</h1>
          <p className="text-sm text-zinc-500 mt-1">Strumenti personali, dati locali e utilità di sistema.</p>
        </div>

        {notice && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-center justify-between gap-3">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} className="p-2 cursor-pointer" aria-label="Chiudi">
              <XCircle className="h-4 w-4" />
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {tiles.map(({ id, title, desc, Icon, onClick }) => (
            <button
              key={id}
              type="button"
              onClick={onClick}
              className="text-left rounded-2xl border border-[#ECE9E2] bg-white hover:bg-[#F3F1EA] transition-colors p-4 min-h-[84px] flex flex-col justify-between gap-2 cursor-pointer"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-emerald-700">
                  <Icon className="h-5 w-5" />
                </span>
                <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
              </div>
              <div className="min-w-0">
                <div className="font-semibold text-sm text-zinc-900 truncate">{title}</div>
                <div className="text-xs text-zinc-500 line-clamp-2 mt-0.5">{desc}</div>
              </div>
            </button>
          ))}
        </div>

        <div className="rounded-2xl border border-[#ECE9E2] bg-white divide-y divide-[#ECE9E2] overflow-hidden">
          <button
            type="button"
            onClick={() => onOpenTab('hub')}
            className="w-full min-h-[60px] px-4 py-3 flex items-center gap-3 text-left hover:bg-[#F3F1EA] transition-colors cursor-pointer"
          >
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-zinc-700 shrink-0">
              <Boxes className="h-5 w-5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-zinc-900 truncate">{t('navModels')}</span>
              <span className="block text-xs text-zinc-500 truncate">Catalogo Hugging Face, quantizzazioni e download GGUF</span>
            </span>
            <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
          </button>

          <button
            type="button"
            onClick={() => onOpenTab('settings')}
            className="w-full min-h-[60px] px-4 py-3 flex items-center gap-3 text-left hover:bg-[#F3F1EA] transition-colors cursor-pointer"
          >
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-zinc-700 shrink-0">
              <Settings className="h-5 w-5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-zinc-900 truncate">{t('navSettings')}</span>
              <span className="block text-xs text-zinc-500 truncate">Connessioni, memoria, voce, backup e aspetto</span>
            </span>
            <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
          </button>
        </div>
      </div>

      {expenseWebApp && (
        <div className="fixed inset-0 z-50 flex flex-col bg-[#FBFAF7]" role="dialog" aria-modal="true" aria-label={expenseWebApp.name}>
          <div className="flex items-center gap-3 border-b border-[#E7E3DA] bg-white px-4 py-2.5">
            <Receipt className="h-4 w-4 text-emerald-600 shrink-0" />
            <span className="font-semibold text-zinc-900 text-sm truncate">{expenseWebApp.name}</span>
            <span className="hidden sm:inline text-[11px] text-zinc-500">App interna · dati sincronizzati con OmniLocal</span>
            <a
              href={expenseWebApp.target_url}
              target="_blank"
              rel="noreferrer"
              className="ml-auto inline-flex items-center gap-1.5 rounded-full px-3 min-h-[44px] sm:min-h-[36px] text-xs font-medium bg-[#F3F1EA] text-zinc-700 hover:bg-[#E7E3DA]"
            >
              <ExternalLink className="h-3.5 w-3.5" /> Nuova scheda
            </a>
            <button
              type="button"
              className="inline-flex items-center gap-1.5 rounded-full px-3.5 min-h-[44px] sm:min-h-[36px] text-xs font-medium bg-zinc-900 text-white hover:bg-zinc-700 cursor-pointer"
              onClick={() => setExpenseWebApp(null)}
            >
              <XCircle className="h-3.5 w-3.5" /> Chiudi
            </button>
          </div>
          <iframe src={expenseWebApp.target_url} title={expenseWebApp.name} className="flex-1 w-full border-0 bg-white" />
        </div>
      )}
    </div>
  );
}
