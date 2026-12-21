# Ciclo di vita dei dati

OmniLocal AI è un'applicazione self-hosted: non esiste un account cloud né un
server centrale che conservi i dati dell'utente. I dati restano sulla macchina
dove gira il backend, nel browser e nei servizi esterni che l'utente sceglie
esplicitamente di collegare.

Questo documento descrive **dove finiscono i dati**, **cosa entra nei backup**,
**come si cancellano** e **cosa è cifrato**. I riferimenti al codice sono
indicativi e possono cambiare: in caso di dubbio vale il codice nel repository.

> Nota: i percorsi indicati con `DATA_DIR` sono `backend/` oppure la cartella
> impostata con `OMNILOCAL_DATA_DIR` (`backend/config.py`, variabile `DATA_DIR`).

## Posizione dei dati

| Dato | Percorso | Formato | Dati personali? | Cifrato? | Come si elimina |
| --- | --- | --- | --- | --- | --- |
| Cartella dati principale | `DATA_DIR` (`OMNILOCAL_DATA_DIR` o `backend/`) | Cartella | Sì, contiene configurazione, DB e altri file | No | Fermare il servizio e rimuovere la cartella o i file elencati sotto |
| Configurazione | `DATA_DIR/config.json` (`config.CONFIG_FILE`) | JSON | Sì: preferenze, percorsi locali, `api_token` in chiaro | No | Fermare il servizio e cancellare il file (viene rigenerato al riavvio) |
| Database principale | `DATA_DIR/app_data.db`, oppure `database_path` in `config.json` (`database.py:15`) | SQLite | Sì: conversazioni, messaggi, memorie, allegati referenziati, ecc. | No | Fermare il servizio e cancellare `app_data.db` insieme a `-wal`, `-shm` e `-journal` |
| Journal SQLite | `app_data.db-wal`, `app_data.db-shm`, `app_data.db-journal` | File SQLite | Sì, possono contenere dati recenti non ancora compattati | No | Cancellare insieme al DB, a servizio fermo; non cancellare a caldo |
| Vecchio database | `backend/unsloth_phone.db` | SQLite legacy | Sì, se presente | No | Cancellare dopo aver verificato di non volerlo migrare |
| Media e allegati | `backend/media/` e `backend/media/inputs/` (`media_engine.MEDIA_DIR`); allegati chat in `scratch/_uploads/` e `scratch/_previews/` | PNG, altri file immagine | Sì | No | Cancellare i file manualmente. L'endpoint di cancellazione galleria rimuove la riga DB ma non elimina il file su disco |
| Immagini galleria | tabella `media_gallery` in `app_data.db` | Metadati + riferimento a file | Sì | No | `DELETE /api/media/gallery/{img_id}` per la riga DB; rimuovere anche il file in `backend/media/` |
| Voci personalizzate | `DATA_DIR/custom_voices/` (`voices.json` e file `.wav`) | JSON + WAV | Sì, voce dell'utente | No | `DELETE /api/voice/custom-voices/{voice_id}` oppure cancellazione manuale |
| Estensioni | `DATA_DIR/extensions/` (`plugins/`, `rules/`, `skills/`, stato e hook) | File e JSON | Possibile (regole, prompt, plugin) | No | Cancellare i file a servizio fermo |
| Modelli LLM | `models/`, `extra_models_dirs` in config, cache Hugging Face (`HF_HOME/hub`, `~/.cache/huggingface/hub`, cartelle modelli su altri dischi) | GGUF, pesi, cache | In genere no; possono contenere tokenizer/cache | No | Cancellare i file manualmente o dalla gestione modelli; non sono nel backup |
| Memoria e vettori | Tabelle `memories`, `memory_items`, `memory_embeddings`, `memory_links`, `memory_events` in `app_data.db` | SQLite, embedding come BLOB | Sì | No | API memorie (sotto) oppure cancellazione del DB |
| Training personale | `training_data/` oppure `OMNILOCAL_TRAINING_DIR` (`features/training/service.py`) | JSONL, adapter, log | Sì: conversazioni ed esempi | No | Cancellare la cartella a servizio fermo |
| App Factory (file) | `programs/<slug>/` (`features/apps/factory.py`) | Sorgenti web dell'app | Possibile: dati scritti dall'app | No | Cancellare la cartella dell'app manualmente; non è nel backup |
| App Factory (stato) | Tabella `app_states` in `app_data.db` | JSON in SQLite | Possibile: dati utente delle app | No | Cancellazione manuale/DB; non c'è un endpoint generico di wipe in questo documento |
| Programmi/configurazione app | Tabelle `programs` e altre tabelle applicative in `app_data.db` | SQLite | Possibile | No | Rimozione dalla UI/API per i programmi non predefiniti; il resto seguendo il DB |
| Vault e segreti | `DATA_DIR/.vault.key` oppure variabile `OMNILOCAL_VAULT_KEY` | Chiave Fernet | Segreto critico, non dato personale | Chiave in chiaro sul disco (permessi 600) | Rimuovere solo accettando che i segreti cifrati nel DB diventino irrecuperabili |
| Identità mesh | `backend/mesh_node_ed25519.key` (`worker_security.py`) | Chiave privata Ed25519 | Segreto del nodo | No | Rimuovere solo dismettendo il nodo mesh |
| Ledger mesh | `backend/mesh_ledger.db` (`mesh_relay.py`) | SQLite | Possibile: metadati di relay | No | Cancellare a servizio fermo se non serve più il nodo |
| Licenza | `DATA_DIR/license.json` (`licensing.py`) | JSON | No (dati licenza) | No | Cancellare per rimuovere l'attivazione locale |
| Log | file in radice e in `backend/`, `logs/server.log`, `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` | Testo | Possibile: prompt, errori, percorsi, frammenti di richieste | No | Fermare il servizio e cancellare i file; non c'è rotazione automatica negli script ispezionati |
| Profilo browser desktop | `%LOCALAPPDATA%\OmniLocalDesktop\webview2_profile` e storage del browser | Profilo WebView2 / browser | Sì: cache, `localStorage`, cronologia locale | No | Chiudere l'app desktop e rimuovere il profilo, oppure cancellare i dati del sito dal browser |
| Preferenze frontend | `localStorage` del browser: `omnilocal_api_token`, `omnilocal_server_url`, `unsloth_server_url`, chiavi modello (`omnilocal_default_*`, `omnilocal_device_models`), `omnilocal_auto_voice`, `omnilocal_hc_autosync`, `omnilocal_theme`, `omnilocal_accent`, `omnilocal_home_appearance_v1`, `omnilocal_allow_app_factory`, `omnilocal_last_server_urls`, `omnilocal_last_lan_url`, `omnilocal-lang`, `omnilocal_apk_dismissed_mtime` | JSON/stringhe | Sì: token API e preferenze | No | Cancellare i dati del sito nel browser o rimuovere le singole chiavi |
| Backup esportati | File `.zip` scaricato dall'utente (nome `omnilocal-backup-<timestamp>.zip`) | ZIP | Sì | No | Cancellare il file zip; il server non ne conserva una copia |
| Backup di sicurezza | `<db>.bak-<timestamp>` nella cartella del DB | SQLite o copia grezza | Sì | No | Cancellare i file `.bak-*`; il server ne conserva al massimo 3 |

