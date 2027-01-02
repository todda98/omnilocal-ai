# App Factory e app web interne

App Factory crea piccole app HTML/JS in `programs/<slug>/`, servite dal backend
su `/apps/<slug>/` senza build o riavvio. Le app possono leggere e scrivere uno
stato condiviso tramite `/api/apps/<slug>/state` e usare l'oggetto
`window.OmniApp` in pagina. Le app Vite esistenti (per esempio
`programs/expense-tracker/`) sono servite dalla loro cartella `dist/`.

## Modello di fiducia e Isolamento Sandbox

Omniko distingue due categorie di app web servite sotto `/apps/<slug>/`:

1. **App generate da App Factory (`is_factory_generated(slug) == True`) — Sandbox con origine opaca:**
   - Gira in un iframe **`sandbox="allow-scripts allow-forms allow-downloads"`**
     **senza `allow-same-origin`** e senza `allow-popups` (`AppFactoryFrame.tsx`,
     `appFactorySandbox.ts`).
   - Il backend impone l'header HTTP `FACTORY_SANDBOX_HTML_CSP`:
     `sandbox allow-scripts allow-forms allow-downloads; default-src 'self';
     script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';
     img-src 'self' data: blob:; connect-src 'none'; frame-src 'none';
     form-action 'none'; base-uri 'none'; object-src 'none';
     frame-ancestors 'self'` + `X-Omniko-App-Isolation: opaque-sandbox-bridge`.
     Anche aprendo direttamente `/apps/<slug>/` in un tab separato, il browser
     forza un'origine opaca (`null`) senza `localStorage` e con `connect-src 'none'`.
   - Il master token API (`omnilocal_api_token`) **non** viene mai passato nel
     frammento URL né esposto in `localStorage`.
   - `window.OmniApp` (`omnilocal.js`, servito dinamicamente dal backend per le
     app generate) usa esclusivamente un bridge `postMessage` (`omniko-app-bridge`)
     verso il componente host `AppFactoryFrame`, che inoltra **solo**
     `GET`/`PUT /api/apps/<slug>/state` per lo slug esatto dell'iframe aperto.
2. **App first-party bundled (`expense-tracker`, `allenamento-pro` in `dist/`) — Same-origin fidato:**
   - Codice first-party compilato in bundle; mantiene `INTERNAL_APP_CSP`
     (`connect-src 'self'`) e `allow-same-origin` per chiamare le proprie route
     dedicate (`/api/apps/expense-tracker/*`).

Misure comuni nel backend (`backend/main.py`, `omnilocal_pro/backend/features/apps/`):

- validazione dello slug (`^[a-z0-9][a-z0-9-]{1,39}$`) e confinamento dei file
  risolti dentro `programs/<slug>/` (blocco del path traversal);
- `factory.py::_write_safe` rifiuta percorsi assoluti, `..`, segmenti che
  iniziano con `.`, `:` e file protetti (`app.json`), e verifica che il file
  risolto resti dentro la cartella dell'app;
- limiti di scrittura in `write_files`: massimo 30 file per chiamata, 1 MB per
  file e 5 MB totali;
- header `Content-Security-Policy` `INTERNAL_APP_CSP` per le risposte delle app:
  `connect-src 'self'`, `frame-src 'none'`, `form-action 'none'`,
  `base-uri 'none'`, `object-src 'none'`, immagini solo self/data;
- `Cache-Control: no-store` per HTML, JSON, JS e CSS;
- `app.json` è gestito da OmniLocal e non dalle API di scrittura file;
- validazione di `owner_id` e `app_id` (solo caratteri sicuri, niente `..` né
  separatori di path) sugli endpoint di stato e di riepilogo: valori anomali
  vengono rifiutati con HTTP 400.

## Cosa può fare un'app malevola

Un'app generata o modificata da terzi gira con l'origine di OmniLocal e nel
browser dell'utente può:

- leggere `localStorage`, incluso il token API locale (`omnilocal_api_token`);
- chiamare le API `/api/*` protette con quel token, come se fosse l'utente;
- leggere e scrivere lo stato di **qualsiasi** app e di **qualsiasi**
  `owner_id`, perché `owner_id` è una chiave di partizione e non
  un'autenticazione: chi ha il token ha accesso a tutte le partizioni;
- esfiltrare dati se riesce a contattare un server esterno (la CSP limita ma
  non sostituisce l'isolamento).

## Consenso e mitigazioni lato interfaccia

- Prima di aprire un'app generata compare un avviso bloccante
  (`AppFactoryConsentDialog`) che spiega i rischi; l'utente può aprire una
  volta o consentire App Factory in modo permanente.
- Il consenso è **locale al browser** (`localStorage`,
  `omnilocal_allow_app_factory`) ed è modificabile da Impostazioni → App Factory
  o dal banner nelle viste App/Programs. Non è un controllo di sicurezza lato
  server: chi ha il token API può comunque chiamare gli endpoint.
- Gli iframe delle app generate hanno `sandbox="allow-scripts allow-same-origin
  allow-forms allow-popups allow-downloads"`: è una misura di irrobustimento,
  **non** un confine di sicurezza, perché `allow-same-origin` mantiene
  l'accesso a `localStorage`, `window.OmniApp` e alle API.
- Le pagine e gli asset sotto `/apps/*` sono serviti **senza token** (sono file
  statici); gli endpoint `/api/apps/*` sono dietro il middleware del token
  quando `OMNILOCAL_API_TOKEN` è impostato. Senza token configurato l'intera
  istanza è aperta (avviso all'avvio in `backend/main.py`).

## Cosa non è protetto (limiti residui)

- `script-src 'self' 'unsafe-inline'` è ancora necessario per le app generate
  con script inline; grazie a `sandbox` senza `allow-same-origin` e
  `connect-src 'none'`, un XSS dentro un'app generata resta comunque confinato
  all'origine opaca dell'app stessa e non può leggere il token API né
  contattare altri endpoint `/api/*`.
- Le app first-party bundled (`expense-tracker`, `allenamento-pro`) restano
  same-origin.
- Non c'è ancora una firma crittografica/allowlist lato backend per app
  importate da terzi; resta quindi attivo il consenso esplicito
  (`AppFactoryConsentDialog`) prima della prima apertura.

## Test

`backend/tests/security/test_app_factory_isolation.py`,
`backend/tests/security/test_app_factory_headers.py`,
`backend/tests/test_app_factory_training.py`, `backend/tests/test_apps_sync.py`,
`backend/tests/test_phase14_security.py`,
`frontend/tests/appFactorySandbox.test.ts` e
`frontend/tests/appFactoryConsent.test.ts`.
