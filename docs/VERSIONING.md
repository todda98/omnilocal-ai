# Versioning

OmniLocal AI usa il [Semantic Versioning 2.0.0](https://semver.org/lang/it/)
(`MAJOR.MINOR.PATCH`, con eventuale prerelease `-rc.N`/`-beta.N`).
La versione di prodotto corrente è **2.8.6**; su Android è associata a
`versionCode 20`.

## Fonte unica di verità

La versione di prodotto è dichiarata una sola volta in
`backend/version.py`:

```python
PRODUCT_VERSION = "2.8.6"
```

Tutti gli altri punti la ricavano o devono restare allineati:

- `backend/main.py`: `FastAPI(..., version=PRODUCT_VERSION)`;
- `backend/config.py`: `DEFAULT_CONFIG["version"] = PRODUCT_VERSION`;
- `backend/config.example.json`: chiave `"version"` allineata;
- `frontend/package.json` e `frontend/package-lock.json` (radice e
  `packages[""].version`);
- `frontend/android/app/build.gradle`: `versionName` uguale alla versione
  prodotto e `versionCode` intero positivo, incrementato a ogni release anche
  senza cambio di versione visibile;
- `CHANGELOG.md`: sezione `## [Unreleased]` e sezioni di release ordinate per
  versione;
- tag Git di release `vX.Y.Z` (o `vX.Y.Z-rc.N`), che deve corrispondere
  esattamente a `PRODUCT_VERSION`.

La verifica automatica è in `scripts/check_versions.py` (solo libreria
standard Python):

```bash
python scripts/check_versions.py
python scripts/check_versions.py --tag v2.8.6
```

Lo script esce con codice 1 e un elenco di errori se trova un disallineamento;
viene eseguito in CI e, sui tag, dal workflow di release. In locale è
disponibile anche `make versions`.

Non sono versioni di prodotto e vanno gestite separatamente:

- versione dello schema SQLite e migrazioni applicate (`schema_migrations`,
  `backend/migrations/001_...`–`006_...`, `PRAGMA user_version`);
- versione del manifest di backup (`SUPPORTED_MANIFEST_VERSION = 1`);
- versioni interne di protocolli/moduli (es. `mesh_relay.py` FastAPI 1.0.0,
  spec estensioni 1.0.0);
- versione dell'eseguibile desktop: la build di release riceve la versione
  dal tag (`desktop/build_exe.ps1 -Version`), mentre in sviluppo il fallback è
  `0.0.0-dev` in `desktop/omnilocal_desktop.py`.

## Regole di incremento

- **MAJOR**: cambi incompatibili di API, formato di configurazione o schema DB
  che richiedono una migrazione non retrocompatibile o un intervento manuale
  dell'utente; rimozione di endpoint o campi di configurazione.
- **MINOR**: nuove funzionalità retrocompatibili, nuovi endpoint, nuove chiavi
  di configurazione con default sicuro, migrazioni DB additive.
- **PATCH**: correzioni retrocompatibili, hardening di sicurezza, aggiornamenti
  di dipendenze, documentazione e build, senza nuove funzionalità né cambi di
  contratto.
- **Prerelease** (`-rc.N`, `-beta.N`): anteprime; non sostituiscono una release
  stabile e devono comunque superare gli stessi controlli.

### Configurazione e database

- Le nuove chiavi di `DEFAULT_CONFIG` devono avere un default utilizzabile:
  `load_config()` parte dai default e applica il `config.json` salvato, quindi
  una configurazione esistente continua a funzionare senza modifiche manuali.
- Le modifiche allo schema DB devono essere additive e idempotenti tramite una
  nuova migrazione versionata in `backend/migrations/` (non modificare una
  migrazione già pubblicata). Una modifica che rompe la compatibilità richiede
  un bump **MAJOR** e una nota in `docs/MIGRATION.md`.
- Un backup creato da una versione futura (migrazioni o `user_version`
  sconosciuti) viene rifiutato dal restore.

## Processo di release

1. Sposta le voci da `## [Unreleased]` a `## [X.Y.Z] - YYYY-MM-DD` in
   `CHANGELOG.md` e lascia una nuova sezione `## [Unreleased]` (anche vuota).
2. Aggiorna `PRODUCT_VERSION` in `backend/version.py`, `frontend/package.json`,
   `frontend/package-lock.json`, `frontend/android/app/build.gradle`
   (`versionName` e `versionCode`) e `backend/config.example.json`.
3. Esegui test e `python scripts/check_versions.py --tag vX.Y.Z`.
4. Crea il commit di release, crea il tag `vX.Y.Z` sul commit e pubblicalo
   (`git push origin vX.Y.Z`). Il push del tag avvia la build release; per
   i dettagli operativi vedi [`RELEASING.md`](RELEASING.md).

I tag storici precedenti a questa policy restano validi come storia; ogni nuova
release deve rispettare il controllo versione/tag.