Nota su `media_dir`: `DEFAULT_CONFIG["media_dir"]` vale `DATA_DIR/media`, ma
`backend/media_engine.py` usa `MEDIA_DIR = backend/media` in modo hardcoded e
`/api/media/*` serve quella cartella. In questa versione la configurazione
`media_dir` non sposta i file generati: verifica il percorso effettivo prima di
fare pulizia manuale. (`DA VERIFICARE NEL REPO` per eventuali usi futuri.)

## Raccolta dei dati

Il backend salva nel database SQLite (e nei file collegati) quanto segue:

- **Conversazioni e messaggi**: titolo, modello, progetto, ruoli, contenuto,
  `reasoning_content`, `tool_events`, telemetria locale per messaggio (`telemetry`),
  `agent_meta`, `plan_steps`, date.
- **Allegati**: le immagini inviate in chat vengono salvate in `scratch/_uploads/`
  e il percorso viene inserito nel messaggio; non vengono spostate nel backup.
- **Memorie**: memorie v1 e v2, embedding, eventi, relazioni, metriche e
  riepiloghi delle conversazioni. La memoria v2 rifiuta di salvare elementi con
  sensibilità `secret` (`memory_v2.create_memory_v2`).
- **Agenti e profili**: profili persona, agenti personalizzati, esecuzioni,
  messaggi e interazioni degli agenti.
- **Integrazioni**: account email, server MCP, client/account Google, preferenze
  e configurazione provider; le credenziali sono cifrate tramite il vault.
- **App e programmi**: stato delle app in `app_states`, programmi configurati,
  metadati delle app in `programs/`.
- **Statistiche**: campioni di risorse (`resource_samples`), conservati per 30
  giorni dal collector.
