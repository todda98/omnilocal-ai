# Commento alla spec "OmniLocal Personal AI OS" — stato dell'arte verificato, considerazioni e proposte

> Revisione del 2026-12-14, incrociata riga per riga con il codice reale di `omnilocal.ai`.
> Obiettivo: dire cosa la spec indovina, cosa Aggiorna, cosa sbaglia, e cosa aggiungerei.

---

## 1. Lo stato dell'arte di OmniLocal OGNI (verificato oggi, non a memoria)

La sezione "Cosa hai già pronto oggi" della spec è corretta ma **incompleta**. Questo è l'inventario reale:

| Componente | Stato reale | File |
| :--- | :--- | :--- |
| Cervello locale | Strata `qwen4-35b-a3b-ud-iq4_xs`, ctx 128K, vision `strata-vision`. **Function calling verificato oggi**: alla domanda meteo ha emesso 2 tool-call `web_search` autonome | `~/.strata/data/native-instances/`, porta 18500 |
| Memoria v1 | tabella `memories`, embedding 384-dim bge-small-en | `memory_manager.py` |
| **Memoria v2 (LIVE)** | embedder E5 (migliore per l'italiano), reranker BGE, layer/stati/supersede, export/import, flag shadow/live già collaudati in produzione | `memory_v2.py` |
| **Personas** | prompt di ruolo selezionabili dall'utente, iniettati nello system prompt — **è già il 70% di "agent_profiles"** | `personas.py` |
| Agenti | CRUD + purpose/tasks + schedule (off/daily/weekly) + access_level (sandbox/standard/full) + voce per agente + chat per agente | `routers/agents.py`, `agent_runner.py`, `agent_scheduler.py` |
| Tool | **21 nel catalogo** (la spec dice "40+": numeri da ricontare) | `pc_agent_catalog.py` |
| **RAG locale** | pipeline chunking+embedding per allegati grandi — **riusa questo per il vault, non riscriverlo** | `rag.py` |
| Smart router | euristica locale per tier (vision/codice/contesto lungo/veloce) | `smart_router.py` |
| Supervised loop | worker locale + supervisore (protocollo Cord.md, arXiv:2510.26585) — base naturale per l'orchestratore "Il Capo" | `supervisor_loop.py` |
| Human-in-the-loop | `/api/agent/approve/{call_id}` + UI `AgentPermissionControls.tsx` già nel frontend | `tool_approval.py` |
| Voce | STT Whisper, Qwen-Omni live, TTS Piper/Qwen3; oggi injezione meteo nella live voice | `voice_engine.py`, `routers/voice.py` |
| Visione | `strata-vision` nativa + sidecar Qwen3-VL-2B + OCR | `vision_sidecar.py` |
| Web | Google News + web; **oggi**: rete "se non sa, cerca" (auto-retry su risposta incerta) + meteo Open-Meteo (v2.6.30) | `search.py`, `weather.py`, `routers/chat.py` |
| Sicurezza | auth `X-OmniLocal-Token`, **CORS già `allow_origins=["*"]` + regex estensioni**, sandbox worker | `main.py`, `worker_security.py` |
| **Backup** | export/restore zip di DB+config già funzionante — va esteso al vault, non riscritto | `routers/backup.py` |
| Mobile/desktop | APK Capacitor + pairing QR/scan, mesh relay, gateway OpenAI-compatibile, estensione Chrome | `MainActivity.java`, `routers/mesh.py`, `openai_gateway.py` |
| Progetti | progetti con chat e memoria per progetto | `projects_manager.py` |

**Conclusione:** la infrastruttura existante copre già più di quanto la spec ammette. Il rischio principale non è "costruire da zero" ma **costruire in parallelo sistemi che esistono già** (memoria, personas, RAG, backup).

---

## 2. Commento sezione per sezione

### §1 Stato attuale vs obiettivo — ✅ corretto, da aggiornare
- Manca memoria v2 (la vera memoria di produzione), personas, RAG, backup, supervisor loop.
- "40+ tool": il catalogo ne contiene 21. Il principio (3–8 tool per dominio) resta giusto e anche più facile da raggiungere.

### §2 Architettura — ✅ buona, con due correzioni
- "1 modello, molti profili": corretto ed è la scelta già usata oggi (verificato: Qwen 4 gestisce bene le tool-call).
- **Correzione 1:** `agent_profiles.py` non deve nascere dal nulla: deve **estendere `personas.py`** (che già inietta prompt di ruolo) e riusare gli agenti esistenti (`routers/agents.py` ha già name/purpose/tasks/schedule/access_level/voice). Un secondo sistema parallelo di "profili" è doppione.
- **Correzione 2:** l'orchestratore ("Il Capo") ha già una base: `supervisor_loop.py` (worker+supervisore). Definire le regole di delegation prima di codificare.

### §3 Data layer — ⚠️ da riflettere sulla memoria, ✅ tabelle nuove OK
- **La colonna `domain` sulla tabella `memories` (v1) è la scelta sbagliata:** la memoria live è v2 (`memory_v2.py`) con layer/scope/stati già collaudati. Il domain-isolation va inside v2 (mappare `domain` su scope/layer o aggiungere colonna in v2), altrimenti si creano due memorie in parallello che divergeranno.
- `personal_documents` + `personal_metrics`: buone. Aggiungere:
  - **normalizzazione `metric_key`** (mappa alias: ferritin/ferritina/Fe = una sola metrica), altrimenti le serie storiche si frantumano;
  - **audit log accessi** (quale agente/plugin ha letto quale documento, quando) — con dati sanitari serve;
  - **estendere `routers/backup.py`** al vault (referti = dati irripetibili);
  - i range `ref_min/ref_max` variano da laboratorio: il flag "fuori norma" deve sempre mostrare il range usato.

### §4 Multi-agente per dominio — ⚠️ l'auto-router è la trappola già vista
- Profili con whitelist stretta: corretti.
- **L'auto-routing "zero chiamate LLM" a keyword ripete l'errore che abbiamo appena corretto oggi** ("che tempo farà" non attivava la ricerca perché nessuna keyword corrispondeva). Proposta: **selettore esplicito (pill) come via primaria 100% affidabile**; auto-routing fatto dal modello stesso (una tool-call economica di Qwen 4, o estensione di `classify_intent` con fallback semantico v2), mai da acrobazie regex.
- Manca il flusso di **delegation cross-agente** vera (una chat che passa da Salute ad Agenda).

### §5 Plugin & MCP — ✅ direzione giusta, ordine da cambiare
- Plugin nativi + MCP: ok, ma **partire dai nativi** (IMAP, HA REST): più semplici da debuggare. MCP quando serve l'ecosistema.
- `doc_vault`: la pipeline PDF→Qwen 4 Vision funziona ma su GPU locale è lenta con molti PDF: serve coda/batch, non estrazione sincrona.
- Estrazione valori medici: **obbligatorio il flusso di verifica umana** (`verified_at` c'è già come colonna, manca il flusso UI: l'utente conferma i valori estratti prima che diventino "verità" nelle serie storiche). Un modello può inventarsi un numero.
- `mail_calendar`: decide IMAP (locale, semplice) vs OAuth MCP (Google nativo) — domanda aperta verso l'utente.
- `android_health_connect`: **ristringere** (vedi §8) — Health Connect completo è la parte più costosa della spec con valore immediato basso; lo **Share Intent** (condividi un referto dal telefono → `/salute`) è alto valore/basso costo e va anticipato.
- `worldfin_bridge`: ok così com'è (sola lettura, locale).

### §6 Sicurezza — ❌ la diagnosi CORS della Fase 0 è sbagliata
- **Verificato in `main.py`:** CORS è già `allow_origins=["*"]`, `allow_headers=["*"]`, `allow_credentials=False`, più regex per le estensioni. **Il server accetta già qualsiasi origine, incluso `capacitor://localhost`.** Aggiungere quei due origins non cambierebbe nulla.
- Se l'APK non si connette, le cause reali (in ordine di probabilità): **Android che blocca HTTP in chiaro** (WebView `https://localhost` → call a `http://100.x.x.x:8000`: serve `usesCleartextTraffic`/network security config), token mancante (`auth_required`), o raggiungibilità Tailscale dal telefono.
- **Prima di fare la Fase 0: riprodurre il fallimento reale e guardare i log** (logcat/console WebView). Non costruire un fix per un problema fantasma.
- `local_only=True` per Salute: corretto e non negoziabile.
- DPAPI (`CryptProtectData`): ok solo se il server gira sempre sotto lo stesso utente Windows; se un giorno diventa servizio, i segreti si sbloccano male. Mettere tra i caveats.

### §7 Frontend — ✅ buono, con aggiunte
- Pill selettore profilo: da costruire **sopra le personas esistenti** e `AgentPermissionControls.tsx` (già lì).
- Aggiungere: **onboarding "conosciamoci"** (intervista + estrazione continua dalle chat → dominio `profile`; memory v2 già estrae in automatico, basta mappare), **UI di verifica dei valori estratti**, tab "Oggi" riusando `agent_scheduler` (non una tabella `scheduled_jobs` parallela).

### §8 Piano a fasi — ⚠️ riordinare (proposta sotto)

---

## 3. Considerazioni personali

1. **La priorità vera è "sa tutto di me" + salute + email.** Le fasi 1–2 (profili per dominio + vault referti) sono il cuore: senza vault, gli agenti sono prompt vuoti. Tutto il resto (domotica, Health Connect, finanza) è differibile.
2. **Il rischio numero uno è il hallucination su dati medici.** Qwen 4 è bravo ma locale e 35B-A3B: i valori estratti da un referto DEVONO passare da verifica umana prima di entrare nelle serie storiche e nei briefing. Meglio un click di conferma in più che una ferritina inventata.
3. **Il rischio numero due è il doppione.** Memoria v1/v2, personas/agent_profiles, RAG/vault, backup/scheduled_jobs: ogni volta che la spec introduce un componente nuovo, prima chiedersi "esiste già un modulo che fa l'80% di questo?". La risposta è sì in quasi tutti i casi.
4. **Il rischio numero tre è la GPU.** L'estrazione PDF con Qwen 4 Vision compete con il cervello per la stessa GPU. Coda batch, estrazione notturna o sidecar leggero per i documenti; mai sincrona nella chat.
5. **Non fare Health Connect per primo.** Gradle + MainActivity.java + permessi Android = la parte più laboriosa dell'intero programma. Share Intent prima (mezz'ora di lavoro, valore immediato), Health Connect solo se i dati wearables diventano davvero necessari.

