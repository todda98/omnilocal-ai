import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'ai.omnilocal.phone',
  appName: 'OmniLocal AI',
  webDir: 'dist',
  server: {
    androidScheme: 'http',
    cleartext: true
    // allowNavigation rimosso (spec Fase 1.2): la WebView naviga solo verso
    // l'origine locale dell'app; i link esterni li intercetta MainActivity
    // (shouldOverrideUrlLoading) e li apre nel browser di sistema.
  },
  plugins: {
    // CapacitorHttp DISABILITATO: intercettava fetch/XHR e li mandava sullo stack
    // HTTP nativo Android, che su alcuni dispositivi falliva in modo intermittente
    // ("server non raggiungibile" a dispetto di Chrome/Tailscale funzionanti).
    // Con enabled:false tutte le richieste passano dal network dello WebView,
    // identico al browser (che funziona). Nessun codice usa l'API del plugin.
    CapacitorHttp: {
      enabled: false
    }
  }
};

export default config;
