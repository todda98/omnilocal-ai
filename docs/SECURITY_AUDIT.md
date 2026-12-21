# Audit dipendenze

Questo documento registra come vengono eseguiti gli audit delle dipendenze in
CI e i finding noti accettati o in attesa di correzione.

## Cosa esegue la CI

Il job `audit` di `.github/workflows/ci.yml` esegue:

- `pip-audit -r backend/requirements.lock`
- `pip-audit -r backend/requirements-audio.lock`
- `pip-audit -r backend/requirements-dev.lock`
- `npm audit --omit=dev --audit-level=high` in `frontend/`
- `npm audit --omit=dev --audit-level=high` in `programs/expense-tracker/`

L'installazione delle dipendenze Python in CI, Docker e negli installer usa i
file `requirements*.lock` con `--require-hashes`. I lock sono generati con
`pip-compile` dai file `.txt`; le istruzioni per rigenerarli sono in
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Finding noti

### Expense Tracker: `xlsx` (high, non bloccante)

`programs/expense-tracker/package.json` dipende da `xlsx@^0.18.5`. L'ultima
versione pubblicata su npm è la 0.18.5, che risulta affetta da:

- Prototype Pollution in SheetJS — GHSA-4r6h-8v6p-xvw6 (CWE-1321)
- SheetJS Regular Expression Denial of Service (ReDoS) —
  GHSA-5pgg-2g8v-p4x9 (CWE-1333)

`npm audit` riporta `fixAvailable: false` perché le versioni corrette sono
distribuite solo tramite il CDN del vendor, non sul registry npm. Non è stato
forzato un downgrade o un pacchetto alternativo in questa fase.

Per non bloccare tutte le altre modifiche, lo step CI di audit di
`programs/expense-tracker` ha `continue-on-error: true` ed è l'unica eccezione
non bloccante. I log CI mostrano comunque l'output di `npm audit`. Quando
`xlsx` verrà sostituito o aggiornato da una fonte affidabile, rimuovere
`continue-on-error` e aggiornare questo documento.

### Frontend: finding low/moderate residui

Dopo `npm audit fix` (non breaking) in `frontend/`, l'audit segnala 8 finding
(4 low, 4 moderate, 0 high, 0 critical):

- `@tailwindcss/typography` → `postcss-selector-parser` (moderate)
- `katex` / `rehype-katex` (low)
- `micromark-extension-math` / `remark-math` (low)
- `glob`, `minimatch` (moderate, transitivi di sviluppo)

La correzione proposta richiede un cambio major o un downgrade incompatibile
(ad esempio `@tailwindcss/typography@0.5.4`, `rehype-katex@1.2.0`,
`remark-math@3.0.1`) e non è stata applicata. Lo step CI usa
`--audit-level=high`, quindi questi finding non bloccano la CI; eventuali
finding high o critical nel frontend la fanno fallire.

## Comandi di verifica locali

Dalla radice del repository, con il virtualenv attivo:

```powershell
pip-audit -r backend/requirements.lock
pip-audit -r backend/requirements-audio.lock
pip-audit -r backend/requirements-dev.lock

cd frontend
npm.cmd audit --omit=dev --audit-level=high
cd ..\programs\expense-tracker
npm.cmd audit --omit=dev --audit-level=high
```

Su Linux/macOS sostituire `npm.cmd` con `npm` e usare lo slash `/` nei
percorsi.