- **Training**: dataset, adapter e log in `training_data/` (locale, non backuppato).
- **Preferenze UI**: salvate nel browser (`localStorage`), non nel DB, salvo le
  preferenze inviate alle API di configurazione.

Ispezione del repository: non sono stati trovati SDK di analytics o telemetria
di terze parti (PostHog, Sentry, Google Analytics, Umami, Matomo, ecc. non
compaiono in backend/frontend). Le occorrenze di “telemetria” sono dati locali
per messaggio o statistiche interne. **DA VERIFICARE NEL REPO** per eventuali
integrazioni aggiunte in futuro o script esterni non versionati.

## Retention

- Di default **non c'è una pulizia automatica** di conversazioni, memorie, media,
  allegati, app, modelli o log.
- Eccezione verificata: `features/stats/collector.py` elimina i campioni
  `resource_samples` più vecchi di 30 giorni (`RETENTION_DAYS = 30`).
- I backup di sicurezza pre-ripristino sono ruotati: restano i 3 più recenti
  (`KEEP_BACKUPS = 3` in `routers/backup.py`).
- I backup esportati e i file `.zip` scaricati restano finché l'utente non li
  elimina; il server non cancella i backup già scaricati.
- I log sono in append; negli script di avvio ispezionati non è presente una
  rotazione automatica.
- **DA VERIFICARE NEL REPO**: eventuali job esterni (watchdog, script utente,
  pianificazioni) che rimuovono file o directory.

### Come cancellare

Fermare prima il backend (e il watchdog/supervisor, se attivi), poi usare le API
o rimuovere i file.

| Cosa | Procedura |
| --- | --- |
| Conversazione | `DELETE /api/conversations/{conv_id}`: elimina messaggi e conversazione dal DB. Gli allegati già salvati in `scratch/` restano e vanno rimossi a mano |
| Singolo messaggio | `DELETE /api/conversations/{conv_id}/messages/{msg_id}` |
| Memoria | `DELETE /api/memories/{memory_id}` oppure `DELETE /api/memories` (con eventuali filtri `scope`/`project_id`) |
| Memoria v2/persona | `DELETE /api/personas/{persona_id}/memories/{memory_id}` oppure rimozione via DB/API memorie |
| Immagine | `DELETE /api/media/gallery/{img_id}` per il record; cancellare a mano il file in `backend/media/` |
| Voce personalizzata | `DELETE /api/voice/custom-voices/{voice_id}` (rimuove record e WAV) |
| App/Programma | Rimuovere il programma dalla UI/API e cancellare manualmente `programs/<slug>/`; lo stato in `app_states` va rimosso dal DB se necessario |
| Modelli | Cancellare i file nelle cartelle modelli o dalla gestione modelli |
| Backup | Cancellare il file `.zip` scaricato e gli eventuali `<db>.bak-*` non più necessari |
| Token/preferenze browser | Cancellare i dati del sito o le chiavi `localStorage`; il token server si cambia/rigenera in configurazione |

Nessuna “cancellazione remota” è possibile: non esiste un account cloud né un
meccanismo di wipe a distanza. Se il server è esposto in rete, proteggi l'accesso
e revoca il token cambiandolo in `config.json` o tramite `OMNILOCAL_API_TOKEN`.

## Backup ed export

### Backup completo (`/api/backup/export`)

- `GET /api/backup/export` (autenticato) genera al volo in memoria uno ZIP chiamato
  `omnilocal-backup-<timestamp>.zip`.
- Contenuto: `app_data.db` (snapshot coerente via `sqlite3_backup`), `config.json`
  se esiste, `manifest.json`.
- **Esclusioni dichiarate** in `BACKUP_EXCLUDED_ITEMS`
  (`backend/routers/backup.py:55-58`):
  - `media_files` (immagini, audio, file Studio generati e allegati);
  - `llm_models` (pesi GGUF e cache modelli/embedding);
  - `runtime_files` (file temporanei, log, cache e journal WAL/SHM).
- Non sono inclusi neppure `programs/`, `training_data/`, `custom_voices/`,
  `extensions/`, `scratch/`, `mesh_ledger.db` e `.vault.key`, perché lo ZIP
  contiene solo DB, config e manifest. Se serve una copia completa, fermare il
  servizio e copiare anche queste cartelle.
- Attenzione: `config.json` nel backup contiene `api_token` in chiaro e i segreti
  del vault non sono esportati. Su una macchina diversa servono il DB **e** la
  stessa chiave vault (`.vault.key` o `OMNILOCAL_VAULT_KEY`) per decifrare le
  credenziali salvate.
