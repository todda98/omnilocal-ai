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

Misure presenti nel backend (`backend/main.py`):

- validazione dello slug (`^[a-z0-9][a-z0-9-]{1,39}$`) e confinamento dei file
  risolti dentro `programs/<slug>/` (blocco del path traversal);
- header `Content-Security-Policy` `INTERNAL_APP_CSP` per le risposte delle app:
  `connect-src 'self'`, `frame-src 'none'`, `form-action 'none'`,
  `base-uri 'none'`, `object-src 'none'`, immagini solo self/data;
- `Cache-Control: no-store` per HTML, JSON, JS e CSS;
- `app.json` è gestito da OmniLocal e non dalle API di scrittura file.

## Cosa non è protetto

- `script-src 'self' 'unsafe-inline'` è ancora necessario per le app generate
  con script inline: la CSP mitiga esfiltrazioni verso domini esterni ma non
  un XSS presente nell'app.
- Le app possono chiamare le API `/api/*` consentite dalla CSP (stesso origine).
  Non esiste un consenso per-app o un token separato per singola app.
- Il contenuto delle app non è isolato in un iframe sandboxato con origine
  distinta: app malevole possono leggere dati accessibili dal browser.
- `local_only` non si applica alle richieste del browser dell'utente verso il
  backend né al contenuto dell'app.

## Buone pratiche

- Genera e apri app solo da fonti di cui ti fidi.
- Evita di incollare segreti o token nel codice delle app.
- Rivedi i file in `programs/<slug>/` prima di distribuirli.
- Per un'esposizione in LAN usa token API, TLS (Tailscale/HTTPS) e non
  condividere l'istanza con utenti non fidati.

## Limiti attuali

- Non c'è ancora un consenso esplicito per-app né una firma/allowlist delle
  app installate.
- Le app non sono eseguite in un browser separato o in un'origine isolata.
- Vedi `docs/SECURITY_MODEL.md` per il quadro complessivo.

## Test

`backend/tests/test_app_factory_training.py`, `backend/tests/test_apps_sync.py`,
`backend/tests/security/test_app_factory_headers.py`, e i test collegati in
`backend/tests/test_phase14_security.py`.
