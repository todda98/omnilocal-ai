# Migrazione e aggiornamento

Questa guida descrive come aggiornare un'installazione OmniLocal AI tra versioni
diverse senza perdere dati. Le migrazioni sono progettate per essere
automatiche all'avvio; fai comunque sempre un backup prima di aggiornare.

## Prima dell'aggiornamento

1. Esporta un backup da Impostazioni → Dati e permessi (oppure via API
   `GET /api/backup/export`). Il backup è uno zip con:
   - `app_data.db`: snapshot SQLite coerente;
   - `config.json`: configurazione corrente;
   - `manifest.json`: metadati, schema e voci escluse.
2. Salva lo zip fuori dalla directory dati e verifica che sia leggibile.
   Il backup **non include** media generati e allegati (`media_files`), pesi
   modelli e cache (`llm_models`), file temporanei/log/WAL/SHM (`runtime_files`):
   salva a parte ciò che ti serve e conserva la directory dati oppure il backup
   completo del filesystem.
3. Controlla lo spazio libero e la directory dati (`OMNILOCAL_DATA_DIR` o
   `database_path` in `config.json`). Il backup di sicurezza pre-ripristino
   richiede spazio sufficiente e il ripristino rifiuta lo swap se il disco è
   pieno.
4. Chiudi l'app desktop o ferma il server prima di sostituire file a mano; non
   modificare manualmente `app_data.db` mentre il server è in esecuzione.

## Migrazioni dello schema database

Le migrazioni sono nel repository e vengono applicate automaticamente
all'avvio di `init_db()` in `backend/database.py`:

1. creazione delle tabelle mancanti con `CREATE TABLE IF NOT EXISTS` e
   aggiunta best-effort delle colonne legacy con `ALTER TABLE ... ADD COLUMN`;
2. applicazione ordinata delle migrazioni modulari versionate in
   `backend/migrations/` (`001_personal_os.sql`, `002_finance_ai.sql`,
   `003_program_webapp.sql`, `004_app_states.sql`, `005_personal_training.sql`,
   `006_app_state_revision.sql`);
3. ogni migrazione viene eseguita una sola volta e registrata nella tabella
   `schema_migrations` (colonna `version`, con data di applicazione). Le
   migrazioni già presenti in `schema_migrations` non vengono rieseguite.

Le migrazioni non devono essere modificate dopo la pubblicazione: per una
nuova modifica aggiungi un file `00N_nome.sql` in `backend/migrations/` e
registralo in `MIGRATION_MODULES` in `backend/migrations/__init__.py`.

Nota operativa: se una migrazione fallisce durante l'avvio, `init_db()`
registra l'eccezione e prosegue (comportamento di default per non bloccare
l'istanza); con `strict_migrations=True` l'errore viene propagato. Controlla i
log del server dopo ogni aggiornamento. Se una migrazione fallisce, ripristina
il backup e segnala l'errore invece di forzare il database.

## Ripristino e compatibilità dei backup

- Il manifest del backup è alla versione 1. Il ripristino valida l'archivio su
  una copia temporanea **prima** di toccare il servizio live: verifica zip,
  manifest, integrità SQLite, tabelle/colonne obbligatorie, configurazione e
  schema.
- Un backup creato da una versione futura viene rifiutato con un errore
  esplicito se contiene migrazioni sconosciute a questa versione oppure se
  `PRAGMA user_version` è superiore a quanto supportato (0).
- Durante il ripristino il database esistente viene salvato con un backup di
  sicurezza `.bak-YYYYMMDD-HHMMSS` (mantiene gli ultimi 3); in caso di errore
  dopo lo swap viene eseguito il rollback al DB e alla configurazione
  precedenti.
- Modalità di ripristino: `auto` (ripristina la configurazione solo se presente
  nell'archivio), `data_only`, `data_and_config`.

## Configurazione e API

- `load_config()` carica `DEFAULT_CONFIG` e poi applica il `config.json`
  salvato: le chiavi nuove ottengono il default, mentre le chiavi sconosciute
  restano nel file senza rompere l'avvio.
- La configurazione include `api_token`; dopo un aggiornamento o un ripristino
  verifica che l'app desktop e i client usino il token corrente.
- Le API sono versionate con la versione di prodotto FastAPI e mantengono le
  route esistenti salvo bump MAJOR documentato nel changelog. Le modifiche
  additive sono introdotte in una release MINOR.
- Per modifiche allo schema DB, configurazione o API che richiedono un
  adattamento manuale, la release deve indicarlo nel `CHANGELOG.md` e in questo
  documento.

## Rollback

1. Ferma il server/app.
2. Ripristina il backup `app_data.db` e `config.json` esportati prima
   dell'aggiornamento (o uno dei `.bak-*` di sicurezza) nella directory dati.
3. Reinstalla/avvia la versione precedente dell'eseguibile o del codice.
4. Verifica l'avvio e, se il database è stato ripristinato correttamente, il
   restore rifiuterà eventuali backup di versioni più recenti: usa il backup
   creato prima dell'aggiornamento, non un backup generato dopo.

Stato nel repository: il flusso di backup/ripristino e le migrazioni 001–006
sono coperti da test automatici sul database; l'applicazione delle migrazioni
su un database di produzione con dati reali e la procedura di rollback manuale
vanno comunque provate in un ambiente di staging (`DA VERIFICARE NEL REPO`).