- Limiti: ZIP fino a 300 MB, contenuto decompresso fino a 600 MB
  (`MAX_ZIP_BYTES`, `MAX_UNCOMPRESSED_BYTES`). Disco pieno → `507`, DB occupato
  → `503`/`409`, archivio corrotto o non valido → `400`.

### Ripristino (`/api/backup/restore`)

- `POST /api/backup/restore` con il corpo ZIP grezzo (`Content-Type: application/zip`)
  e query `mode=auto|data_only|data_and_config`.
- `auto` ripristina anche `config.json` se presente; `data_only` mantiene la
  configurazione attuale; `data_and_config` richiede `config.json` nell'archivio.
- Prima dello scambio il server entra in manutenzione, chiude le connessioni,
  verifica integrità/schema del DB e crea un backup di sicurezza
  `<db>.bak-<timestamp>` nella cartella del DB. In caso di errore tenta il
  rollback. I `.bak` più vecchi oltre i 3 vengono eliminati.
- Se viene ripristinata la configurazione con un `api_token` diverso, la risposta
  avvisa che il token nelle impostazioni potrebbe dover essere aggiornato.
- Il ripristino non contiene media, modelli, log o `.vault.key`: vanno copiati
  separatamente.

### Export/import memorie (`/api/memories/v2/*`)

- `POST /api/memories/v2/export` con `{"passphrase": "..."}` restituisce un
  payload cifrato (`OMNIV2ENC1:...`, AES-GCM + PBKDF2-SHA256); senza passphrase
  restituisce JSON in chiaro.
- L'export contiene solo le tabelle della memoria v2 (`memory_items`,
  `memory_embeddings`, `memory_events`), non `settings`, credentiali o altri dati
  del DB. Le memorie con sensibilità `secret` non possono essere create.
- `POST /api/memories/v2/import` accetta `mode` (`merge` o `replace`),
  `passphrase` se cifrato e `data`. Usare `replace` cancella le memorie presenti
  prima di importare: è un'operazione distruttiva.
- Un export in chiaro contiene testo delle memorie e può includere dati personali:
  conservarlo come un file sensibile e preferire la passphrase.

## Cifratura

- **Cifrato applicativamente** (vault Fernet, prefisso `enc:v1:`):
  `api_key` e `strata_api_key` nelle impostazioni; password degli account email;
  segreti/token OAuth Google; `env` e header dei server MCP. Vedi
  `backend/secrets_vault.py` e `database.py` (`_SENSITIVE_SETTING_KEYS`).
- **Chiave del vault**: `DATA_DIR/.vault.key` oppure variabile
  `OMNILOCAL_VAULT_KEY`. La chiave su disco viene creata con permessi `0o600`
  (su Windows i permessi POSIX sono solo indicativi: usa le ACL NTFS).
- **Se perdi la chiave**: `decrypt_secret` restituisce stringa vuota; i segreti
  cifrati non sono più leggibili e vanno reinseriti. Senza `.vault.key` un backup
  ripristinato su un'altra macchina non può decifrare le credenziali.
- **Non cifrati a livello applicativo**: `config.json` (incluso `api_token` in
  chiaro), DB SQLite, WAL/SHM, media, allegati, screenshot, log, dataset di
  training, `programs/`, backup ZIP e profilo browser.
- **Permessi consigliati**: cartella dati e file `.vault.key` accessibili solo
  all'utente che esegue il backend (ACL NTFS sul solo account, oppure `chmod 600`
  sulla chiave e `chmod 700` sulla cartella dati su sistemi POSIX). Per i backup
  e i dischi portatili valutare la cifratura del disco (BitLocker/LUKS) e non
  condividerli su servizi cloud senza cifratura.
- `/api/system/config` maschera il token come `***`; `/api/local-token` è
  disponibile solo da loopback (`routers/system.py`).

## Trasferimento verso l'esterno

- **LLM esterni/provider API** (OpenAI-compatible, OpenRouter, Strata, ecc.): se
  configurati, il prompt, il contesto e gli eventuali allegati vengono inviati al
  provider. Con modello locale `llama-server` i dati restano in locale.
  `local_only` è un lock applicativo, non un firewall.
- **Ricerca web**: le query vengono inviate al servizio di ricerca configurato;
  verifica il provider attivo e le sue policy.
- **MCP, email, Google, TTS Edge, CLI**: possono contattare servizi esterni o
  eseguire processi locali; vedi `docs/MCP.md` e `docs/APP_FACTORY_SECURITY.md`.