---

## 4. Proposte: roadmap rivista

| Fase | Contenuto | Perché in questo ordine |
| :--- | :--- | :--- |
| **0 (ridotta)** | Riprodurre il fallimento APK reale (logcat) → fix vero (probabilmente cleartext Android + token). CORS: lasciare com'è. | Non costruire fix fantasma |
| **1** | Profili per dominio **sopra personas + agenti esistenti**; `domain` inside **memory_v2**; lock `local_only` per `/salute`; pill selettore UI | È il cuore di "AI personale"; riusa tutto l'esistente |
| **2** | Vault: tabelle `personal_documents`/`personal_metrics`, ingestion PDF/foto (coda batch), **verifica umana dei valori**, query SQL, grafici trend, estensione backup al vault, audit accessi | "Sa tutto di me" diventa vero; i referti sono il caso uso più concreto |
| **2.5 (anticipata)** | **Share Intent Android**: condividi un referto dal telefono → analisi in `/salute` via Tailscale | Alto valore, basso costo |
| **3** | Plugin nativi: `mail_calendar` (IMAP + approval su invio) e `home_assistant` (se esiste HA); MCP solo se serve l'ecosistema | Email è la seconda richiesta esplicita |
| **4** | Briefing mattutini (riusando `agent_scheduler`); Health Connect **solo se necessario** dopo il 2.5 | Chiudere il cerchio proattivo senza carico Android |

