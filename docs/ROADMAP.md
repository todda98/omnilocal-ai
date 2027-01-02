# Roadmap

Priorità pubbliche del progetto, ordinate in `Now`, `Next` e `Later`. Non ci
sono date promesse: il progetto è mantenuto in modo best-effort e le voci
possono spostarsi o chiudersi in base a contributi, hardware disponibile e
credenziali di release. Lo stato qui riportato è allineato alla tabella di
[`FEATURES.md`](FEATURES.md); se cambia lo stato di una funzione, vanno
aggiornati entrambi i documenti.

Legenda dello stato: **Aperto**, **In corso**, **Parziale** (esiste una base o
una mitigazione, manca la chiusura), **Completato** (implementato e coperto da
test automatici in questo repository), **Bloccato da credenziale** (serve un
certificato, un segreto o un accesso esterno; il codice può essere pronto ma
la firma reale va verificata nel repository). Quando un dato non è verificabile
in locale viene marcato `DA VERIFICARE NEL REPO`.

## Now

### 1. App Factory: origine separata e isolamento delle micro-app

- **Problema:** le app generate e quelle interne giravano same-origin rispetto
  alla UI con accesso a `localStorage` e al token API principale.
- **Stato:** **Completato** (per le app generate da App Factory). Le app
  generate ora girano in un iframe con origine opaca (`sandbox="allow-scripts
  allow-forms allow-downloads"`, senza `allow-same-origin` e senza token nel
  frammento URL), header HTTP `FACTORY_SANDBOX_HTML_CSP` (`sandbox ...;
  connect-src 'none'; frame-ancestors 'self'`), e comunicano il proprio stato
  esclusivamente attraverso il bridge `postMessage` (`omniko-app-bridge`,
  `AppFactoryFrame.tsx` + `appFactorySandbox.ts`) con scope stretto su
  `/api/apps/<slug>/state`. Le app first-party bundled (`expense-tracker`,
  `allenamento-pro`) restano same-origin. Coperto da
  `backend/tests/security/test_app_factory_isolation.py` e
  `frontend/tests/appFactorySandbox.test.ts`. Vedi
  [`APP_FACTORY_SECURITY.md`](APP_FACTORY_SECURITY.md).
- **Issue:** —.

### 2. Firma degli artefatti di release (APK Android e desktop Windows)

- **Problema:** l'APK debug non è una release stabile e gli artefatti firmati
  richiedono keystore/certificato esterni al repository.
- **Stato:** **Android Completato / Windows Bloccato da certificato commerciale**.
  - **Android:** keystore release RSA-4096 permanente creato fuori dal repo,
    secret GitHub configurati su `todda98/omniko` (`ANDROID_KEYSTORE_BASE64`,
    `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`),
    R8/ProGuard (`minifyEnabled true`, `shrinkResources true`) attivo e APK
    firmato verificato con `apksigner verify`.
  - **Windows:** il workflow di firma (`WINDOWS_CERT_PFX`,
    `WINDOWS_CERT_PASSWORD`) è pronto, ma la firma pubblica Authenticode
    richiede un certificato CA commerciale (OV/EV) o pubblicazione MSIX su
    Microsoft Store.
- **Guide:** [`ANDROID_BUILD.md`](ANDROID_BUILD.md), [`DESKTOP.md`](DESKTOP.md) e
  [`RELEASING.md`](RELEASING.md).
- **Issue:** —.

### 3. Updater desktop e policy di aggiornamento

- **Problema:** l'aggiornamento del desktop deve essere verificabile e non può
  sovrascrivere dati locali, configurazione o fiducia dell'utente.
