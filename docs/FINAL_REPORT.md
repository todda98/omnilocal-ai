# Report finale — remediation OmniLocal AI

- **Data:** 2026-12-22
- **Repository:** https://github.com/todda98/omnilocal-ai
- **Branch:** `main`
- **Commit verificato:** `3c16a3e` (`test(engine): isolate llama binary for alias test`)
- **Base del piano:** `479bb61`
- **Commit pushati:** 27 (`479bb61..3c16a3e`)

## Esito sintetico

Il piano di remediation P0–P3 è stato eseguito e pushato. L'ultima CI su `main`
è verde su tutti e 6 i job. Licenza, branch protection, test di sicurezza,
documentazione, CHANGELOG, versioni e stato Git risultano verificati. Restano
solo attività manuali che richiedono l'intervento del maintainer o una sua
decisione.

**Stato:** verifiche automatiche completate con esito verde; in attesa delle
verifiche comportamentali V1–V10 dell'utente e del suo "ok" finale.

## Verifiche V1–V10

| # | Verifica | Esito | Evidenza |
|---|---|---|---|
| V1 | CI verde su `main` | **OK** | Run [51011719783](https://github.com/todda98/omnilocal-ai/actions/runs/51011719783): `conclusion=success`, 6/6 job verdi |
| V2 | Licenza e metadata GitHub | **OK** | API GitHub: licenza `AGPL-3.0` — "GNU Affero General Public License v3.0"; descrizione aggiornata; 20 topics; homepage `null` (nessun sito); Private vulnerability reporting attivo |
| V3 | Branch protection su `main` | **OK** | `strict=true`, force-push e cancellazioni bloccati; 6 required checks: `Version consistency`, `Backend Windows path validation`, `Backend tests (pytest)`, `Frontend build (Vite)`, `Expense Tracker tests and build`, `Dependency audit`. `enforce_admins=false`, quindi l'owner admin può ancora bypassare i check (nessun blocco per push diretti del maintainer) |
| V4 | Test di sicurezza | **OK** | 4 file in `backend/tests/security/`, 15 test passati |
| V5 | Documentazione `docs/` | **OK** | 20 file, inclusi tutti i 17 richiesti dal piano (21 con questo report) |
| V6 | `git status --short` pulito | **OK** | Output vuoto; `REMEDIATION_PLAN.md` e `programs/allenamento-pro/` sono esclusi solo localmente tramite `.git/info/exclude` (non committato) |
| V7 | CHANGELOG con `Breaking` | **OK** | `CHANGELOG.md` riga 8 `## [Unreleased]`, riga 9 `### Breaking` |
| V8 | Versioni allineate | **OK** | `scripts/check_versions.py`: "OK: versione prodotto 2.8.6 allineata" |
| V9 | README, screenshot e media | **OK** | `README.md` 49 righe; 6 screenshot in `docs/screenshots/` |
| V10 | Social preview GitHub | **MANUALE** | Da caricare nella pagina GitHub; il file attuale `docs/screenshots/01-home-dark-ocean.png` è 2160×1350, il formato suggerito è 1280×640 |

## Job CI dell'ultimo run

Run `51011719783` su commit `3c16a3e`:

- `Version consistency` — success
- `Backend Windows path validation` — success
- `Backend tests (pytest)` — success
- `Frontend build (Vite)` — success
- `Expense Tracker tests and build` — success
- `Dependency audit` — success

## Fix eseguiti dopo il primo push

- `2775d56` — `fix(ci): lock uvloop for non-Windows installs`: aggiunto `uvloop`
  con hash a `backend/requirements.lock`, risolvendo l'installazione
  `--require-hashes` di `uvicorn[standard]` su Linux.
- `d1d756e` — `fix(ui): read displayed version from package.json`: Sidebar legge
  `__APP_VERSION__` da Vite invece di mostrare `v2.7.10`.
- `16445cf` — `docs(changelog): document local_only and CLI breaking changes`.
- `5d8144e` — `fix(ci): scope Pillow audit exception`: `pip-audit` ignora solo
  `CVE-2026-137940` (Pillow 13.0.0 senza fix upstream), con motivazione in
  `docs/SECURITY_AUDIT.md` e allineamento di `docs/TESTING.md`.
- `98d901f` — `fix(deps): move capacitor cli to devDependencies`: rimossi i
  finding high di produzione del frontend legati a `@capacitor/cli`.
- `3985eeb` — `fix(deps): update papaparse to fixed release`: `papaparse`
  aggiornato da 5.5.4 a 5.7.2; resta solo `xlsx` come eccezione documentata.
- `3c16a3e` — `test(engine): isolate llama binary for alias test`: il test lungo
  Qwen4 usa un binario stub temporaneo e non dipende più da un'installazione
  locale di `llama-server` né dall'API GitHub.

## Verifiche locali

- Backend: `398 passed` con `pytest -q`.
- Security: `15 passed` con `pytest backend/tests/security -q`.
- Frontend: `npm ci`, `npm test` (43 passati), `npm run lint`, `npm run build`
  tutti verdi.
- Expense Tracker: `npm ci`, `npm test`, `npm run lint`, `npm run build` verdi.
- Versioni: `scripts/check_versions.py` OK (`2.8.6`).

## Eccezioni e finding residui documentati

- **Pillow 13.0.0 / CVE-2026-137940:** nessuna release corretta su PyPI al
  momento della verifica; l'app non usa `ImageMath`. Escape mirato
  `--ignore-vuln CVE-2026-137940`, documentato in `docs/SECURITY_AUDIT.md`.
- **Expense Tracker `xlsx`:** finding high senza fix disponibile; eccezione
  non bloccante documentata, già gestita in CI con `continue-on-error`.
- **Frontend:** restano vulnerabilità basse/moderate documentate in
  `docs/SECURITY_AUDIT.md`; nessun finding high in produzione dopo lo
  spostamento di `@capacitor/cli`.

## Attività manuali e decisioni dell'utente

1. **V10 Social preview:** caricare l'immagine dalla pagina GitHub (meglio se
   in formato 1280×640).
2. **Release firmate:** i workflow e la documentazione per firma APK Android e
   certificato Windows sono presenti (`docs/ANDROID_BUILD.md`, `docs/DESKTOP.md`,
   `docs/RELEASING.md`). Servono keystore/secret del maintainer
   (`ANDROID_KEYSTORE_*`, `WINDOWS_CERT_PFX`, `WINDOWS_CERT_PASSWORD`); nessuna
   release firmata è stata generata in questa sede.
3. **File locali non tracciati:** `REMEDIATION_PLAN.md` e
   `programs/allenamento-pro/` restano fuori dal repository. Decisione richiesta:
   tenerli esclusi localmente, rimuoverli o committarli.
4. **`docs/FINAL_REPORT.md`:** questo report è committato insieme alla nota
   sulle protezioni del repository in `SECURITY.md`.
5. **Branch protection:** `enforce_admins=false`. Se si vuole impedire anche
   all'admin di bypassare i required checks, attivare `enforce_admins=true`.

## Conclusione

Il piano è chiuso dal punto di vista tecnico e le verifiche automatiche sono
verdi. La dichiarazione definitiva di chiusura resta sospesa fino all'esito
delle verifiche V1–V10 dell'utente e al suo "ok".
