# Report — Specifica v3 "OmniLocal Personal AI OS": review, modello freemium e piano installer

> Data: 2026-12-14 · Verificato sul codice di `omnilocal.ai` · Companion di `personal_ai_os_spec_commento.md` (revisione v2) e della spec v3.

---

## 1. Sintesi esegutiva

La spec v3 trasforma OmniLocal in un **prodotto open "per tutti"**: agenti di dominio che parlano capability standard, driver intercambiabili (IMAP, CalDAV, Home Assistant, vault documenti), multi-profilo (`owner_id`), segreti cross-platform e roadmap 0→4. Ha assorbito tutte le correzioni della revisione precedente (niente doppioni, routing senza regex, verifica umana dei dati medici, audit, backup).

L'obiettivo di business dichiarato — **versione base gratuita + add-on a pagamento, con installer futuro** — è compatibile con la v3, a due condizioni: (1) il **PluginRegistry va progettato con il gating di licenza fin da subito** (schema economico ora, costoso dopo); (2) il modello realistico è **open-core con DRM di convenienza**, non DRM inviolabile: si vende manutenzione, aggiornamenti e supporto, non codice imprigionabile.

---

## 2. Stato dell'arte di OmniLocal oggi (verificato)

| Area | Stato | Note |
| :--- | :--- | :--- |
| Cervello | Strata `qwen4-35b-a3b-ud-iq4_xs`, 128K ctx, vision, function calling verificato | locale, gratis, già buono |
| Memoria | v1 + **v2 live** (E5, reranker BGE, layer, supersede, export) | la v2 è quella di produzione |
| Agenti | CRUD, schedule, access_level, voce per agente, chat per agente | `routers/agents.py` |
| Tool | **21** nel catalogo (non 40+) | `pc_agent_catalog.py` |
| Infrastructure riutilizzabile | `personas.py`, `rag.py`, `smart_router.py`, `supervisor_loop.py`, `tool_approval.py`, `routers/backup.py` | tutti esistenti e funzionanti |
| Voce/Visione | STT/TTS live, `strata-vision` + sidecar Qwen3-VL-2B + OCR | |
| Web/Meteo | Google News + web, rete "se non sa cerca", Open-Meteo | v2.6.30 |
| Sicurezza | token `X-OmniLocal-Token`, CORS `*` + regex estensioni, sandbox worker | |
| Mobile | APK Capacitor presente (`omnilocal-ai.apk`), pairing QR | bug di connessione non ancora diagnosticato |
| **Installer Windows** | **inesistente** | solo cartella progetto + `.venv` + script di avvio |
| Distribuzione oggi | sorgente/cartella progetto + APK | nessun canale ufficiale |

---

## 3. Cosa dice la v3 (in breve)

- **Capability contract**: `/casa` chiama `smart_home.list_devices`, non "Home Assistant". Il driver si sceglie in UI.
- **4 driver nativi** (IMAP/SMTP, CalDAV, HA REST, DocVault) + **client MCP aperto** + **cartella `backend/plugins/`**.
- **Multi-profilo leggero**: `owner_id` su tutte le tabelle personali + memory_v2; default `owner_id='default'` zero-frizione.
- **Segreti portabili**: AES-GCM/Fernet con chiave master (niente DPAPI-esclusivo).
- **Roadmap**: 0 (verifica APK reale) → 1 (domini su personas/agenti/memory_v2) → 2 (vault + verifica umana) → 2.5 (Share Intent Android) → 3 (capability + driver + UI plugin) → 4 (briefing + wearable).

---

## 4. Review critica della v3 (dubbi confermati e nuovi)