- **Stato:** **Completato** (codice e test di sicurezza). `pro_launcher.py`
  implementa opt-out (`OMNILOCAL_DISABLE_AUTO_UPDATE` /
  `OMNIKO_DISABLE_AUTO_UPDATE`), validazione anti zip-slip con
  `Path.relative_to`, guardia sui dati utente (`data/`, `*.db`, `license.json`,
  `config.json`), backup atomico e rollback automatico in caso di errore di
  estrazione. `build_inno_patch.py` esclude gli APK duplicati (~140 MB in meno
  sulle patch delta). Coperto da `backend/tests/security/test_desktop_updater.py`.
- **Issue:** —.

### 4. Copertura `local_only` per i canali residui

- **Problema:** il gateway OpenAI-compatible, l'estrazione memorie e alcuni
  chiamanti TTS potevano contattare servizi esterni anche con `local_only`
  attivo.
- **Stato:** **Completato**. Chiusi tutti i canali applicativi residui:
  - `/v1/models` e `/v1/chat/completions` (`backend/routers/openai_gateway.py`)
    applicano `enforce_local_only_target` (header `X-Omniko-Local-Only`,
    impostazione globale o profilo adattivo attivo) e rispondono `403
    local_only_blocked` senza chiamate di rete.
  - `/api/voice/tts` (`backend/routers/voice.py`) e `ttsPlayer.ts` /
    `useChat.ts` / `useAgents.ts` / `AgentsView.tsx` applicano `local_only`
    anche lato server e disabilitano il fallback Edge cloud.
  - `memory_manager.extract_and_store_memories_async` e `routers/chat.py`
    bloccano gli URL esterni quando `local_only=True`.
  - `Omniko Relay` blocca l'avvio con HTTP 403 quando `local_only` è attivo.
  - Verificato con fake di rete in `backend/tests/test_privacy_enforcement.py`.
  Vedi [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- **Issue:** —.

## Next

### 5. Migliore esperienza di primo avvio per modelli locali e motori vocali

- **Problema:** un nuovo utente deve capire quale runtime/modello manca, come
  scaricarlo e perché una voce o un'immagine non è disponibile.
- **Stato:** **Completato** (diagnostica backend + UI guidata). Aggiunto
  `GET /api/system/onboarding-check` (`backend/routers/system.py`) che verifica
  GPU/VRAM, spazio disco libero, `llama-server` + modelli GGUF rilevati, TTS
  locali (`Piper`/`Qwen3`/`LuxTTS`), media engine e token API, mostrato in
  tempo reale nello Step 2 di `SmartSetupWizard.tsx` con suggerimenti EN/IT.
  Coperto da `backend/tests/test_onboarding_and_guards.py`.
- **Issue:** —.

### 6. Test end-to-end, di sicurezza e copertura delle funzioni sperimentali

- **Problema:** servivano coperture automatiche per isolamento App Factory,
  hardening licenze, updater desktop, onboarding e guardie API distruttive.
- **Stato:** **Completato** (suite automatica estesa). Aggiunti
  `test_licensing_hardening.py`, `test_desktop_updater.py`,
  `test_app_factory_isolation.py`, `test_onboarding_and_guards.py`,
  `test_omniko_relay.py`, `frontend/tests/appFactorySandbox.test.ts` e test di
  recovery WebGPU in `frontend/tests/webllmStream.test.ts`.
- **Issue:** —.

### 7. Stabilizzare Live Voice, WebGPU e PC control

- **Problema:** Live Voice, WebGPU on-device e controllo PC potevano restare
  bloccati su errori GPU/rete o stalli STT/LLM.
- **Stato:** **Parziale / Migliorato** (guardie automatiche aggiunte; verifica
  hardware reale su dispositivo resta manuale). Aggiunto watchdog di recovery
  per `transcribing`/`thinking` e timeout `AbortController` su STT in
  `useVoiceLiveSession.ts`, rilevamento `device lost`/OOM con reset automatico
  del motore in `webllmStream.ts`/`webllm.ts`, e verifica automatica di
  approvazione/blocco `local_only` per `computer_control`.
- **Issue:** —.

### 8. Release Windows/Android più riproducibili e verificate

- **Problema:** build locali, installer, Docker e release possono divergere per
  dipendenze, lockfile, action o runtime.
- **Stato:** **Parziale**. Sistemato `.github/workflows/release.yml` (guardia
  su `programs/expense-tracker`), introdotto `-CompileNativePro` (Nuitka `.pyd`)
  e deduplicazione APK in `build_pro_release.ps1`, e aggiunti gate CI UTF-8 e
  licenze AGPL. Dry-run su VM Windows pulita senza WebView2 e firma con secret
  reali restano `DA VERIFICARE NEL REPO`.
- **Issue:** —.

### 9. Omniko Relay gestito (URL fisso fuori casa senza Tailscale — Pro)

- **Problema:** Cloudflare Quick Tunnel cambia URL al riavvio del PC.
- **Stato:** **Completato e LIVE** (`https://relay.omniko.space`). Implementati e
  verificati end-to-end su Cloudflare:
  - `omnilocal_pro/relay_worker/` deployato live su `relay.omniko.space`
    (Cloudflare Worker + Durable Object `RelayRoom`, zero salvataggio
    prompt/payload, streaming HTTP/SSE, revoca immediata).
  - `omnilocal_pro/backend/relay_client.py` (client WSS reverse-tunnel con
    URL fisso `https://relay.omniko.space/r/<id>`, blocco `local_only`, token
    API obbligatorio, protezione anti-SSRF loopback-only, rotazione credenziali).
  - Endpoint `/api/system/relay/{status,start,stop,revoke}` + pannello UI
    integrato in `RemoteTunnelCard.tsx` con QR pairing e revoca 1-click.
  - Coperto da `backend/tests/test_omniko_relay.py` + smoke test live WSS/HTTPS/revoke.
- **Issue:** —.

### 10. Redesign Media Studio (esperienza "New Chat per immagini")

- **Problema:** l'interfaccia precedente di **Studio** mostrava troppi modelli
  e controlli insieme, risultando dispersiva.
- **Stato:** Completato (UI, state helper e test unitari in `frontend/`).
- **Implementazione raggiunta:**
  - Apertura diretta sul **composer immagini** stile *New Chat* in
    `frontend/src/views/MediaStudioView.tsx`.
  - **Tendina unica (`<select id="media-model-select">`)** per scegliere il
    modello con sincronizzazione automatica di step, guidance e backend
    (`Local GPU` / `Colab GPU`).
  - **Galleria rapida** (`getQuickGalleryItems(gallery, 5)` in
    `frontend/src/lib/mediaStudioState.ts`) con le ultime 4–5 immagini
    generate subito sotto il composer e modale completa per ricerca/confronto.
  - Controlli avanzati (aspect ratio, steps, CFG, seed, LoRA, inpainting)
    compressi e collassati di default; copertura bilingue EN default + IT.
- **Issue:** —.

### 11. Assistente Personale adattivo (`Motore Ibrido`, `Profilo Polimorfico`, `Morning Briefing`, `Calendario`, `Guardaroba` & `Daily Journal`)

- **Problema:** il geofencing grezzo ("entra/esci da una zona") non chiariva
  all'utente il valore reale di un assistente personale locale capace di
  adattarsi a qualsiasi identità e collegare i domini quotidiani.
- **Stato:** Completato nel Core Open-Source (`omnilocal.ai`, AGPL-3.0,
  verificato anche con `OMNILOCAL_DISABLE_PRO=1`) con integrazioni opzionali
  verso `omnilocal_pro/`. Architettura completa in
  [`HYBRID_ENGINE_ARCHITECTURE.md`](HYBRID_ENGINE_ARCHITECTURE.md).
- **Implementazione raggiunta:**
  - **Motore decisionale ibrido Algoritmo vs AI (`backend/hybrid_engine/`):**
    pipeline deterministiche/statistiche/a grafo `< 50 ms` con `DecisionTrace`
    spiegabile (`Energy & Cognitive Budgeter`, `Preparation Cascades 72h`,
    `Craft & Passion Cadence Tracker`, `Gift-Memory Linker`) + orchestrazione
    AI locale opzionale e fallback deterministici offline/`local_only`.
  - **Profilo Adattivo Polimorfico (`backend/features/profile/`, `ProfileStudioView.tsx`, `useAdaptiveProfile.ts`):**
    6 archetipi iniziali (`athlete`, `musician`, `entrepreneur`, `student`,
    `creative`, `balanced`) più combinazioni multi-ruolo arbitrarie, evoluzione
    pesi EMA (`alpha = 0.15`, log in `profile_signal_history`) e
    `AdaptiveUiManifest` che adatta dashboard, app, briefing e terminologia.
  - **Morning Voice & Text Briefing (`backend/features/briefing/`, `BriefingBanner.tsx`):**
    check idempotente al risveglio/primo sblocco (`wake-check`), TTS locale con
    fallback `local_only` (`piper` → `qwen3` → `luxtts`) e notifiche OS
    (Windows tray `DesktopJsApi.notify` e Android Capacitor).
  - **Calendario & Occasioni (`backend/features/calendar/`, `CalendarView.tsx`):**
    agenda locale, import/export RFC-5545 `.ics`, ricorrenze limitate,
    compleanni/ricorrenze con lookahead circolare `MM-DD`, proposte regalo
    dalla memoria locale e sync opzionale Google Calendar (Pro, bloccato con
    `local_only`).
  - **Guardaroba Intelligente (`backend/features/wardrobe/`, `WardrobeView.tsx`):**
    inventario capi con import foto/tag a conferma esplicita, wear tracking e
    matching outfit deterministico su meteo (`weather_cache`), agenda e profilo.
  - **Daily Journal & Segnali indiretti (`backend/features/journal/`, `JournalView.tsx`):**
    sintesi giornaliera modificabile/eliminabile basata su segnali passivi
    non-GPS (sonno, passi, workout, agenda, interazioni locali) collegata a
    `scheduled_blueprints.py`, `agent_scheduler.py` e `device_bridge.py` (Pro).
- **Issue:** —.

## Later

### 12. Inventario licenze di terze parti e compliance AGPL

- **Problema:** la licenza del progetto è AGPL-3.0 e richiede un inventario
  automatico delle licenze verificato in CI.
- **Stato:** **Completato**. Aggiunto `scripts/generate_license_inventory.py`
  che genera [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) dai lockfile
  Core (`requirements.lock`, `requirements-audio.lock`, `package-lock.json`) e
  verifica in CI (`--check`) l'assenza di dipendenze incompatibili con AGPL-3.0.
- **Issue:** —.

### 13. Pulizia dei caratteri non UTF-8 residui e uniformità documentale

- **Problema:** esistevano caratteri mojibake storici in `CHANGELOG.md` senza
  controllo automatico in CI.
- **Stato:** **Completato**. Riparate tutte le 74 righe mojibake storiche in
  `CHANGELOG.md` e aggiunto `scripts/check_utf8.py` nel workflow CI (verifica
  UTF-8 rigoroso, zero BOM non voluti e zero mojibake su tutti i file tracciati).
- **Issue:** —.

### 14. Manutenzione continuativa della roadmap e delle matrici

- **Problema:** una roadmap senza manutenzione si scollega dalle funzionalità e
  dai test reali.
- **Stato:** **In corso / Allineato**. `ROADMAP.md`, `FEATURES.md`,
  `APP_FACTORY_SECURITY.md`, `PRIVACY_ENFORCEMENT.md` e `THIRD_PARTY_LICENSES.md`
  sono stati riallineati al codice e ai test correnti.
- **Issue:** —.

Le funzioni presenti, il loro stato e i test associati sono in
[`FEATURES.md`](FEATURES.md).
