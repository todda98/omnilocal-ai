# Changelog

Tutte le modifiche degne di nota a questo progetto sono documentate in questo file.
Il formato è basato su [Keep a Changelog](https://keepachangelog.com/it/1.0.0/) e il progetto segue [Semantic Versioning](https://semver.org/).

---

## [Unreleased]

## [3.2.0] - 2027-01-02
### Added
- **Omniko Relay (Pro — Live Fixed HTTPS URL without VPN):** Deployed Cloudflare Worker + Durable Object (`omnilocal_pro/relay_worker/`, live at `https://relay.omniko.space`), Pro reverse-tunnel client (`omnilocal_pro/backend/relay_client.py`), `/api/system/relay/{status,start,stop,revoke}` endpoints, and integrated QR + 1-click revoke controls in `RemoteTunnelCard.tsx`. Zero prompt storage on the relay and hard HTTP 403 block under Privacy Lock (`local_only`).
- **App Factory Opaque-Origin Sandbox Isolation (`AppFactoryFrame.tsx`, `appFactorySandbox.ts`, `backend/main.py`, `factory.py`):** Generated App Factory apps now run without `allow-same-origin` or master API token exposure (`FACTORY_SANDBOX_HTML_CSP` with `connect-src 'none'`), syncing state strictly via a slug-scoped `postMessage` bridge (`omniko-app-bridge`).
- **My Space Proposal B+ (`ProfileStudioView.tsx`, `mySpaceCockpit.ts`):** Added interactive **7-Day Rhythm & Load** SVG chart backed by `GET /api/journal/overview?days=7` with selectable daily readiness, load, focus, and sleep readouts.
- **First-Run Onboarding Diagnostics (`GET /api/system/onboarding-check`, `SmartSetupWizard.tsx`):** Fast hardware/runtime preflight checking GPU/VRAM, free disk space, `llama-server` + discovered GGUFs, local TTS engines, media engine, and API token status.
- **AGPL-3.0 Third-Party License Inventory & UTF-8 Hygiene CI Gates:** Added `scripts/generate_license_inventory.py` (`docs/THIRD_PARTY_LICENSES.md`) and `scripts/check_utf8.py` into `.github/workflows/ci.yml`.

### Security & Hardening
- **Licensing & Binary Hardening (`backend/licensing.py`, `backend/pro_bridge.py`, `build_pro_release.ps1`):** Closed frozen `OMNILOCAL_LICENSE_MODE=dev` and `OMNILOCAL_LICENSE_PUBKEY` overrides via build-stamped `_PRO_BUILD_STRICT = True`, added optional Nuitka `-CompileNativePro` `.pyd` compilation, and deduplicated bundled Android APKs.
- **Android Signed Release + R8/ProGuard (`frontend/android/app/build.gradle`, `proguard-rules.pro`):** Enabled `minifyEnabled true` and `shrinkResources true` with complete Capacitor/HealthConnect/LiteRT keep rules and configured permanent GitHub Actions release signing (`ANDROID_KEYSTORE_*`).
- **Residual `local_only` Privacy Lock Gaps Closed:** Enforced `local_only` across `/v1/*` OpenAI gateway (`403 local_only_blocked`), server-side `/api/voice/tts` + frontend TTS callers, background memory extraction, and Omniko Relay.
- **Atomic Desktop Updater & Smaller Delta Patches (`pro_launcher.py`, `build_inno_patch.py`):** Added `OMNIKO_DISABLE_AUTO_UPDATE` opt-out, strict zip-slip checks, protected user-data guards, automatic backup/rollback on failure, and ~140 MB smaller delta patches by excluding duplicated APKs by default.

### Fixed
- **Live Voice & WebGPU Resilience (`useVoiceLiveSession.ts`, `webllmStream.ts`, `webllm.ts`):** Added STT `AbortController` timeout + turn-stall watchdog recovery in Live Voice and automatic engine reset on WebGPU `device lost` / OOM faults.
- **Historical Mojibake Cleanup & CI Stability:** Repaired 74 historical mojibake lines in `CHANGELOG.md`, fixed `.github/workflows/release.yml` path guard, and made chat SSE/safety/packaging tests hermetic.

## [3.1.1] - 2027-01-02
### Added
- **My Space Redesign — Personal Command Cockpit (`ProfileStudioView.tsx`, `MySpaceCustomizeDrawer.tsx`, `WhyTipModal.tsx`, `mySpaceCockpit.ts`):** Unified 2-column today-first cockpit replacing the old 3-tab layout on entry with Hero Command Strip + Morning Briefing audio bar, Today's Plan paired with 1-click **Wear Today** outfit acceptance, interactive persisted **Next 72 Hours: Action Checklist**, inline **Quick Capture to Journal**, **Today's Energy & Focus** SVG rings, **Weekly Habits & Goals** with persistent **+1** SQLite session logging, **Birthdays & Gift Ideas** with 1-click **Suggest more ideas**, slide-over **Customize Space & Privacy** drawer, and plain-language **"Why this tip?"** explanations in EN & IT.
- **Per-Role Persistent Habit Logging (`backend/features/journal/signals.py`, `backend/hybrid_engine/deterministic.py`, `backend/hybrid_engine/router.py`):** Explicit `habit_sessions[role_id]` tracking stored in daily SQLite snapshots with strict role and owner isolation.
- **Unified Local Notifications Feed & Android Background Poll:** `/api/notifications/feed` aggregating Calendar, Pantry, Health check-ins, Team & Agents plus high-importance Android channel and 15-minute WorkManager background polling.

### Fixed
- **Journal Back Navigation (`tabHistory.ts`, `backNavigation.ts`, `HeaderBar.tsx`, `App.tsx`):** Opening Journal from My Space and pressing Back (top arrow, browser Back, or Android gesture) returns directly to My Space without double-back or navigation loops.
- **Morning Briefing TTS Speech Formatting (`backend/features/briefing/speech_formatter.py`, `ttsPlayer.ts`, `BriefingBanner.tsx`):** Strips markdown punctuation, tables, enum underscores, and separators before TTS playback in EN and IT for natural spoken delivery.
- **Complete EN/IT Audit & Terminology Cleanup:** Retired engineering jargon (`Preparation Cascades`, `Serendipity Gift-Memory Linker`, `Energy Envelope`, `Hybrid Engine Explainability`) across My Space, BriefingBanner, and insight cards.

## [3.1.0] - 2027-01-01
### Added
- **Hybrid Decision Engine (Algorithm vs AI) & Polymorphic Adaptive Profile (`backend/hybrid_engine/`, `backend/features/profile/`, `ProfileStudioView.tsx`):** `< 50 ms` zero-token deterministic/statistical/graph core with explainable `DecisionTrace`, 6 profile presets (`athlete`, `musician`, `entrepreneur`, `student`, `creative`, `balanced`) + custom multi-role combinations, EMA passive weight evolution, and bounded local LLM synthesis with offline/`local_only` deterministic fallbacks.
- **Calendar & Occasions (`backend/features/calendar/`, `CalendarView.tsx`):** Local agenda, RFC-5545 `.ics` import/export, recurring `MM-DD` birthdays/anniversaries, and Serendipity Gift-Memory Linker.
- **Smart Wardrobe (`backend/features/wardrobe/`, `WardrobeView.tsx`):** Evolution of Pantry with photo capture draft confirmation (`/import/photo` → `/import/confirm`) and weather/agenda-aware outfit suggestions.
- **Daily Journal & Indirect Signals (`backend/features/journal/`, `JournalView.tsx`):** Editable/deletable local daily journal synthesized from passive indirect signals (sleep, steps, workouts, calendar load, app cadence) instead of raw GPS geofencing.
- **Morning Voice & Text Briefing (`backend/features/briefing/`, `BriefingBanner.tsx`):** Idempotent `wake-check`, profile-adapted tone, local TTS playback, and native Windows + Android OS notifications.
- **4 Distinctive Adaptive Insights (`AdaptiveInsightCards.tsx`):** Energy & Cognitive Budgeter, 72h Preparation Cascades, Passive-Signal Craft Cadence Tracker, and Serendipity Gift-Memory Linker.
- **Media Studio Redesign (`MediaStudioView.tsx`):** Direct "New Chat"-style image composer, unified `#media-model-select` dropdown, 4–5 image Quick Gallery directly under the composer, and collapsible advanced controls.
- **Scheduled Jobs (16 Hermes Blueprints) & Messaging Gateway (`scheduled_blueprints.py`, `messaging_gateway.py`, `ScheduledJobsPanel.tsx`, `MessagingChannelsPanel.tsx`):** 16 zero-cron scheduled job presets and step-by-step Messaging connectors for Telegram, Discord, WhatsApp Cloud API, Home Assistant, and generic Webhooks, plus unified Desktop/Android OS notifications (`NotificationsCard.tsx`).

## [3.0.1] - 2027-01-01
### Added
- **1-Click Cloudflare Quick Tunnel (`backend/tunnel_manager.py`, `RemoteTunnelCard.tsx`):** Temporary HTTPS remote access from **Settings → Remote & LAN** without Tailscale, VPN on the phone, or router port forwarding, with QR pairing and automatic `api_token` safety check.
- **In-App Beta License Request:** Added direct **Request Beta key** button (`https://omniko.space/#pro-beta`) inside `LicenseAccountCard.tsx`.
- **Pantry Receipt Scanning up to 100 Items & Direct Camera:** Increased `MAX_IMPORT_ITEMS` to `100` (`max_tokens=8192`), added partial-JSON recovery and duplicate summing, exempted `pantry/import/` from short fetch timeouts, and added direct **Camera (`capture="environment"`)** button.

### Fixed
- **4G / Tailscale Offline Banner Anti-Flicker:** Increased `/api/status` polling timeout from `5s` to `10s`, ignored `AbortError` caused by background resume, required 3 consecutive real failures before showing `Server not connected`, and synced `HeaderBar` status dot with `serverOnline`.
- **Repository Rename Cleanup:** Updated remaining visible links and UI strings from `todda98/omnilocal-ai` / `OmniLocal` to `todda98/omniko` / `Omniko`.

## [3.0.0] - 2026-12-31
### Added
- **Omniko Brand & Official Site (`omniko.space`):** Rebranded UI and documentation from OmniLocal AI to **Omniko — Your Personal Assistant**, preserving full backward compatibility for existing databases, settings, and offline `OMNI1.*` Ed25519 licenses.
- **Smart Setup Wizard, What's New Modal & Model Compare (Core):** Guided first-run modality profile selector with hardware-aware model recommendations, one-time visual changelog slides on version upgrades, and side-by-side multi-model comparison in chat.
- **Atmospheric Themes & Simplified Settings (Core):** Added **Cosmos** and **Linear Aurora** themes with bespoke Home artwork, personalized `display_name` greeting, and **Simple / Advanced** Settings toggle.
- **Local Accounts & Teams (`TeamView` + `teams_manager.py`, Pro):** Multi-account local profiles with optional PBKDF2 PINs, shared LAN/Tailscale team channels and project boards, and strict server-side `403` isolation blocking `@health`/`@salute` in team channels.
- **Proactive Local Agents (Pro):** Automatic local Health Check-ins (`maybe_health_checkin()`), opt-in Android geofencing (`location` scope + discrete enter/exit events, zero GPS history), and local if/then trigger rules with anti-spam cooldowns.
- **Apple Health Streaming Importer (Pro):** Streaming `export.xml` / `.zip` parser in `health_connector.py` + upload UI in `HealthView.tsx`.
- **Hardening & Packaging:** Explicit `sourcemap: false` in Vite production builds, `--onedir` launcher packaging (plus optional `-UseNuitka` native compilation), and automated offline Ed25519 Beta Key issuance via Cloudflare Workers + D1 (`licenses.omniko.space`).

## [2.12.0] - 2026-12-27
### Added
- **Streaming PDF Upload up to 250 MB / 500 Pages (Core):** Direct multipart streaming upload (`POST /api/uploads/pdf`) with chunked writes and automatic `pypdf` text extraction, eliminating WebView base64 RAM bottlenecks on mobile and desktop.
- **Model-Family Automatic Sampling Presets (Core):** `sampling_preset` (`auto`, `precise`, `balanced`, `creative`, `custom`) with per-family tuning (Qwen, DeepSeek, Gemma, Llama/Mistral, Cloud APIs) and CJK anti-drift defaults.
- **Agent Harness Upgrades (Core + Pro):** 3-level context compaction (`/compact`), persistent session `/goal`, stable KV-cache `<runtime_context>` placement, anti-loop protection with post-mutation cache invalidation, mid-turn steering & `/btw` side lane, auto-expanding chat composer, `apply_patch`, read-before-edit guards, interactive `browser_inspect`, and Vision-in-the-Loop inspection for 3D renders.
- **3D CAD, PCB, Fusion 360 MCP & 3D Print Studio (Pro — locked `🔒 PRO` in Core):**
  - Parametric B-Rep 3D modeling (`Build123d` / OpenCASCADE → `.STEP`, `.STL`, `.DXF`), interactive Canvas 3D STL viewer, 4-view orthographic PNG renderer (`cad_render_preview`), KiCad 8 schematic/PCB/BOM/ERC generator, and SPICE/analytical sizing.
  - **Autodesk Fusion 360 Bridge (`v1.3.0`) & Standard MCP Server:** local and remote LAN/Tailscale control (token-authenticated), automatic `def run(context):` invocation, reliable `.STEP` import (`importToTarget2` + `importToNewDocument` fallback), base64 remote `.STEP`/viewport transfer, embedded Fusion 360 HTML Chat Palette, and 1-click official-English installer ZIP (`Install_On_This_PC.bat`).
  - **Official Datasheet Fetcher (`cad_fetch_datasheet`), Universal 3D Slicer/Printer Bridge** (Anycubic Slicer Next, OrcaSlicer, Bambu Studio, PrusaSlicer, Cura, Moonraker/Klipper, OctoPrint, PrusaLink), **Real Open-Source FEA (`CalculiX` + `Gmsh`)**, and **Headless Blender Studio Render**.
- **5 Modular Pro Plugin & Skill Packs (`SKILL.md`):** `hardware-cad-pack`, `senior-dev-qa-pack`, `science-research-pack` (live arXiv / OpenAlex / PubMed search + open-access PDF reader), `design-brand-pack`, and `automation-workflow-pack`.

### Fixed
- **Android APK Update & Cache Reliability:** Disabled stale WebView HTTP disk cache on local Capacitor assets (`LOAD_NO_CACHE` + auto `clearCache` on APK update), added `Cache-Control: no-store` and versioned filenames (`omnilocal-ai-vX.Y.Z.apk`) on `/api/download-apk`, and fixed background reconnect (`after_seq`).
- **Workspace Preview & Routing:** Resolved short `scratch/cad_projects/...` preview paths safely inside the workspace sandbox and prevented CAD/Fusion prompts from being hijacked by cross-domain memory handoffs.

### Breaking
- **`local_only` blocca tutti i canali esterni (P0-4):** con `local_only` attivo la chat non usa più web search, server MCP, CLI agent, tool PC di rete e TTS Edge; il backend rifiuta questi canali e resta solo l'elaborazione locale. Vedi `docs/PRIVACY_ENFORCEMENT.md`.
- **CLI agent senza shell (P0-3):** gli agenti CLI vengono eseguiti con una lista di argomenti e `shell=False`, con allowlist dei comandi e ambiente ripulito dai segreti; un comando shell arbitrario viene rifiutato. Vedi `docs/SECURITY_MODEL.md`.

### Aggiunto
- **Versioning unico e migrazioni:** `backend/version.py` come fonte unica della versione di prodotto, `scripts/check_versions.py` per changelog, package frontend, Android e backend; policy SemVer in `docs/VERSIONING.md`, guida a backup/migrazioni/rollback in `docs/MIGRATION.md` e checklist di release in `docs/RELEASING.md`.
- **Release e firma:** build release desktop Windows/Linux e Android; APK release firmato solo su tag `v*` con verifica `apksigner` e `SHA256SUMS`, build desktop firmata e controllo WebView2.
- **Documentazione operativa:** guide separate per ciclo di vita dei dati, modalità di errore, testing, licenza, MCP e build Android.

### Cambiato
- **Hardening P0/P1:** chiusura dei gap di sicurezza desktop/MCP/CLI/app interne, enforcement `local_only` su tutti i canali chat, consenso e validazione stato App Factory, backup con rifiuto di manifest o schema futuri.
- **Qualità e CI:** marker pytest, coverage gate, lockfile con hash, audit dipendenze, Dependabot, action GitHub con SHA fissi e Makefile con test/audit.

## [2.7.10] - 2026-12-18
### Hardening, Architettura UI, Packaging e Contratti
- **Sicurezza, Sandbox & Packaging (`OL-01`–`OL-13`):** hardening path sandbox e limiti UTF-8 su state sync (`413 state_too_large`), packaging Docker multi-stage (`OMNILOCAL_PROFILE=full|slim`, `OMNILOCAL_DATA_DIR=/data`), guardia bundle `dist/` per `/apps/<slug>/`.
- **Navigazione unificata & Selettore contestuale (`OL-14`–`OL-15`):** gerarchia identica desktop/mobile (`Chat`, `Studio`, `Progetti`, `Agenti`, `App`), selettore modelli contestuale nel composer, stato sintetico in alto con dettaglio GPU su richiesta e supporto tasto Indietro Android.
- **Impostazioni globali vs per-chat (`OL-16`):** 6 categorie canoniche (`Connessione`, `Modelli`, `Voce`, `Dati e permessi`, `Aspetto`, `Avanzate`), ricerca con sinonimi, indicatore modifiche non salvate con `Annulla`, override isolati per conversazione senza sporcare il globale.
- **Accessibilità & Ricerca rapida `Ctrl/Cmd+K` (`OL-17`):** contrasto WCAG e supporto `prefers-reduced-motion`, cifre tabulari (`tabular-nums`) per telemetria, modale ricerca rapida unificata per destinazioni/chat/progetti (esclusi dati finanziari) con ripristino del focus.
- **Disaccoppiamento streaming SSE chat (`OL-18`):** estratti helper puri backend (`backend/services/chat_helpers.py`) e reducer puro frontend (`frontend/src/lib/chatStreamReducer.ts`) con suite di contratto SSE end-to-end.
- **Documentazione verificabile (`OL-19`):** matrice reale privacy/traffico in uscita, 3 percorsi di installazione verificati e pulizia cronologia.

## [2.6.12] - 2026-12-13
### 🧠 Memoria v2 attiva in produzione (Fasi B–G)
- **Schema v2 additivo** nel DB live con import idempotente dei ricordi v1 (Fase B); la chat usa la v2 come percorso primario con fallback v1 (`memory_v2_live`, kill-switch) ed E5 locale (`intfloat/multilingual-e5-small`, cache locale) con slot top-1 a 0,81.
- **Fase D (shadow):** reranker BGE locale che logga la decisione F2 (veto<0,1 / rescue) in thread asincrono, senza alterare le risposte (`memory_v2_rerank_shadow`).
- **Fase E:** doppia scrittura v1→v2 a ogni salvataggio (confidenza esplicito/inferito, cancellazioni rispecchiate) + API candidati/storia (`/api/memories/v2/candidates`, `/{id}/history`).
- **Fase F:** permessi di accesso in `search_memory_v2` (segreti mai, personali/sensibili mai agli agenti salvo opt-in, scope agente/progetto verificati).
- **Fase G:** export/import v2 (`POST /api/memories/v2/export|import`), anche cifrato AES-GCM a passphrase.
### 🖼️ Gateway immagini OpenAI-compatibile
- **Nuovo endpoint** `POST /v1/images/generations` (`backend/routers/openai_gateway.py`): stesso token auth di `/v1/chat/completions`, formato OpenAI (`prompt`, `model`, `size`, `n` 1–4 sequenziale, `seed`, `response_format` `b64_json` (default) o `url`), generazione sincrona con polling interno sul job locale esistente (timeout 600s, errore OpenAI `media_busy` se il motore e' occupato). `/v1/models` ora annuncia anche il modello immagine locale.
### 💬 Chat: nomi approssimativi, matematica e lettura vocale
- Ricerca: alias noti normalizzati (es. "teorema dei 3 carabinieri" → "teorema del confronto dei due carabinieri"); prompt: correzione gentile dei nomi sbagliati e ricerca con forma canonica.
- Rendering matematico KaTeX (`$$...$$`; la matematica inline con `$` e' disattivata per non confondersi con le valute) in messaggi e streaming.
- Pulsante Ascolta: timeout/retry TTS con fallback Edge, playback HTMLAudio-first, formule lette in parole italiane (convertitore LaTeX→voce) ed emoji rimosse dal testo parlato.

## [2.6.11] - 2026-12-11
### 🗣️ Barge-in automatico (Fase 3): interrompi OmniLocal parlando

#### Aggiunto
- **Interruzione vocale** (`frontend/src/hooks/useVoiceLiveSession.ts`): mentre l'assistente parla, un monitor con eco-cancellazione resta in ascolto; se rileva una voce umana per ~0,5 s continui (VAD a soglia RMS), ferma la voce, annulla il turno WebSocket e rientra subito in ascolto.
- **Pulsante di attivazione/disattivazione** nella schermata Live (icona onda sonora): se preferisci toccare solo "Interrompi", puoi spegnere l'interruzione automatica.

## [2.6.10] - 2026-12-11
### 🧠 Scelta automatica del modello Qwen-Omni in base alla VRAM

#### Aggiunto
- **Scelta automatica del modello** (`backend/qwen_omni_engine.py`): prima di caricare, il sistema misura la memoria video libera con `nvidia-smi` e sceglie da solo il più grande Qwen-Omni che ci sta (7B → 3B → nessuno). Warmup, chat HTTP e turno WebSocket usano tutti lo stesso selettore.
- **Messaggio italiano chiaro al posto del muro CUDA**: se nessun modello ci sta (es. Strata occupa ~24 GB della V100), il server risponde con una spiegazione ("liberi X GB, il 3B ne richiede ~12, chiudi Strata o usa le voci Neurali") invece dell'errore tecnico `CUDA out of memory`.
- **Fallback automatico alle voci Neurali** (`frontend/src/hooks/useVoiceLiveSession.ts`): se Qwen-Omni non sta nella GPU, l'app voce passa da sola alla pipeline senza GPU (Whisper + TTS nel cloud) e lo spiega con una nota sullo schermo.

## [2.6.9] - 2026-12-11
### ⚡ Voce: token in streaming + interruzione (Fase 2)

#### Aggiunto
- **Streaming dei token testuali da Qwen-Omni** (`backend/qwen_omni_worker.py`): durante la generazione il worker emette i token con `TextIteratorStreamer` (il Thinker usa il loop standard di `GenerationMixin`). Il motore li inoltra (`qwen_omni_engine.py`) e il router WebSocket li invia al client come `{"type":"token"}` (`backend/routers/voice.py`). Se lo streaming non è disponibile si torna alla generazione batch senza regressioni.
- **Testo visibile in diretta + parlato a frasi**: con le voci esterne (edge/qwen3/piper) l'app sintetizza e riproduce ogni frase appena è completa, mentre il modello continua a generare il resto; con le voci native (Chelsie/Ethan) arriva il wav finale come prima.
- **Interruzione (barge-in manuale)**: toccando l'orb mentre l'assistente sta "pensando", il client invia `{"type":"cancel"}`; il server scarta il turno in corso e risponde `{"type":"cancelled"}`, l'app rientra subito in ascolto.

#### Nota
- Il barge-in automatico (microfono sempre attivo mentre l'assistente parla) resta Fase 3: su Android tenere il microfono aperto durante la riproduzione aumenta eco e consumo.

## [2.6.8] - 2026-12-11
### 🎙️ Voce live su WebSocket (Fase 1)

#### Aggiunto
- **Endpoint `POST/WS /api/voice/ws`** (`backend/routers/voice.py`): connessione WebSocket persistente per la sessione voce live. Autenticazione con token nel primo messaggio (`hmac.compare_digest`, stesso criterio del middleware HTTP), microfono in streaming binario (chunk opus/webm, buffer max 8 MB), risposta Qwen-Omni come testo JSON + wav a frammenti binari. Stesso logging su DB e stesso fallback TTS (edge/qwen3/piper) della rotta HTTP.
- **Hook `useVoiceLiveSession.ts` su WebSocket con fallback automatico**: i chunk del microfono viaggiano in streaming sulla WS appena pronta (`start` → binari → `end`); la risposta audio arriva a frammenti e viene riprodotto dal queue TTS esistente. Se la WS non è pronta, si chiude o il turno fallisce, l'app ricade silenziosamente sulle rotte HTTP classiche (`/api/voice/omni/chat`): nessuna regressione possibile.
- **Telemetria `voice_engine: qwen_omni_ws`** nei messaggi salvati, per distinguere i turni_via WebSocket da quelli HTTP.

#### Nota
- La latenza percepita resta dominata dall'engine Qwen-Omni (generazione batch, non streaming): la Fase 1 porta la base WebSocket (connessione unica, uplink in streaming, niente base64). Lo streaming di testo/audio progressivo dall'engine è il passo successivo (Fase 2: barge-in + token in streaming).

## [2.6.7] - 2026-12-10
### 📎 Tasto allegato funzionante su Android

#### Corretto
- **File chooser nativo nel WebView** (`MainActivity.java`): mancava `onShowFileChooser`, quindi il tap sul tasto allegato (e su qualsiasi `<input type="file">`) non apriva nulla. Ora apre il selettore file di Android (foto, documenti, file) con supporto a più file contemporaneamente.

## [2.6.6] - 2026-12-10
### 🎤 Microfono e modalità voce su Android ora chiedono il permesso

#### Aggiunto
- **Bridge nativo `hasMicPermission` / `requestMicPermission`** (`MainActivity.java`): al primo tap sul microfono l'app apre il dialog di Android per concede RECORD_AUDIO (prima falliva in silenzio perché il permesso runtime non veniva mai richiesto).
- **`frontend/src/lib/micPermission.ts`**: controllo condiviso; la dettatura (`useVoice.ts`) e la modalitÃ  voce live (`useVoiceLiveSession.ts`) chiedono il permesso prima di aprire `getUserMedia`, e mostrano una nota in italiano se negato.

#### Corretto
- **Guardia anti-loop lato server** (`backend/routers/chat.py`, giÃ  attiva senza nuovo APK): se il modello entra in loop di ripetizione o riverbera testo interno, la risposta viene troncata con un avviso leggibile.

## [2.6.5] - 2026-12-10
### 🔔 Banner aggiornamento app più reattivo

#### Corretto
- **Soglia skew 10→3 minuti** (`frontend/src/lib/apkUpdate.ts`): con build ravvicinate l'mtime dell'APK sul server superava a malapena i 10 minuti e il banner "Nuova versione disponibile" non compariva quasi mai. Con 3 minuti compare al primo rilascio successivo.
- **Ricontrollo al ritorno in primo piano** (`frontend/src/components/ApkUpdateBanner.tsx`): l'app ricontrolla la versione appena riaperta/riportata in foreground, oltre all'intervallo di 30 minuti.
- Nota: Android non consente l'installazione silenziosa di APK (requisito di sicurezza di sistema); l'app rileva e propone, il tap finale "Installa" resta utente.

## [2.6.4] - 2026-12-10
### 🔗 Chat ↔ Progetto (stile Strata) + sidebar raggruppata

#### Aggiunto
- **Collega un progetto a una chat anywhere**: chip "📁 Progetto" nella barra della chat apre un selettore con tutti i progetti (e "Nessun progetto" per scollegare). Nuovo endpoint `PUT /api/conversations/{id}/project` (`backend/routers/chat.py`): al messaggio successivo la chat eredita il contesto completo del progetto via `build_project_deep_context`.
- **Sidebar raggruppata per progetto** (`frontend/src/components/Sidebar.tsx`): le chat collegate a un progetto stanno sotto l'intestazione del progetto (icona cartella ambra), come i workspace di Strata; il resto sotto "Cronologia".
- `list_conversations`/`get_conversation` (`backend/database.py`) fanno LEFT JOIN su `projects` e restituiscono `project_name`.

## [2.6.3] - 2026-12-10
### 📱 Fix rete nativa: fetch via WebView, niente più "server non raggiungibile" intermittente

#### Corretto
- **CapacitorHttp disabilitato (`frontend/capacitor.config.ts`):** il plugin intercettava tutte le fetch/XHR dell'app e le instradava sullo stack HTTP nativo Android, che su alcuni dispositivi falliva in modo intermittente (richieste che non arrivavano mai al server, card rossa "Server non raggiungibile" anche con Tailscale e browser funzionanti). Con `enabled: false` le richieste passano dal network dello WebView — lo stesso stack del browser, che funziona. Nessun codice usa l'API del plugin.
- **Feedback quando una chat non si apre (`frontend/src/hooks/useChat.ts`):** il fallimento di `loadConversation` ora mostra un avviso a schermo invece di fallire in silenzio nel console.

## [2.6.2] - 2026-12-10
### 💬 Chat sul progetto con un click + CORS per l'app nativa

#### Aggiunto
- **Click sul progetto apre la chat AI (`ProjectsView.tsx`, `useProjects.ts`):** la card del progetto ora è intera cliccabile e apre una sessione di chat con l'agente che riceve il contesto reale del progetto (file, architettura, stack) a ogni messaggio; "Esplora Codice" resta l'azione secondaria.
- **Chat riusata, niente duplicati (`backend/routers/projects.py`):** nuovo `GET /api/projects/{id}/chat` che restituisce l'ultima conversazione del progetto; il frontend la riapre invece di crearne una nuova a ogni click (fallback alla creazione solo se non esiste).

#### Corretto
- **CORS wildcard di default (`backend/main.py`):** il WebView Capacitor carica la bundle da `http://localhost` e le sue fetch verso il server fallivano il preflight ("server non raggiungibile" a dispetto di Test connessione riuscito). Default `Access-Control-Allow-Origin: *` — le rotte restano protette dal token; override con `OMNILOCAL_CORS_ORIGINS`.
- **Diagnostica richieste (`backend/main.py`):** ring buffer degli ultimi 100 hit (metodo, path, stato, origin, referer, UA, client) esposto su `GET /api/diag/requests` (protetto da token) per debugging da remoto.

## [2.6.1] - 2026-12-10
### 📁 Progetti: scan affidabile e clone Git reale

#### Corretto
- **Scan Progetti senza loop / spinner infinito (`frontend/src/hooks/useProjects.ts`, `ProjectsView.tsx`):** ogni richiesta `/api/projects` ha timeout di 10 s con `AbortController` e annulla la richiesta precedente; nuovo stato `projectsError` con card d'errore e pulsante "Riprova" quando il server non risponde, risponde 401 o restituisce un errore — niente più spinner che gira all'infinito.
- **Repo Git realmente funzionanti (`backend/projects_manager.py`):** i URL Git collegati da "Collega Progetto" non sono più solo metadati (prima l'explorer falliva perché il percorso non era una cartella): ora vengono clonati in `~/OmniLocalProjects` (override `OMNILOCAL_GIT_DIR`) e ai reconnect successivi viene eseguito `git pull --ff-only`; il progetto punta al clone locale, così explorer, lettura file, chat e branch Git funzionano.
- **Token GitHub opzionale (`backend/routers/projects.py`, modal di connessione):** campo token (PAT) per repository privati, usato solo per clone/pull tramite URL effimero `https://x-access-token:<token>@â€¦` e mai persistito; gli errori di git oscurano il token.

## [2.6.0] - 2026-12-10
### 🔌 Gateway OpenAI-compatibile, Backup Portatile, Pairing QR & Chat Avanzata

#### Aggiunto
- **Gateway API OpenAI-compatibile (`backend/routers/openai_gateway.py`):**
  - `GET /v1/models` e `POST /v1/chat/completions` (streaming SSE e JSON) che inoltrano al target LLM attivo (llama.cpp locale, Strata o provider API esterno) nello stesso formato: qualsiasi app OpenAI SDK funziona come drop-in replacement.
  - Auth con `Authorization: Bearer <token>` o `X-OmniLocal-Token`; errori nel formato OpenAI (`{"error": {message, type}}`); rotte bloccate in modalitÃ  worker della mesh.
- **Backup e ripristino portatile (`backend/routers/backup.py`, sezione Settings):**
  - `GET /api/backup/export`: zip portabile con database, config e manifest; `POST /api/backup/restore`: verifica integritÃ  SQLite, protezione da path-traversal, limiti dimensionali, copia di sicurezza `.bak` e swap atomico.
- **Pairing senza digitazione (Settings → Server):** QR code da scansionare (`qrcode`) e scansione da immagine con `jsQR` per configurare automaticamente URL + token dell'API su un nuovo dispositivo.
- **Chat avanzata:** eliminazione, rigenerazione e modifica dei messaggi, export della conversazione; polling dello stato voce in `useAuthGuard` (401 → sessione non valida).
- **Settings:** barra di ricerca sezioni e test di connessione al server.
- **PWA installabile (`frontend/public/sw.js`, `manifest.json`):** service worker con shell cache offline (navigazioni network-first, asset hash cache-first, API mai intercettate), icone PNG 192/512 + maskable, manifest completo con id/scope e tema chiaro coerente.
- **Notifiche Android (`@capacitor/local-notifications`, `frontend/src/lib/notifications.ts`):** notifica di completamento per generazioni Media Studio e risposte chat quando l'APK è in background; permesso richiesto all'avvio della generazione, icona status `ic_stat_omnilocal`.
- **Media Studio — ricerca e confronto (`frontend/src/views/MediaStudioView.tsx`):** barra di ricerca nella galleria (prompt o modello) e modalità confronto: seleziona 2 immagini, modale affiancata con tabella dei parametri e differenze evidenziate in ambra.
- **Igiene repo pubblica:** CI GitHub Actions (pytest + build frontend), template issue/PR, `CONTRIBUTING.md`.
- **i18n IT/EN (`frontend/src/lib/i18n.tsx`):** base linguistica con context React e persistenza (`omnilocal-lang`, default da lingua del browser); toggle IT/EN nel footer della sidebar. Tradotte shell di navigazione, composer chat, banner offline e Media Studio (galleria + confronto); migrazione incrementale di Settings/Progetti.
- **Mobile polish:** regole CSS globali (`overscroll-behavior: none`, tap highlight trasparente, selezione testo ri-abilitata negli input) e safe-area inferiore in Media Studio.
- **Android:** eccezione Gradle per il modulo `:capacitor-local-notifications` (toolchain Java/Kotlin 21) mantenendo l'app a 17; allinea javac e kotlinc del plugin.
- **Aggiornamento APK in-app (`GET /api/version`, `frontend/src/lib/apkUpdate.ts`, `ApkUpdateBanner`):** il bundle incorpora il timestamp di build (`__APP_BUILD_TS__` via `define` Vite); l'app nativa confronta con l'mtime dell'APK servito dal server e, se più nuovo, mostra un banner con tasto "Aggiorna ora" che avvia il download e l'installer di Android — niente più download manuale ricorrente. Banner chiudibile per versione (persistito in localStorage), controllo ogni 30 minuti.

#### Sicurezza
- ModalitÃ  worker della mesh: blocco anche `/api/backup` e `/v1/*` oltre alla allowlist esistente.

#### Corretto
- **Immagini della galleria non visibili (401):** i tag `<img>`/`<a>` non possono inviare l'header `X-OmniLocal-Token`; il middleware accetta ora il token anche come query parameter `?token=` **solo** per `/api/media/file/*`, e il frontend lo allega alle URL delle immagini (galleria, confronto, lightbox, download, immagini in chat).
- **Tabelle Markdown illeggibili su mobile:** scroll orizzontale al posto di colonne schiacciate, celle con bordo/padding/larghezza minima e righe alternate; varianti per bubble scuri (`prose-invert`).
- **Testo Markdown "attaccato":** installato e abilitato `@tailwindcss/typography` (`@plugin` in index.css) — le classi `prose` prima non facevano nulla e il preflight di Tailwind azzerava margini di paragrafi, liste e heading; ora spaziature, elenchi puntati e heading tornano corretti in chat.
- **Mobile polish (Impostazioni + composer):** card header "Impostazioni & Modelli" in colonna su schermi stretti con pulsanti a larghezza piena; telemetria hardware a colonna singola sotto i 480px; righe azioni hardware e chip composer con wrap invece di scroll troncato; card di upload file full-width su mobile.
- **Riga token su mobile:** "Test connessione" finiva fuori dallo schermo (riga `flex` non wrapping con `overflow:hidden` sul body); ora il campo token e i pulsanti vanno a capo e restano tutti premibili; "Salva" con verde più scuro per contrasto WCAG; toggle IT/EN più grande.

---

## [2.5.0] - 2026-12-01
### 🔍 Ricerca Live Hugging Face Hub, Fit Hardware Reale, WebGPU On-Device & LoRA

#### Aggiunto
- **Ricerca Modelli HF Hub & Raccomandazione Hardware (`backend/model_hub.py`, `frontend/src/ModelDiscoverBar.tsx`):**
  - Endpoint `GET /api/models/discover?kind=llm|image&q=...&sort=recommended|downloads` per cercare i modelli GGUF e Diffusers più scaricati e calcolare il fit reale sulla VRAM/RAM rilevata (`Perfetto`, `Al limite / Offload`, `Troppo pesante`).
  - Supporto download diretto di qualsiasi GGUF da ricerca (`POST /api/models/download`) e registrazione custom repo Diffusers (`POST /api/media/custom-models`).
- **Inferenza On-Device Reale & Bridge Android (`frontend/src/webllm.ts`, `MainActivity.java`):**
  - Integrato `@mlc-ai/web-llm` in lazy-loading per eseguire modelli compatti direttamente via WebGPU in modalitÃ  `Android` e `Ibrido`, con fallback automatico su Server GPU.
  - Aggiunto bridge `@JavascriptInterface OmniLocalDevice` nell'APK Android per leggere modello hardware, SoC e RAM reale del telefono (`SM-S938*` -> Samsung Galaxy S25 Ultra).
  - Telemetria server multi-piattaforma (`nvidia-smi`, `rocm-smi`, PyTorch CUDA/MPS, `psutil`) e launcher HTTPS Tailscale (`backend/run_server.py --https`).
- **Media Studio LoRA & Starter GGUF:**
  - Scansione automatica `.safetensors` in `loras/` (`GET /api/media/loras`) e controlli LoRA + peso in Media Studio.
  - Auto-download GGUF starter (`qwen2.5-3b-instruct`) su cloni privi di modelli locali e fix dtype FP32 VAE / FP16 UNet per `Img2Img` su `StableDiffusionImg2ImgPipeline`.
  - Stream SSE chat non bloccante con eventi `status` live, keepalive HTTP e pre-caricamento LLM automatico in background dopo le generazioni immagine.

---

## [2.4.0] - 2026-11-30
### ⚡ Motore Immagini 100% Standalone (Zero ComfyUI) & Supporto Universale `.safetensors`

#### Aggiunto
- Rimossa ogni dipendenza da ComfyUI: introdotto `direct_engine.py` + `media_bootstrap.py` con ambiente isolato `./engines/media_venv/`.
- Streaming CUDA diretto a zero RAM host per `FLUX.2-klein-9B` BF16, `Z-Image-Turbo`, e caricamento nativo `INT8 ConvRot` (`comfy-kitchen`) per `Qwen-Image 2.1` e `Qwen-Image 2.1 Turbo`.
- Rilevamento automatico architettura dai header `.safetensors` (`detect_checkpoint_architecture`), supporto `SDXL` / `SDXL-Turbo` / `SD 1.5` (DPM++ 2M Karras + VAE FP32) e fallback 4-bit `bitsandbytes` + CPU offload sotto i `18 GB` VRAM.

---

## [2.3.0] - 2026-10-16
### 📱 Telemetria RAM Galaxy S25 Ultra & Indicatori Chat On-Device Dinamici

#### Aggiunto
- **Telemetria RAM in Tempo Reale Galaxy S25 Ultra (`frontend/src/App.tsx`):**
  - Implementata la funzione `getPhoneRamStats()` per il calcolo dinamico della memoria LPDDR5X (16.0 GB totali su Galaxy S25 Ultra):
    - Stima precisa memoria occupata dal modello attivo in RAM (es. `~3.8 GB` per Gemma 2 4B, `~2.2 GB` per Qwen 2.5 3B Mobile).
    - Monitoraggio memoria combinata (OS Android base + Modello LLM: `~8.0 / 16.0 GB RAM`, ~50% di utilizzo totale).
  - **Widget Hardware Sidebar a Doppio Profilo:**
    - Selettore istantaneo interattivo `[📱 S25 Ultra] [🖥️ Tesla V100]` nella barra laterale.
    - Quando è selezionato lo smartphone, visualizza l'indicatore `Snapdragon 8 Elite (Hexagon NPU)`, la barra di progresso RAM e la percentuale di memoria occupata.
  - **Apple Studio Hardware Monitor nelle Impostazioni:**
    - Aggiunto toggle di visualizzazione hardware a 4 strumenti grafici dedicato all'acceleratore neurale Snapdragon 8 Elite e alla RAM on-device dell'S25 Ultra.

#### Corretto
- **Rimozione Testo Precompilato Tesla V100 in ModalitÃ  Telefono (`frontend/src/App.tsx`):**
  - **Chat vuota & Suggerimenti:** i pulsanti e il testo introduttivo nella schermata iniziale della chat si adattano dinamicamente al target attivo. In modalità `S25 Ultra`, i testi e i suggerimenti fanno riferimento all'inferenza on-device con NPU Snapdragon e 16 GB di RAM anziché alla Tesla V100.
  - **Bolla di Generazione in Streaming:** rimosso il testo fisso *"Generazione token in tempo reale da Tesla V100..."* quando si usa il telefono. Ora mostra: *"⚡ Generazione locale su Galaxy S25 Ultra • RAM Modello: ~3.8 GB (Snapdragon 8 Elite NPU)..."*.
  - **Footer sotto l'Input della Chat:** rimosso il badge statico `Tesla V100` e sostituito con il badge dinamico `📱 S25 Ultra (~3.8 GB RAM / 16.0 GB) • Snapdragon 8 Elite NPU`.
  - **Footer Barra Laterale:** aggiornato da `Tesla V100 Online` a `S25 Ultra Locale (~3.8 GB RAM)` quando il target è lo smartphone.
- **Aggiornato Pacchetto APK Compilato (`omnilocal-ai.apk`):**
  - Compilato nuovo file APK v2.3.0 (4.46 MB) pronto per l'installazione su Galaxy S25 Ultra.

---

## [2.2.0] - 2026-10-16
### 📱 Mobile Excellence: Connessione Tailscale 4G/5G, UI Galaxy S25 Ultra & Modelli Locali (Gemma 4B)

#### Aggiunto
- **Supporto Modelli Locali su Telefono (`frontend/src/App.tsx`):**
  - **Integrazione Gemma 4B e Modelli On-Device:** aggiunto supporto nativo per i modelli salvati nella memoria dello smartphone Galaxy S25 Ultra (16 GB RAM â€¢ Snapdragon 8 Elite).
  - **Importatore Diretto File GGUF:** nuovo pulsante con selettore file nativo Android **"📂 Seleziona il tuo file Gemma 4B (.gguf) dal Telefono"** per importare con 1 tocco qualsiasi file `.gguf` scaricato nella cartella Download o memoria interna.
  - **Catalogo Locale S25 Ultra Dedicato:** nuova sezione nelle Impostazioni con preset pronti all'uso (Gemma 2 4B Instruct e Qwen 2.5 3B Mobile), calcolo dimensioni in GB, stato di attivazione e persistenza `localStorage`.
  - **Fallback Offline Intelligente:** quando il target è impostato su `S25 Ultra Locale`, la chat risponde direttamente tramite il motore on-device del telefono anche in assenza totale di connessione al server PC.
- **Pulsanti di Connessione Rapida 1-Touch:**
  - Aggiunti pulsanti dedicati nella pillola di stato e nella scheda Impostazioni per agganciarsi istantaneamente con 1 clic a:
    - 🌐 **Tailscale VPN:** `http://<TAILSCALE_IP>:8000` (per connessioni fuori casa in 4G/5G)
    - 🏠 **Wi-Fi Casa:** `http://<LAN_IP>:8000` (per connessioni locali LAN)
    - ⚡ **Auto-Detect:** probe parallelo automatico a bassa latenza

#### Corretto
- **Risoluzione Mancata Connessione su VPN 4G/5G (`frontend/capacitor.config.ts`, `MainActivity.java`):**
  - **Mixed-Content Fix:** Android WebView bloccava le richieste verso gli endpoint `http://` del server quando l'app veniva servita su `https://localhost`. Risolto impostando `androidScheme: 'http'` e configurando `MIXED_CONTENT_ALWAYS_ALLOW` con permessi di accesso file e storage in `MainActivity.java`.
  - **CapacitorHttp Nativo:** abilitato il plugin di rete nativo Android in `capacitor.config.ts`, bypassando le restrizioni CORS e mixed-content delle WebViews mobili.
  - **Probe Parallelo ad Alta Velocità:** `autoDetectServer` non scansiona più gli IP in modo sequenziale con lunghi timeout, ma lancia controlli paralleli con `Promise.any`, agganciandosi al server Tailscale in meno di 50ms.
- **Ottimizzazione UI per Samsung Galaxy S25 Ultra:**
  - **Risolta Collisione con la Status Bar di Sistema:** la notifica di connessione non è più una barra fissa che copre l'orologio e l'indicatore di rete/batteria, ma una pillola fluttuante con blur posizionata in sicurezza sotto l'area di ritaglio (`safe-area-inset-top`).
  - **Header Compatto e Responsive:** riorganizzati gli elementi della barra superiore con titoli troncati intelligenti, safe touch targets e pillola target ridimensionata per evitare sovrapposizioni su schermi stretti.
  - **Safe Bottom Padding:** aggiunto padding inferiore generoso (`pb-28` e `safe-bottom-padding`) nel pannello delle Impostazioni per consentire lo scorrimento fluido sopra la barra dei gesti di navigazione Android.
- **Aggiornato Pacchetto APK Compilato (`omnilocal-ai.apk`):**
  - Generato nuovo pacchetto debug pronto all'installazione con tutte le ottimizzazioni applicate.

---

## [2.1.0] - 2026-10-16
### 🛡️ Risoluzione Critica: Schermata Nera & Resilienza Mobile 100% Offline

#### Corretto
- **Eliminazione Schermata Nera su Android (`frontend/capacitor.config.ts`):**
  - **Causa individuata:** il file di configurazione di Capacitor forzava `server: { url: 'http://<TAILSCALE_IP>:8000' }`. Aprendo l'APK su smartphone fuori dalla VPN Tailscale o senza connettivitÃ  remota immediata, la WebView rimaneva bloccata in un timeout di connessione su sfondo scuro (`bg-zinc-950`), rendendo l'app del tutto nera e inutilizzabile.
  - **Soluzione:** rimosso completamente il puntamento remoto all'avvio e impostato `androidScheme: 'https'`. Tutti i file dell'interfaccia (HTML, CSS, JS, icone, font) sono ora impacchettati al 100% all'interno dell'APK (`webDir: 'dist'`), garantendo un avvio istantaneo a 0ms e funzionamento totale anche offline.
- **Risoluzione Percorsi Risorse Assoluti (`frontend/vite.config.ts`):**
  - Aggiunto `base: './'` alla configurazione di Vite. Precedentemente i bundle venivano generati con percorsi assoluti (`/assets/...`) che potevano fallire la risoluzione all'interno delle WebViews Android con schema locale. Con percorsi relativi, la compatibilità è garantita al 100% su qualsiasi dispositivo e browser.
- **Apple-Grade Error Boundary Resiliente (`frontend/src/main.tsx`):**
  - Implementato un componente `ErrorBoundary` reattivo ispirato al design system di Apple Studio che avvolge l'intera applicazione. In caso di eccezioni JavaScript o problemi di rendering, l'app non mostrerà mai più una schermata nera, ma una schermata di recupero trasparente ed elegante con pulsanti di ripristino ("Ricarica Interfaccia" e "Ripristina Impostazioni Predefinite").
- **Auto-Discovery Multi-Rete Intelligente (`frontend/src/App.tsx`):**
  - Il client non presuppone più un singolo IP fisso: all'avvio e durante il funzionamento scansiona dinamicamente gli endpoint configurati (Wi-Fi LAN, Tailscale VPN e `127.0.0.1:8000` locale).
  - Si connette automaticamente al primo endpoint attivo e aggiorna in tempo reale la Dynamic Island con lo stato della connessione e la telemetria hardware della Tesla V100.
  - In caso di server spento o irraggiungibile, viene mostrato un banner non bloccante con pulsanti di riconnessione rapida e configurazione manuale, mantenendo l'intera interfaccia interattiva e navigabile.
- **Nuovo Pacchetto APK Compilato (`omnilocal-ai.apk`):**
  - Compilato nuovo file APK (4.45 MB) pronto all'uso con bundle locale e testato per azzerare qualsiasi schermata nera.

---

## [2.0.0] - 2026-10-15
### 🎉 Modifiche Principali: Indipendenza da Unsloth & Architettura Ibrida OmniLocal AI

#### Aggiunto
- **Gestione Processo & Accelerazione Tesla V100 GPU (`backend/llama_manager.py`):**
  - Risolto il mancato caricamento su GPU: `llama-server.exe` non individuava i dispositivi CUDA (`Available devices: (none)`) a causa della mancanza di `cublas64_12.dll`, `cudart64_12.dll` e `cublasLt64_12.dll` nel PATH di sistema. Ora il modulo assicura il caricamento corretto delle librerie CUDA garantendo il rilevamento di `CUDA0: Tesla V100-PCIE-32GB`.
  - **Auto-Load all'Avvio:** all'apertura dell'app, il server carica in automatico **Qwen 3.8 27B Vision** (`Q5_K_M` 18.2 GB) e il proiettore multimodale `mmproj-Qwen3.8-27B-ABLITERATED-F16.gguf` con tutti i 64 layer trasferiti sulla VRAM della Tesla V100 (`-ngl 99`) e Flash Attention attiva, raggiungendo oltre **27.4 token/s**.
  - **Switch Dinamico dei Modelli su GPU (`POST /api/models/load`):** gli utenti possono ora selezionare qualsiasi modello dal menu a tendina o dal catalogo e caricarlo istantaneamente in VRAM senza riavviare il server.
  - **Telemetria Hardware in Tempo Reale (`GET /api/system/gpu`, `GET /api/models/active`):** monitoraggio continuo di VRAM occupata, temperatura GPU, assorbimento energetico TDP e stato del processo.
- **Interfaccia e Design Apple Studio (`frontend/src/App.tsx`):**
  - **Pillola di Stato Dinamica Stile Apple (Dynamic Island):** integrata nella barra superiore con indicatore LED pulsante per il caricamento in VRAM e lo stato del modello attivo (`Tesla V100 32GB â€¢ Qwen 3.8 27B â€¢ 21.9 GB VRAM`).
  - **Centro Modelli & Acceleratore Neurale in Impostazioni:** 4 indicatori metrici in stile titanio Apple (VRAM Allocata, Temperatura Core, Assorbimento TDP, Modello in VRAM) e catalogo a schede con pulsanti dedicati **"⚡ Carica su GPU V100"** e **"â­ Predefinito"**.
- **Nuovo modulo di configurazione dinamica (`backend/config.py`):**
  - Auto-discovery automatico delle cartelle modelli locali (`./models`), ComfyUI Desktop (`ComfyUI-Shared/models`), installazioni standalone e cache Hugging Face (`~/.cache/huggingface/hub`).
  - Rilevamento automatico dell'ambiente Python e dell'eseguibile `llama-server`.
  - File di template `backend/config.example.json` per garantire una configurazione con zero modifiche per nuovi utenti.
- **Endpoint API di Scansione Modelli (`/api/system/models-scan`):**
  - Scansiona in tempo reale tutti i dischi per restituire liste categorizzate di modelli Diffusione (`.safetensors`), LLM (`.gguf`), VAE e Text Encoders.
- **Supporto Architettura Ibrida per Galaxy S25 Ultra:**
  - Introdotto nell'interfaccia delle Impostazioni il selettore del target di esecuzione:
    - 🖥️ **Server PC:** Offload pesante su Tesla V100 32GB (27B LLM, DiT Qwen 2.1).
    - 📱 **S25 Ultra Locale:** Esecuzione 100% offline in RAM sul telefono per modelli compatti (Gemma 4B, Qwen 3B, SDXS).
    - ⚡ **Ibrido Intelligente:** Elaborazione rapida del prompt sul telefono e rendering finale su GPU.
- **Nuovo Launcher Portatile (`start_server.bat`):**
  - Rilevamento automatico dell'interprete Python e avvio su `0.0.0.0:8000` con 1 clic.
- **File Strategici per la Release Open Source:**
  - `README.md`: Documentazione completa con badge, architettura Mermaid, tabella comparativa e guida rapida.
  - `STRATEGY.md`: Playbook strategico per il lancio virale su Reddit, Hacker News e ProductHunt.
  - `LICENSE`: Licenza MIT open source.
- **Nuova Scheda Dedicata "Impostazioni & Modelli" (`activeTab: settings`):**
  - Aggiunta una scheda fissa e visibile nel menu laterale e un pulsante evidente con icona ingranaggio **"⚙️ Impostazioni"** nella barra superiore dell'applicazione.
  - La schermata delle impostazioni è ora un pannello a tutta pagina con accesso immediato a: Modelli Predefiniti, Scansione Dischi, Target Ibrido S25 Ultra, Connessione Server e Parametri di Inferenza.
- **Gestione Modelli Predefiniti & Selezione Manuale:**
  - Aggiunta nel pannello Impostazioni una sezione dedicata per selezionare a mano il **Modello Chat/Vision Predefinito** (per le nuove conversazioni) e il **Modello Immagini/Diffusione Predefinito** (per lo Studio Media).
  - Aggiunto il pulsante interattivo **"â­ Imposta Predefinito"** direttamente su ogni card dei modelli dello Studio Immagini per salvarlo con 1 tocco.
  - Aggiunto l'indicatore **⭐** nei menu a tendina dell'header per identificare a colpo d'occhio quale modello è attualmente impostato come default.
  - Salvataggio persistente delle preferenze su database SQLite (`/api/settings`) e su `localStorage` del dispositivo.
- **Nuovo APK Android (`omnilocal-ai.apk`):**
  - Compilato pacchetto debug APK (4.30 MB) con supporto completo per la nuova scheda Impostazioni e modelli predefiniti.
- **Cartella Progetto Dedicata (`omnilocal.ai`):**
  - Riorganizzato il progetto all'interno della cartella dedicata `omnilocal.ai`, mantenendo la compatibilitÃ  con i percorsi legacy tramite junction directory e aggiungendo `avvia-omnilocal.bat` nella cartella progetti per avvio rapido con 1 clic.
- **Selettore Rapido Target in Header:**
  - Aggiunto un pulsante dinamico nella barra superiore dell'app per cambiare istantaneamente con 1 clic il target di esecuzione tra `🖥️ Server V100`, `📱 S25 Ultra` e `⚡ Ibrido`.
- **Iniezione Dinamica Modelli Rilevati:**
  - I modelli scoperti dalla scansione automatica del disco (`.safetensors` per la generazione immagini e `.gguf` per la chat) vengono ora caricati ed esposti direttamente nei menu a tendina dell'interfaccia.

#### Corretto
- **Pulizia Monologhi Interni nel Prompt Enhancer (`backend/prompt_enhancer.py`):**
  - Risolto il problema del leak di istruzioni di sistema o pensieri tipo *"Need consider developer..."*: ora il modulo estrae con precisione chirurgica il prompt fotografico finale, ignorando blocchi di ragionamento o template residui.
- **Eliminazione Completa Percorsi Hardcoded:**
  - `main.py` e `direct_engine.py` utilizzano ora i metodi dinamici `get_python_executable()` e `get_comfy_dir()` da `config.py`, garantendo la massima portabilitÃ  su qualsiasi PC.
- **Qwen-Image 2.1 CFG & Spazio Latente DiT:**
  - Risolto il bug per cui l'immagine risultava identica alla foto di partenza:
    - Impostata la **Guidance Scale (CFG)** a **4.0** (precedentemente disattivata a 1.0).
    - Corretto il downscale spaziale da 8 a **16** con 64 canali nativi in `backend/direct_engine.py`, azzerando i consumi di memoria e riducendo il tempo per passo a 7 secondi su Tesla V100.
    - Impostato il default di **Denoise a 1.0 (100%)** per consentire la sostituzione completa dello sfondo mantenendo il soggetto originale inalterato.
- **Risoluzione DisponibilitÃ  Qwen 3.8 27B Vision nei Menu (`backend/main.py`):**
  - Corretto l'endpoint `/api/models`: precedentemente, in caso di mancata risposta immediata di `llama-server`, il backend ricadeva su un fallback errato che mostrava solo modelli di diffusione (FLUX.2 Klein) nella lista dei modelli Chat/LLM.
  - `Qwen 3.8 27B Vision (Chat, Vision & Ragionamento)` (ID: `Blackfrost-AI/Qwen3.8-27B-ABLITERATED-GGUF`) è ora registrato come modello ammiraglio garantito e predefinito consigliato.
  - Integrata la scansione automatica dei file `.gguf` da disco (Gemma 4B, Qwen 2.5 3B) e filtrati rigorosamente proiettori `mmproj`, modelli non-testo e modelli di diffusione dalla lista chat.
- **Scollegamento Totale da Percorsi Hardcoded:**
  - Rimosso qualsiasi puntatore assoluto alla home directory locale da `direct_engine.py`, `media_engine.py` e `main.py`.
  - Migrazione automatica e trasparente del database da `unsloth_phone.db` a `app_data.db`.

---

## [1.1.0] - 2026-10-15
### Aggiunto
- **Motore di Diffusione Diretto INT8 (`backend/direct_engine.py`):**
  - Esecuzione nativa di Qwen-Image 2.1 INT8 Convrot e Krea 2 Turbo FP8 Scaled direttamente su Tesla V100 senza l'interfaccia a nodi di ComfyUI.
- **Image-to-Image Multimodale:**
  - Supporto per upload di immagini di riferimento con encoding VAE e CLIP Vision.
- **Prompt Enhancer Integrato (`backend/prompt_enhancer.py`):**
  - Modulo per espansione automatica dei prompt in stile fotografico professionale.

---

## [1.0.0] - 2026-10-14
### Aggiunto
- Prototipo iniziale del server FastAPI con supporto SSE per streaming token da `llama-server`.
- Client frontend in React, Tailwind CSS e Capacitor per Android.
- Gestione conversazioni multiple e cronologia su SQLite.