- **Tailscale**: usato per l'accesso remoto; il traffico è instradato dalla rete
  Tailscale. Il backend non cifra ulteriormente i dati a livello applicativo.
- **Download di modelli/runtime e aggiornamenti**: usano la rete anche con
  `local_only` attivo.

Dettagli e limiti noti: [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md) e
[`SECURITY_MODEL.md`](SECURITY_MODEL.md).

## Cancellazione manuale completa

Procedura indicativa su Windows. **Fermare prima backend, watchdog/supervisor e
app desktop** e fare un backup se necessario. I comandi sono distruttivi.

```powershell
# Imposta la cartella dati: se usi OMNILOCAL_DATA_DIR, valorizza $data con quel percorso.
$data = "$PWD\backend"   # esempio: porta lo script nella radice del repo

# Backup facoltativo della cartella dati (a servizio fermo)
Copy-Item -Recurse -Force $data "$data-backup-prima-di-cancellare"

# Database, configurazione, vault, voci, estensioni, licenza
Remove-Item -Force -ErrorAction SilentlyContinue `
  "$data\app_data.db", "$data\app_data.db-wal", "$data\app_data.db-shm", "$data\app_data.db-journal", `
  "$data\config.json", "$data\.vault.key", "$data\license.json", "$data\unsloth_phone.db"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue `
  "$data\custom_voices", "$data\extensions", "$data\media"

# File e cartelle del progetto (non sono in DATA_DIR)
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue `
  ".\backend\media", ".\scratch", ".\training_data", ".\programs", ".\logs"
Remove-Item -Force -ErrorAction SilentlyContinue .\server*.log, .\watchdog.log, .\daily_publish.log, .\voice_design_test.log, .\uvicorn_debug.log
Remove-Item -Force -ErrorAction SilentlyContinue .\backend\server*.log, .\backend\server.err, .\backend\watchdog.log
```

Dopo la cancellazione:

- se il backend viene riavviato senza `config.json`, viene rigenerato un nuovo
  `api_token` (e il browser deve essere aggiornato con il nuovo token);
- rimuovi anche i backup `.zip`, i `.bak-*` e il profilo
  `%LOCALAPPDATA%\OmniLocalDesktop\webview2_profile` se vuoi eliminare ogni copia;
- svuota il cestino e, se hai copiato dati su altri dischi o cloud, elimina anche
  quelle copie.

## Log

| Posizione | Contenuto | Note |
| --- | --- | --- |
| `server.log`, `server_release.log`, `server_thinkingfix.log`, `server_loopguard.log`, `server_faseB2.log`, `daily_publish.log`, `voice_design_test.log`, `uvicorn_debug.log`, `watchdog.log` (radice) | Output di avvio, errori, debug, watchdog | File di testo in append; nessuna rotazione automatica trovata negli script ispezionati |
| `backend/server.log`, `backend/server.err`, `backend/watchdog.log`, altri `backend/server*.log` | Output di uvicorn/server e watchdog | Possibili frammenti di richieste, prompt o errori; controllare prima di condividere |
| `logs/server.log` | Ulteriore log applicativo | Verificare quale processo lo scrive prima di rimuoverlo |
| `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` | stdout/stderr del backend avviato dall'app desktop | Aperto in append da `desktop/omnilocal_desktop.py`; nessuna rotazione nel codice ispezionato. **DA VERIFICARE NEL REPO** per il contenuto esatto e la rotazione |
| Log di uvicorn | Output/stderr e eventuale access log | **DA VERIFICARE NEL REPO**: la configurazione effettiva dipende da come viene avviato `uvicorn` e dal livello di log |

I log possono contenere dati personali (prompt, risposte, percorsi, nomi di
allegati) e non sono cifrati. Il codice non deve stampare il token API, ma non
condividere log non ripuliti senza averli controllati. Elimina i log solo a
servizio fermo: su Windows un file aperto da un processo in esecuzione non può
essere rimosso.

Per ruotare i log manualmente (a servizio fermo, esempio PowerShell):

```powershell
Rename-Item .\server.log "server-$(Get-Date -Format yyyyMMdd-HHmmss).log"
Rename-Item .\backend\server.log "server-$(Get-Date -Format yyyyMMdd-HHmmss).log"
```

**DA VERIFICARE NEL REPO**: non è presente in questo repository un sistema di
rotazione centralizzato per i log di uvicorn e per `backend_desktop.log`; se
questi file crescono troppo, ferma il servizio e archiviali/eliminali a mano.