1. **Plugin folder + MCP = codice arbitrario.** Un plugin Python o un server MCP `stdio` gira coi pieni diritti dell'utente. La "permission boundary" non è applicabile dall'esterno. Per un progetto aperto serve: manifest firmato, prompt di fiducia all'installazione, MCP di default solo read-only.
2. **"IMAP universale" è ottimistico.** Outlook sta eliminando l'autenticazione basic (serve OAuth2); Gmail richiede 2FA per le app password; Google degrada CalDAV. I driver coprono bene Gmail/Aruba/iCloud/Proton/Nextcloud; OAuth va annunciato come caso avanzato.
3. **Multi-utente: "ready" ≠ "shipped".** `owner_id` nello schema da subito: sí. UI/auth multi-profilo: rinviare finché il singolo utente non è perfetto. Il caso d'uso attuale è uno.
4. **Anonimizzazione web in `/salute`**: va resa operativa (filtro PII) o la web_search va spenta in `local_only`.
5. **`.vault.key`**: documentarne il backup; perderla = perdere le credenziali. Non includerla nel backup ZIP di default.
6. **Test e versioning**: serve un IMAP/CalDAV mock per i driver, e un campo `manifest_version` per i plugin.

---

## 5. Modello freemium: base gratuita + add-on a pagamento

### 5.1 Divisione proposta free / paid

| Gratis (versione base = oggi, potenziata) | Add-on a pagamento |
| :--- | :--- |
| Chat multi-modello + cervello locale Strata | Driver **mail** (IMAP/SMTP + preset provider) |
| Memoria v2 + personas + agenti custom | Driver **calendar** (CalDAV) |
| 21 tool PC + approval | Driver **smart home** (HA REST, Shelly LAN, MQTT) |
| Web + meteo + voice + visione | Pack **MCP ecosystem** (client + catalogo preset) |
| **Vault locale per singolo utente** (referti, metriche, trend) | **Health pro**: import Health Connect / Apple Health / Garmin-Strava |
| APK + connessione Tailscale | **Family/multi-profilo** (più `owner_id` con auth) |
| Backup locale | Briefing pro / report periodici automatizzati |

Logica della divisione: **il nucleo "AI personale che sa tutto di me" resta gratuito e completo** (vault, memoria, agenti) — è la pubblicità e la buona fede del progetto. Si pagano i **connettori verso servizi terzi**, che sono anche la parte con costo di manutenzione reale per te: i provider cambiano (OAuth, API, formati), e l'add-on include gli aggiornamenti. Non vendi codice: vendi manutenzione.

### 5.2 Architettura del licensing (da progettare ora, attivare dopo)

- **`PluginRegistry` con campi di tier fin dalla Fase 3**: `manifest.json` dichiara `tier: "free" | "paid"`, `cap`, `version`. Lo schema costa poco ora; aggiungerlo dopo significa migrare tutti i plugin.
- **Licenze offline firmate**: file di licenza firmato con chiave privata dell'autore (Ed25519); l'app verifica la firma **offline** (niente phone-home, coerente con la privacy local-first). L'utente inserisce la chiave nella UI "Connessioni & Plugin" → sblocco.
- **Distribuzione add-on**: due opzioni concrete:
  - **Self-hosted**: repo tuo (anche su GitHub releases private) + chiave inserita in UI;
  - **Gumroad / Lemon Squeezy / Paddle**: gestiscono pagamento, IVA e license key con API di verifica — la via più realistica per uno sviluppatore solo, senza costruire un back office.
- **Niente DRM illusorio**: codice Python è modificabile. Accettalo. La protection realistic è: chiave + aggiornamenti automatici solo per licenze valide + supporto. Chi ruba il codice non riceve aggiornamenti né supporto: è il vero valore.

### 5.3 Pricing suggerito (ipotesi di partenza, da validare)