### Decisioni da prendere (le stesse della spec, più una)
1. Email: Gmail (IMAP+App Password o OAuth MCP)?
2. Casa: hai già Home Assistant o altri dispositivi smart?
3. Confermi l'ordine 1→2→2.5→3→4?
4. **Nuova:** i dati sanitari restano solo sul PC (lock local_only)? Sì = blocca anche la ricerca web per `/salute`? (io consiglierei: sì al lock, la ricerca web sì ma solo con query anonimizzate, es. nome esame senza dati personali).

---

## Appendice: note di verifica
- CORS: `backend/main.py` righi 113–121 (`allow_origins=["*"]`, `allow_credentials=False`, `allow_headers=["*"]`).
- Memoria v2 live: `backend/memory_v2.py` (E5 + BGE reranker, `memory_v2_live=on` nei default di `database.py` righi 230–232).
- Tool count: 21 occorrenze `"name":` in `backend/pc_agent_catalog.py`.
- Function calling Qwen 4: test del 2026-12-14 su `127.0.0.1:18500` → 2 tool-call `web_search` su domanda meteo.
- Backup esistente: `backend/routers/backup.py` (export zip DB+config, restore con validazione).
- Reti "se non sa, cerca" + meteo: v2.6.30 (`routers/chat.py`, `weather.py`, `search.py`).