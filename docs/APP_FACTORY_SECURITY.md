# App Factory e app web interne

App Factory crea piccole app HTML/JS in `programs/<slug>/`, servite dal backend
su `/apps/<slug>/` senza build o riavvio. Le app possono leggere e scrivere uno
stato condiviso tramite `/api/apps/<slug>/state` e usare l'oggetto
`window.OmniApp` in pagina. Le app Vite esistenti (per esempio
`programs/expense-tracker/`) sono servite dalla loro cartella `dist/`.

## Modello di fiducia

Le app interne sono considerate **codice trusted same-origin**: girano nel
browser sullo stesso dominio del backend e possono chiamare le API locali con
le credenziali della sessione. Non sono un confine di sicurezza tra loro o
rispetto al backend. Un'app generata da un LLM o importata da altri va
controllata prima di essere aperta.

Misure presenti nel backend (`backend/main.py`, `backend/features/apps/`):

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

## Cosa non è protetto

- `script-src 'self' 'unsafe-inline'` è ancora necessario per le app generate
  con script inline: la CSP mitiga esfiltrazioni verso domini esterni ma non
  un XSS presente nell'app.
- Le app possono chiamare le API `/api/*` consentite dalla CSP (stesso origine).
  Non esiste un token separato per singola app.
- Il contenuto delle app non è isolato in un'iframe con origine distinta: app
  malevole possono leggere dati accessibili dal browser.
- `local_only` non si applica alle richieste del browser dell'utente verso il
  backend né al contenuto dell'app.

## Buone pratiche

- Genera e apri app solo da fonti di cui ti fidi e lascia disattivato il
  consenso App Factory se non ti servono app generate.
- Evita di incollare segreti o token nel codice delle app.
- Rivedi i file in `programs/<slug>/` prima di distribuirli.
- Per un'esposizione in LAN/Tailscale usa token API e TLS (Tailscale/HTTPS),
  valuta di disattivare App Factory e non condividere l'istanza con utenti non
  fidati.
- Tieni backup regolari (`Settings → Backup`) prima di installare app di terzi.

## Evoluzione consigliata

L'isolamento forte (origine separata per le app e token con scope limitato
all'endpoint `/api/apps/<app>/state`, senza accesso al token principale) è il
passo successivo e non fa parte di questo intervento.

## Limiti attuali

- Non c'è ancora una firma/allowlist delle app installate né un consenso
  per-app lato backend.
- Le app non sono eseguite in un browser separato o in un'origine isolata.
- Vedi `docs/SECURITY_MODEL.md` per il quadro complessivo.

## Test

`backend/tests/test_app_factory_training.py`, `backend/tests/test_apps_sync.py`
(validazione `owner_id`/`app_id` e isolamento tra owner con lo stesso token),
`backend/tests/security/test_app_factory_headers.py`, i test collegati in
`backend/tests/test_phase14_security.py` e
`frontend/tests/appFactoryConsent.test.ts`.