- **Acquisti una tantum per add-on** (es. 9–19 € l'uno), non abbonamento: il pubblico local-first odia le subscription e l'etica del progetto è anti-subscription.
- **Bundle "All Access"** (tutti gli add-on) a prezzo scontato (~40–50 € una tantum).
- **Family** come licenza una tantum con più `owner_id`.
- Gratis per sempre: nucleo + vault + memoria + tool PC. Promessa da mantenere: è il fondamento della fiducia open-core.

### 5.2 Rischi del modello open-core

- **Credibilità**: se la versione free viene deliberatamente ridotta, la community lo percepisce e il progetto muore. La free deve essere ottima.
- **Fuga degli add-on**: inevitabile in parte; prezzare di conseguenza (convenience, non imprigionamento).
- **Impegno di manutenzione**: ogni driver pagato è un impegno di aggiornamento (OAuth che scade, API che cambiano). Pochi driver, maintainable, meglio di molti.

---

## 6. Installer futuro: stato e piano

**Oggi: nessun installer.** Distribuzione = cartella progetto + `.venv` + APK. Per un prodotto freemium serve un installer vero.

### Opzioni

| Opzione | Pro | Contro | Verdetto |
| :--- | :--- | :--- | :--- |
| **Portable ZIP + launcher** (Python embedded) | zero admin, banale da fare, ottimo per dev/self-hoster | dimensione grande, niente integrazione OS | ✅ prima_release |
| **Inno Setup** (`OmniLocal-Setup.exe`) | standard Windows, scorciatoie, opzione "servizio", disinstallazione pulita | build più complessa, richiede test | ✅ release "normale" |
| **Docker compose** | per self-hoster/server | non è un installer desktop | supplementare |
| MSIX / Store | distribuzione pulita | sandbox ostile a tool PC/voice/local LLM | ❌ non adatto |

### Piano consigliato

1. **Portable ZIP** (subito, costo basso): app + backend + frontend build + Python embedded + dipendenze pinate. Prima esecuzione: wizard (porta, generazione token, hint Tailscale). È anche il formato di test per gli add-on.
2. **Inno Setup "OmniLocal Setup"** (quando c'è qualcosa da vendere): stessa sostanza del portable, con installazione guidata, opzione avvio automatico, e — punto chiave — **la UI "Connessioni & Plugin" dove le licenze sbloccano gli add-on**.
3. **Dimensione**: il stack ML pesa. Strategia: installer "core" leggero + download opzionale dei componenti ML (visione/OCR pesanti) al primo uso. L'utente free ottiene comunque chat+memoria+vault; i componenti pesanti sono opzionali.
4. **APK**: resta distribuzione separata (download diretto o Play Store). Il licensing valica anche lì (licence per add-on mobile in futuro).
5. **Aggiornamenti**: il portable/Inno include un checker versionale (git tag esistenti + `daily_publish.ps1` come canale di rilascio). Gli add-on paid ricevono aggiornamenti solo con licenza valida: è il incentivo naturale a comprare.

---

## 7. Roadmap integrata (tecnica + business)

| Fase | Tecnica | Business |
| :--- | :--- | :--- |
| 0 | Verifica reale bug APK (logcat) → fix mirato | — |
| 1 | Domini su personas/agenti/memory_v2, `owner_id`, pill UI, onboarding | definisce cosa è "base gratuita" |
| 2 | Vault + pipeline documenti + verifica umana + backup esteso | il valore free che affeziona |
| 2.5 | Share Intent Android | UX mobile |
| 3 | Capability + driver nativi + **PluginRegistry con campi tier/licenza + UI licenze** | **progettare il gating ora** (schema), vendere dopo |
| 4 | Briefing + import wearable | primi candidati paid (Health pro) |
| 5 | **Installer portable + Inno Setup + canale licenze (Gumroad/Lemon Squeezy o repo proprio)** | lancio commerciale: base free + add-on paid |

**Punto cruciale:** nella Fase 3 il PluginRegistry deve già avere `tier`, verifica firma licenza e UI di sblocco (anche se tutto è free). Retroattività = migrare tutti i plugin.

---

## 8. Decisioni da prendere

1. **Confermi la divisione free/paid** della sezione 5.1 (nucleo gratis, connettori a pagamento)?
2. **Pricing**: una tantum per add-on + bundle, come suggerito? O preferisci subscription?
3. **Canale licenze**: Gumroad/Lemon Squeezy (gestiscono pagamenti/IVA, API pronta) o repo self-hosted?
4. **Installer**: partiamo dal portable ZIP come formato di rilascio, Inno Setup quando si attiva la vendita?
5. **Prima cosa da costruire**: resto fedele alla roadmap (Fase 0/1), o vuoi prima lo scheletro installer portable per testare la distribuzione?

---

*Nota: questo report integra `personal_ai_os_spec_commento.md` (review v2) con la review v3 e l'ottica business/installer. La spec v3 originale non è stata modificata.*