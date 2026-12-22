# Security Policy

OmniLocal AI è un progetto self-hosted in sviluppo attivo, mantenuto da una
persona sola. Le segnalazioni responsabili sono benvenute.

## Versioni supportate

- Ultima release minore pubblicata (oggi `v2.8.x`).
- Branch `main` (può contenere modifiche non ancora rilasciate).

Versioni precedenti non ricevono patch di sicurezza dedicate: aggiorna
all'ultima release o a `main`.

## Come segnalare

Usa **GitHub Security Advisories** (segnalazione privata) dal repository:
<https://github.com/todda98/omnilocal-ai/security/advisories/new>.

Non aprire issue pubbliche per vulnerabilità non ancora corrette. Includi:

- descrizione del problema e impatto stimato;
- passi di riproduzione o proof of concept minimale;
- versione, commit o release interessata, sistema operativo e modalità di
  esecuzione (desktop, web, Docker, LAN/Tailscale, Android);
- eventuali log o configurazioni **senza token, chiavi o dati personali**.

## Tempi (best-effort)

- Conferma di ricezione: entro 3 giorni lavorativi.
- Prima valutazione e triage: entro 7 giorni lavorativi.
- Fix per problemi critici o ad alto impatto: appena possibile, con
  coordinamento sul canale dell'advisory.

Sono tempi indicativi: il progetto non offre SLA né garanzie contrattuali.

## Scope

Sono in scope:

- backend FastAPI (`backend/`) e autenticazione token API;
- frontend React (`frontend/`);
- app desktop Windows (`desktop/`);
- wrapper Android/Capacitor (`frontend/android/`);
- client e server MCP, CLI agent, tool PC;
- App Factory e app interne servite su `/apps/<slug>/`.

Sono fuori scope, salvo impatto concreto su OmniLocal: vulnerabilità di modelli
LLM o server esterni (llama.cpp, Ollama, vLLM, ecc.), configurazioni Docker
volutamente esposte su Internet senza TLS/token, estensioni del browser.
I rischi accettati e i limiti attuali sono descritti in
[`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md). Posizione dei dati, backup,
cifratura e cancellazione sono documentati in
[`docs/DATA_LIFECYCLE.md`](docs/DATA_LIFECYCLE.md).

## Protezioni del repository

Il branch `main` è protetto: richiede i controlli CI (`Version consistency`,
`Backend Windows path validation`, `Backend tests (pytest)`, `Frontend build
(Vite)`, `Expense Tracker tests and build`, `Dependency audit`), blocca
force-push e cancellazioni ed è aggiornato con `strict=true`. La protezione è
configurata con `enforce_admins=false`: l'amministratore del repository può
quindi bypassare i controlli per push diretti, ad esempio durante la
manutenzione. I dettagli della verifica sono in
[`docs/FINAL_REPORT.md`](docs/FINAL_REPORT.md).

## Bug bounty e safe harbor

Non è previsto alcun bug bounty né compenso economico.

Per ricerche in buona fede: non accedere a dati di altri utenti, non
danneggiare servizi né persistere accessi, testa solo su istanze e dati tuoi,
e dai un tempo ragionevole per la correzione prima di divulgare. Il progetto
non intende intraprendere azioni legali per ricerche condotte in questo modo.

## Dopo la segnalazione

La correzione viene preparata in privato, testata e rilasciata; se utile,
l'advisory viene pubblicato con dettagli tecnici e crediti (se richiesti).
