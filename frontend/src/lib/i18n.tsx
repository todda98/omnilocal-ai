import React, { createContext, useContext, useEffect, useState } from 'react';

export type Lang = 'it' | 'en';

const STRINGS = {
  it: {
    tagLocal: 'Locale & Privato',
    navChat: 'Chat',
    navStudio: 'Studio',
    navHub: 'Modelli',
    navHubShort: 'Modelli',
    navMedia: 'Studio',
    navProjects: 'Progetti',
    navWorkspace: 'Progetti',
    navHome: 'App',
    navApps: 'App',
    navAgents: 'Agenti',
    navDashboard: 'Dashboard',
    navExpenses: 'Spese',
    navPantry: 'Dispensa',
    navHealth: 'Salute',
    navPrograms: 'Programmi',
    navModels: 'Modelli',
    navMore: 'Altro',
    navSettings: 'Impostazioni',
    backTo: 'Torna a',
    invalidNavTarget: 'Destinazione non valida o non disponibile',
    newChat: 'Nuova chat',
    history: 'Cronologia',
    noChats: 'Nessuna chat recente',
    rename: 'Rinomina',
    delete: 'Elimina',
    localDevice: 'Locale',
    online: 'Online',
    openMenu: 'Apri menu',
    unloadGpu: 'Scarica GPU',
    composerPlaceholder: 'Chiedi a OmniLocal (o / per agenti)...',
    composerDisclaimer: 'OmniLocal può commettere errori: controlla i comandi critici e gli output di sistema.',
    agents: 'Agenti',
    agentsLabel: 'Agenti & Workflow Rapidi (`/`)',
    gallery: 'Galleria Locale',
    creations: 'creazioni',
    searchGallery: 'Cerca prompt o modello...',
    compareToggle: 'Modalità confronto: seleziona 2 immagini',
    compareHint: 'Modalità confronto attiva: tocca 2 immagini per confrontarle (la terza selezione sostituisce la prima).',
    compareBtn: 'Confronta (2)',
    compareTitle: 'Confronto Immagini',
    refreshGallery: 'Aggiorna galleria',
    noImages: 'Nessuna immagine generata ancora.',
    noSearchResults: 'Nessuna immagine corrisponde alla ricerca.',
    paramModel: 'Modello',
    paramSteps: 'Passi',
    paramCfg: 'CFG',
    paramSeed: 'Seed',
    paramSize: 'Dimensioni',
    paramPrompt: 'Prompt',
    diffLegend: 'Le righe evidenziate in ambra indicano i parametri diversi tra le due immagini.',
    mediaSubmitting: 'Invio richiesta...',
    mediaCancelling: 'Annullamento richiesto...',
    mediaViewActiveJob: 'Vedi lavoro attivo',
    mediaBusyTitle: 'Motore Studio occupato',
    mediaCancelled: 'Generazione annullata.',
    mediaTimedOut: 'Generazione scaduta per timeout.',
    language: 'Lingua',
    serverOffline: 'Server non connesso',
    authFix: 'Apri impostazioni e incolla il token',
    retryDetect: 'Riprova auto-detect',
  },
  en: {
    tagLocal: 'Local & Private',
    navChat: 'Chat',
    navStudio: 'Studio',
    navHub: 'Models',
    navHubShort: 'Models',
    navMedia: 'Studio',
    navProjects: 'Projects',
    navWorkspace: 'Projects',
    navHome: 'Apps',
    navApps: 'Apps',
    navAgents: 'Agents',
    navDashboard: 'Dashboard',
    navExpenses: 'Expenses',
    navPantry: 'Pantry',
    navHealth: 'Health',
    navPrograms: 'Programs',
    navModels: 'Models',
    navMore: 'More',
    navSettings: 'Settings',
    backTo: 'Back to',
    invalidNavTarget: 'Invalid or unavailable destination',
    newChat: 'New chat',
    history: 'History',
    noChats: 'No recent chats',
    rename: 'Rename',
    delete: 'Delete',
    localDevice: 'Local',
    online: 'Online',
    openMenu: 'Open menu',
    unloadGpu: 'Unload GPU',
    composerPlaceholder: 'Ask OmniLocal (or / for agents)...',
    composerDisclaimer: 'OmniLocal can make mistakes: double-check critical commands and system outputs.',
    agents: 'Agents',
    agentsLabel: 'Quick Agents & Workflows (`/`)',
    gallery: 'Local Gallery',
    creations: 'creations',
    searchGallery: 'Search prompt or model...',
    compareToggle: 'Compare mode: pick 2 images',
    compareHint: 'Compare mode on: tap 2 images to compare them (a 3rd pick replaces the first).',
    compareBtn: 'Compare (2)',
    compareTitle: 'Image Compare',
    refreshGallery: 'Refresh gallery',
    noImages: 'No images generated yet.',
    noSearchResults: 'No images match your search.',
    paramModel: 'Model',
    paramSteps: 'Steps',
    paramCfg: 'CFG',
    paramSeed: 'Seed',
    paramSize: 'Size',
    paramPrompt: 'Prompt',
    diffLegend: 'Amber-highlighted rows show the parameters that differ between the two images.',
    mediaSubmitting: 'Submitting request...',
    mediaCancelling: 'Cancellation requested...',
    mediaViewActiveJob: 'View active job',
    mediaBusyTitle: 'Studio engine busy',
    mediaCancelled: 'Generation cancelled.',
    mediaTimedOut: 'Generation timed out.',
    language: 'Language',
    serverOffline: 'Server not connected',
    authFix: 'Open settings and paste the token',
    retryDetect: 'Retry auto-detect',
  },
};

export type I18nKey = keyof typeof STRINGS.it;

interface I18nContextValue {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: I18nKey) => string;
  L: (it: string, en: string) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

const STORAGE_KEY = 'omnilocal-lang';

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'it' || saved === 'en') return saved;
  } catch {
    /* localStorage unavailable */
  }
  return (navigator.language || 'en').toLowerCase().startsWith('it') ? 'it' : 'en';
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);

  const setLang = (l: Lang) => {
    setLangState(l);
    try {
      localStorage.setItem(STORAGE_KEY, l);
    } catch {
      /* noop */
    }
  };

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const t = (key: I18nKey) => STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
  const L = (it: string, en: string) => (lang === 'en' ? en : it);

  return <I18nContext.Provider value={{ lang, setLang, t, L }}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error('useI18n deve essere usato dentro <I18nProvider>');
  return ctx;
}