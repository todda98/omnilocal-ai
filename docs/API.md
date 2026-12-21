# API

OmniLocal AI Server espone un'API REST/SSE/WebSocket locale usata dalla UI web,
dall'app desktop, dall'APK Android, dall'estensione browser e da client esterni.
Questa guida descrive autenticazione, endpoint principali, streaming, gateway
OpenAI-compatibile, errori e limiti. Lo schema completo e sempre aggiornato è
servito dal server stesso:

- `http://127.0.0.1:8000/docs` — Swagger UI interattiva
- `http://127.0.0.1:8000/redoc` — ReDoc
- `http://127.0.0.1:8000/openapi.json` — schema OpenAPI 3.1

> `/docs`, `/redoc` e `/openapi.json` sono pubblici e non richiedono token.
> L'OpenAPI dichiara titolo `OmniLocal AI Server`, versione prodotto da
> `backend/version.py`, tag di dominio e gli schemi di sicurezza `BearerAuth`,
> `OmniLocalToken` e `MediaTicket`. Gli endpoint protetti dichiarano `security`;
> le rotte esenti non lo dichiarano. Il comportamento dell'autenticazione resta
> nel middleware di `backend/main.py` e non dipende dallo schema OpenAPI.

## 1. URL base

| Uso | Base URL predefinito |
|---|---|
| Server locale | `http://127.0.0.1:8000` |
| Rete locale / Tailscale | `http://<host>:8000` o `https://<host>:8000` con TLS/Tailscale |
| Docker Compose | `http://127.0.0.1:8000` (bind loopback predefinito) |
| Desktop/APK | stesso server configurato nell'app |

La porta predefinita è `8000`; si cambia con `--port`, la variabile `PORT` o
`server_port` in `backend/config.json`. Il server ascolta su `127.0.0.1` o
`0.0.0.0` secondo `--host`/configurazione. Se l'host non è locale e non c'è un
token API, `run_server.py` rifiuta l'avvio (salvo override esplicito
`OMNILOCAL_INSECURE_LAN=1`, sconsigliato). In Docker il token è obbligatorio.
Per HTTPS usare `--https` oppure un reverse proxy TLS davanti al server.

## 2. Autenticazione

Il token API può essere configurato in due modi (precedenza all'ambiente):

1. variabile d'ambiente `OMNILOCAL_API_TOKEN`
2. campo `api_token` in `backend/config.json` (se manca, viene generato
   automaticamente al caricamento della configurazione)

Quando un token è configurato, tutte le rotte `/api/*` e `/v1/*` lo richiedono,
tranne le eccezioni elencate sotto. Sono accettate entrambe le forme:

```http
Authorization: Bearer <TOKEN>
```

```http
X-OmniLocal-Token: <TOKEN>
```

Esempio `curl`:

```bash
export BASE="http://127.0.0.1:8000"
export TOKEN="<TOKEN>"
curl -sS "$BASE/api/settings" -H "Authorization: Bearer $TOKEN"
curl -sS "$BASE/api/settings" -H "X-OmniLocal-Token: $TOKEN"
```

Esempio PowerShell:

```powershell
$base = "http://127.0.0.1:8000"
$token = (Get-Content backend\config.json | ConvertFrom-Json).api_token
Invoke-RestMethod -Uri "$base/api/settings" -Headers @{ "X-OmniLocal-Token" = $token }
```

Regole ed eccezioni:

- Se **nessun token** è configurato, l'API è aperta. È il comportamento previsto
  solo in locale/loopback: non esporre la porta senza token.
- Rotte esenti dal token: `GET /api/status`, `GET /api/download-apk`,
  `GET /api/version`, `GET /api/mesh/status`, `GET /api/local-token`,
  `GET /api/integrations/google/callback` e `GET /omnilocal-ai.apk`.
  Anche `/docs`, `/redoc` e `/openapi.json` sono pubblici.
- `POST /api/backup/restore` resta protetto dal token ma è esente dal blocco di
  manutenzione (serve proprio a ripristinare).
- `GET /api/media/file/{filename}` accetta anche un ticket HMAC breve
  (`?ticket=...`, emesso da `/api/media/ticket` o incluso nella galleria) oppure
  il token in query (`?token=...`) per i tag `<img>`/`<a>` che non possono
  inviare header. Preferire sempre header o ticket; non mettere il token in URL
  oltre il necessario.
- Le richieste `OPTIONS` (preflight CORS) non richiedono token.
- CORS: di default `*` (override restrittivo con `OMNILOCAL_CORS_ORIGINS`,
  es. `http://localhost:5173`). Con token obbligatorio un sito esterno non può
  leggere le rotte protette senza credenziali.
- In modalità worker (`OMNILOCAL_ROLE=worker`) valgono anche le restrizioni di
  `backend/worker_security.py`: consentite solo `/api/status`,
  `/api/system/gpu`, `/api/models/active`, `/api/media/models`, `/api/mesh/*` e
  `/ws/mesh/*`; le altre rotte `/api/*` e `/ws/*` rispondono `403`.

### `/api/local-token` (solo loopback)

`GET /api/local-token` permette alla UI servita dal server stesso di recuperare
automaticamente il token al primo avvio. Risponde **solo** a connessioni da
loopback (`127.0.0.1`, `::1`, `localhost`) e rifiuta con `403` origini browser
diverse da loopback. Non è raggiungibile da LAN/Tailscale.

```bash
curl -sS http://127.0.0.1:8000/api/local-token
# {"token":"..."}
```

Risposte: `200 {"token": "..."}`, `403` se client non loopback o `Origin` non
consentito, `404` se non c'è alcun token configurato. Non usare questo endpoint
da remoto e non registrare il token nei log.

## 3. Endpoint REST per dominio

Lo schema `/openapi.json` elenca tutte le rotte con parametri e modelli. Le
famiglie principali sono:

### Sistema e configurazione (`System`, tag `Sistema`)

| Metodo e percorso | Uso |
|---|---|
| `GET /api/status` | Stato server, motore LLM, GPU, migrazioni, manutenzione, `auth_required` (esente da token) |
| `GET /api/local-token` | Token per la UI locale (solo loopback) |
| `GET /api/system/config`, `POST /api/system/config` | Configurazione consentita (whitelist) |
| `GET /api/system/gpu`, `/api/system/network`, `/api/system/check-cli`, `/api/system/models-scan` | Telemetria e diagnostica di sistema |
| `GET /api/settings`, `POST /api/settings` | Impostazioni UI (segreti esclusi dalle risposte) |
| `GET /api/providers/status`, `/api/providers/discover`, `POST /api/providers/test`, `POST /api/providers/select` | Provider LLM locali/esterni |
| `GET/POST/PUT/DELETE /api/personas...` | Persona e profili di dominio |
| `GET /api/licensing`, `GET /api/search`, `GET /api/stats/activity`, `GET /api/stats/resources`, `POST /api/stats/usage` | Licenza, ricerca web e statistiche |
| `GET /api/version`, `GET /api/download-apk`, `GET /omnilocal-ai.apk` | Metadati e download APK (senza token) |
| `GET /api/diag/requests` | Ultime richieste in memoria (ring buffer, protetto da token) |

### Modelli (`Modelli`)

`GET /api/models`, `GET /api/models/active`, `POST /api/models/load`,
`POST /api/models/unload`, `GET /api/models/discover`, `GET /api/models/catalog`,
`GET /api/models/hub/detail`, `GET /api/models/hub/files`,
`GET /api/models/download/status`, `POST /api/models/download`,
`POST /api/models/download/cancel`, `GET/POST /api/models/download/dirs`,
`GET /api/smart-route`, e installazione/stato engine:
`GET/POST /api/engines/llama/...`, `GET/POST /api/engines/media/...`.

### Chat, conversazioni e memoria (`Chat`)

| Metodo e percorso | Uso |
|---|---|
| `GET/POST /api/conversations` | Elenco e creazione conversazioni |
| `GET/PATCH/DELETE /api/conversations/{conv_id}` | Dettaglio, modifica, cancellazione |
| `POST /api/conversations/{conv_id}/chat` | Messaggio chat in streaming SSE (vedi §5) |
| `POST /api/conversations/{conv_id}/stop` | Interrompe la generazione attiva |
| `POST /api/conversations/{conv_id}/compact` | Compatta il contesto |
| `DELETE /api/conversations/{conv_id}/messages/{msg_id}` | Elimina un messaggio e i successivi |
| `PUT /api/conversations/{conv_id}/project` | Associa la conversazione a un progetto |
| `GET/POST/PUT/DELETE /api/memories...` | Memoria classica e Memoria v2 (`/api/memories/v2/...`) |

### Media (`Media`)

`POST /api/media/generate` (prompt, `model_id`, `aspect_ratio`, `seed`,
`input_image`, `mask_image`, LoRA), `GET /api/media/status`,
`GET /api/media/jobs/{job_id}`, `POST /api/media/cancel`,
`GET /api/media/gallery`, `DELETE /api/media/gallery/{img_id}`,
`GET /api/media/file/{filename}` (ticket o token), `POST /api/media/ticket`,
`GET /api/media/models`, `GET /api/media/loras`,
`POST /api/media/custom-models`, `POST /api/media/enhance-prompt`.

### Voce (`Voce`)

`GET /api/voice/status`, `POST /api/voice/warmup`, `GET /api/voice/languages`,
`GET /api/voice/voices`, `GET /api/voice/styles`, `POST /api/voice/tts`,
`POST /api/voice/stt`, `GET/POST /api/voice/custom-voices`,
`POST /api/voice/custom-voices/from-url`, `PUT/DELETE /api/voice/custom-voices/{voice_id}`,
`GET /api/voice/custom-voices/{voice_id}/sample`, `GET /api/voice/manage`,
`POST /api/voice/visibility`, e i controlli Qwen3/Omni/LuxTTS
(`/api/voice/qwen3/...`, `/api/voice/omni/...`, `/api/voice/luxtts/...`).
Il WebSocket live è descritto in §7.

### Progetti e workspace (`Progetti`)

`GET/POST /api/projects`, `DELETE /api/projects/{project_id}`,
`POST /api/projects/{project_id}/favorite`, `GET /api/projects/{project_id}/tree`,
`GET /api/projects/{project_id}/file`, `GET/POST /api/projects/{project_id}/chat`,
`POST /api/extension/clip`, `GET /api/extension/latest`,
`GET /api/workspace/file`, `GET /api/workspace/raw/{rel_path}`,
`GET /api/workspace/recent`.

### Agenti e loop agente (`Agenti`, `Loop agente`)

`GET/POST /api/agents`, `GET/PUT/DELETE /api/agents/{agent_id}`,
`POST /api/agents/{agent_id}/run`, `POST /api/agents/{agent_id}/chat`,
`GET /api/agents/runs`, `DELETE /api/agents/runs`, `GET /api/agents/interactions`,
`GET /api/agents/notifications`, `GET /api/agents/{agent_id}/messages`,
`POST /api/agents/{agent_id}/read`, `DELETE /api/agents/{agent_id}/messages`.
Loop: `GET /api/agent/capabilities`, `/api/agent/commands`, `/api/agent/tasks`,
`POST /api/agent/tasks/{task_id}/kill`, `/api/agent/widget/launch`,
`/api/agent/computer/stop`, `/api/agent/approve/{call_id}`,
`GET /api/agent/approvals/pending`, `POST /api/agent/approvals/clear-session`,
`GET /api/loop/latest`, `POST /api/loop/reply`.

### Estensioni, integrazioni, mesh, backup

- Estensioni: `GET /api/extensions/overview`, plugin
  (`install-starter`, `create`, `{plugin_dir}/toggle`, `DELETE {plugin_dir}`),
  skill (`GET/POST/DELETE /api/extensions/skills...`, `POST .../import`),
  regole (`POST /api/extensions/rules`, `DELETE .../{filename}`), hook
  (`POST /api/extensions/hooks`, `DELETE .../{hook_id}`).
- Integrazioni: `GET /api/integrations/overview`; account email
  (`/api/integrations/email/accounts...`); Google OAuth
  (`client-config`, `auth-start`, `callback`, `exchange`, account test/update/delete);
  health (`summary`, `records`, `import`, `sync`); MCP server e app
  (`/api/integrations/mcp/...`).
- Mesh: `GET /api/mesh/status`, `GET /api/mesh/peers`,
  `POST /api/mesh/worker/start`, `POST /api/mesh/worker/stop`,
  `POST /api/mesh/dispatch`, `POST /api/mesh/relay/forward`; WebSocket
  `/ws/mesh/worker`.
- Backup: `GET /api/backup/export` restituisce uno zip; `POST /api/backup/restore`
  riceve lo zip grezzo nel body (`Content-Type: application/zip`) con query
  `mode=auto|data_only|data_and_config`. Vedi [`MIGRATION.md`](MIGRATION.md).

### Personal OS, formazione e app

- Personal OS: `/api/pantry/...` (items, shopping, import, drafts, overview,
  alerts), `/api/finance/...` (accounts, categories, transactions, budgets,
  recurring, holdings, overview, import/analyze/preview),
  `/api/programs/...` (programmi, discover, run, runs).
- Formazione: `GET /api/training/status`, `PATCH /api/training/settings`,
  `GET/POST/PATCH/DELETE /api/training/examples...`,
  `POST /api/training/dataset/build`, `POST /api/training/train`,
  `GET /api/training/runs`, `POST /api/training/activate|deactivate`.
- App: `GET/PUT /api/apps/{app_id}/state`, `GET /api/apps/expense-tracker/summary`,
  `POST /api/apps/expense-tracker/history`, `POST /api/apps/expense-tracker/quotes`,
  `GET /api/apps/factory/apps`, `POST /api/apps/factory/create`,
  `POST /api/apps/factory/{slug}/files`.

## 4. Formato errori REST

Gli errori REST standard hanno corpo JSON:

```json
{"detail": "Messaggio di errore"}
```

Gli errori di validazione FastAPI rispondono `422` con la struttura standard
`{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`. Il gateway OpenAI
usa invece il formato OpenAI descritto in §6.

| Codice | Significato in OmniLocal |
|---|---|
| `400` | Parametri o JSON non validi, file vuoto/non supportato, operazione non consentita |
| `401` | Token mancante o non valido su rotta protetta |
| `403` | Rotta disabilitata in modalità worker, `/api/local-token` da non loopback o `Origin` non consentito, ticket/path non valido |
| `404` | Risorsa o endpoint `api/*` inesistente (le rotte `/api/*` sconosciute non cadono nella SPA) |
| `413` | Payload troppo grande: backup export/restore (max 300 MB compresso, 600 MB decompresso), stato app (max 20 MiB), import health (max 80 MB) e altri limiti espliciti |
| `409` | Conflitto: stato app con revisione obsoleta, motore media occupato (`media_busy`), backup/ripristino non compatibile o migrazione non supportata |
| `422` | Validazione dello schema richiesta |
| `429` | **Non emesso**: non c'è un rate limiter applicativo (vedi §8) |
| `502` / `504` | Errore o timeout di un motore/upstream (gateway LLM/immagini) |
| `503` | Servizio in manutenzione (ripristino DB in corso), motore/modello non pronto o worker non disponibile |

In manutenzione, tutte le rotte `/api/*` tranne `/api/status` e
`/api/backup/restore` rispondono `503`:

```json
{"detail": "Servizio in manutenzione: ripristino database in corso. Riprova tra poco.", "maintenance": {...}}
```

## 5. Streaming SSE della chat

`POST /api/conversations/{conv_id}/chat` (e
`POST /api/projects/{project_id}/chat` per la chat di progetto) risponde con
`Content-Type: text/event-stream`. Ogni evento è una riga `data: <JSON>` seguita
da una riga vuota; non viene usato il campo `event:`. Il client legge i JSON
nell'ordine in cui arrivano.

Corpo richiesta (`ChatMessageRequest`):

```json
{
  "message": "Ciao, chi sei?",
  "model": null,
  "system_prompt": null,
  "web_search": null,
  "agent_mode": null,
  "agent_access_level": null,
  "pc_control": null,
  "reasoning_effort": "medium",
  "voice_mode": false,
  "language": "it",
  "owner_id": "default",
  "attachments": []
}
```

Solo `message` è obbligatorio; gli altri campi ereditano impostazioni/persona.

Tipi di evento:

| `type` | Campi principali | Significato |
|---|---|---|
| `status` | `message` | Avanzamento (ricerca web, agente, sintesi vocale, ecc.) |
| `reasoning` | `delta` | Frammento di ragionamento interno |
| `content` | `delta` | Frammento di testo visibile della risposta |
| `context_compacted` | `info` | Contesto compattato durante il turno |
| `memory_saved` | — | Memoria salvata in background |
| `tts` | `wav_b64`, `text` | Audio WAV sintetizzato per `voice_mode` |
| `done` | `content`, `reasoning`, `tool_events`, `plan_steps`, `telemetry`, `model`, `agent_meta`, `saved_memories`, `compaction_info` | Evento finale del turno |

Esempio di flusso:

```text
data: {"type":"status","message":"Elaborazione richiesta..."}

data: {"type":"reasoning","delta":"..."}

data: {"type":"content","delta":"Ciao! Sono "}

data: {"type":"content","delta":"OmniLocal."}

data: {"type":"done","content":"Ciao! Sono OmniLocal.","reasoning":"","tool_events":[],"plan_steps":[],"telemetry":{},"model":"...","agent_meta":null,"saved_memories":[],"compaction_info":null}
```

Se la connessione cade, il server continua la generazione e salva il turno;
solo `POST /api/conversations/{conv_id}/stop` cancella il task. Una nuova
richiesta di chat sulla stessa conversazione annulla la generazione precedente.
Per conversazioni inesistenti si ottiene `404`; senza token `401`.

Esempio `curl` (streaming):

```bash
curl -sS -N -X POST "$BASE/api/conversations/$CONV_ID/chat" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message":"Ciao","voice_mode":false}'
```

Esempio PowerShell:

```powershell
$body = @{ message = "Ciao"; voice_mode = $false } | ConvertTo-Json -Compress
curl.exe -sS -N -X POST "$base/api/conversations/$convId/chat" `
  -H "Authorization: Bearer $token" `
  -H "Content-Type: application/json" `
  --data-binary $body
```

## 6. Gateway OpenAI-compatibile

Il gateway permette di usare OmniLocal come drop-in replacement dell'API
OpenAI. Auth: `Authorization: Bearer <TOKEN>` oppure `X-OmniLocal-Token`;
se non c'è token configurato il gateway è aperto (come `/api/*`). In caso di
errore il corpo è nel formato OpenAI:

```json
{"error": {"message": "...", "type": "authentication_error", "code": null}}
```

### `GET /v1/models`

Restituisce i modelli utilizzabili: il modello attivo del target LLM corrente e
il modello immagine predefinito `FLUX.2-klein-9B`.

```json
{
  "object": "list",
  "data": [
    {"id": "<modello-attivo>", "object": "model", "created": 0, "owned_by": "omnilocal"},
    {"id": "FLUX.2-klein-9B", "object": "model", "created": 0, "owned_by": "omnilocal"}
  ]
}
```

### `POST /v1/chat/completions`

Campi acceptati: `model` (opzionale; se assente usa il target attivo),
`messages` (obbligatorio, non vuoto: `[{"role": "...", "content": "..."}]`),
`stream` (default `false`), `temperature`, `max_tokens`. I contenuti possono
essere stringa o parti multimodali compatibili OpenAI. La richiesta viene
inoltrata al provider/target attivo (llama.cpp locale, Strata o API esterna).

- `stream=false`: risposta JSON OpenAI dell'upstream (timeout 300 s).
- `stream=true`: `Content-Type: text/event-stream`, pass-through dei chunk SSE
  OpenAI (`choices[].delta`, `usage` quando disponibile) terminato da
  `data: [DONE]`. In caso di errore upstream lo stream emette
  `{"error": {...}}` e poi `[DONE]`.
- Errori: `400` body/parametri non validi, `401` token errato, `409` conflitto
  motore media, `502` upstream non raggiungibile/risposta non valida, `503`
  motore LLM locale non pronto o provider non configurato/`504` timeout upstream.

```bash
curl -sS "$BASE/v1/chat/completions" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Ciao"}],"stream":false}'
```

```powershell
$chat = @{ messages = @(@{ role = "user"; content = "Ciao" }); stream = $false } |
  ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri "$base/v1/chat/completions" `
  -Headers @{ "Authorization" = "Bearer $token" } `
  -ContentType "application/json" -Body $chat
```

### `POST /v1/images/generations`

Generazione immagine sincrona sul motore media locale (attende il job fino a un
massimo di 600 s). Campi:

| Campo | Default | Note |
|---|---|---|
| `prompt` | obbligatorio | Testo della generazione |
| `model` | `FLUX.2-klein-9B` | Modello immagine locale; `omnilocal-image` alias del default |
| `size` | `1024x1024` | Mappata al rapporto d'aspetto più vicino tra `1:1`, `16:9`, `9:16`, `4:3`, `3:4` |
| `n` | `1` | Limitato a 1–4 immagini |
| `response_format` | `b64_json` | `b64_json` oppure `url` |
| `seed` | assente | Seed iniziale; per `n>1` viene incrementato |
| `style`, `quality` | — | Accettati per compatibilità, ignorati dal motore locale |

```json
{
  "created": 0,
  "data": [
    {"revised_prompt": "...", "b64_json": "..."}
  ]
}
```

Con `response_format=url` la voce contiene `url` con ticket HMAC breve per
`/api/media/file/...`. Errori specifici: `400` prompt mancante/parametri o
modello sconosciuto (`code: model_not_found`), `401` token non valido, `409`
motore occupato (`media_busy`), `502` errore generazione/upstream, `504`
timeout (`media_timeout`); client disconnesso annullato con `499`.

```bash
curl -sS "$BASE/v1/images/generations" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"un faro al tramonto","size":"1024x1024","n":1,"response_format":"b64_json"}'
```

## 7. WebSocket

I WebSocket non compaiono in `/openapi.json` perché FastAPI non li include nello
schema; i protocolli sono:

- `WS /api/voice/ws` — voce live per turni. Primo messaggio JSON
  `{"type":"auth","token":"<TOKEN>"}` (richiesto solo se il server ha un token);
  poi il server invia `{"type":"ready"}`. Il client invia `start` (con `mime` e
  `turn_id` opzionale), chunk binari audio, `end`; riceve `token`, `result`,
  chunk binari WAV e `turn_done`. Sono previsti `busy` (coda piena: 1 turno in
  corso + 1 in attesa), `error` con `code: "audio_too_large"` oltre 8 MiB e
  `cancel`/`cancelled`. Handshake non valido o token errato chiudono con codice
  `1008`.
- `WS /ws/mesh/worker` — registrazione di un worker mesh sul relay (messaggi
  JSON firmati; richiede configurazione mesh e non è un endpoint per client
  generici). In modalità worker isolata è tra le poche rotte consentite.

## 8. Limiti, rate e worker

- **Rate limiting**: non c'è un rate limiter applicativo e il server non emette
  `429`. Il controllo dell'abuso è demandato a loopback/Tailscale, token e
  reverse proxy. Non assumere quote per-minuto.
- **Worker/processi**: `run_server.py` avvia un solo processo uvicorn (nessun
  `--workers`). Lo stato in memoria (task chat, job media, ring buffer
  diagnostica, cache worker) non è condiviso tra processi: non usare più worker
  uvicorn sullo stesso database. Per la modalità isolata usare
  `OMNILOCAL_ROLE=worker` e le relative variabili (`OMNILOCAL_WORKER_MODE`,
  `OMNILOCAL_WORKER_ALLOWED_MODELS`).
- **Payload e dimensioni**: backup export/restore max 300 MB compresso e 600 MB
  decompresso; import health max 80 MB; stato app max 20 MiB; file App Factory
  max 1 MB ciascuno e 5 MB totali; clip voce custom max 60 MB; buffer audio
  WebSocket voce max 8 MiB; generazione immagine `n` 1–4.
- **Tempi**: gateway chat 300 s; gateway immagini attende il job fino a 600 s;
  polling interno dei job media con retention limitata (usare
  `/api/media/jobs/{job_id}` o `/api/media/status`).
- **Manutenzione**: durante il ripristino DB le rotte `/api/*` sono in `503`
  (esclusi `/api/status` e `/api/backup/restore`).
- **Modalità worker**: rotte consentite solo verso `status`, GPU, modelli attivi,
  modelli media e mesh; tutte le altre `/api/*` e `/ws/*` rispondono `403`.
- **Debug**: `/api/diag/requests` conserva in memoria gli ultimi 1000 hit
  (metodo, path, stato, origine, client, UA) ed è protetto dal token.

## 9. Esempi rapidi

Ottenere il token in locale (loopback) e verificare lo stato:

```powershell
$base = "http://127.0.0.1:8000"
$token = (Invoke-RestMethod -Uri "$base/api/local-token").token
$headers = @{ "X-OmniLocal-Token" = $token }
Invoke-RestMethod -Uri "$base/api/status" | ConvertTo-Json -Depth 4
Invoke-RestMethod -Uri "$base/api/models/active" -Headers $headers | ConvertTo-Json -Depth 4
Invoke-RestMethod -Uri "$base/v1/models" -Headers $headers | ConvertTo-Json -Depth 4
```

```bash
BASE="http://127.0.0.1:8000"
TOKEN=$(curl -sS "$BASE/api/local-token" | python -c "import sys,json; print(json.load(sys.stdin)['token'])")
curl -sS "$BASE/api/status"
curl -sS "$BASE/api/models/active" -H "X-OmniLocal-Token: $TOKEN"
curl -sS "$BASE/v1/models" -H "Authorization: Bearer $TOKEN"
```

Verifica errori senza token:

```bash
curl.exe -s -o NUL -w "senza token: %{http_code}\n" http://127.0.0.1:8000/api/system/config
# 401
curl.exe -s -o NUL -w "con token:   %{http_code}\n" -H "X-OmniLocal-Token: $TOKEN" http://127.0.0.1:8000/api/system/config
# 200
```

Per la risoluzione dei problemi di avvio, porta occupata o token non accettato
vedi [`FAILURE_MODES.md`](FAILURE_MODES.md); per versioning e release vedi
[`VERSIONING.md`](VERSIONING.md) e [`RELEASING.md`](RELEASING.md).

> Nota operativa: non inserire token, chiavi API o hostname Tailscale reali nei
> documenti, negli screenshot o negli esempi condivisi; i valori qui mostrati
> sono segnaposto (`<TOKEN>`, `$TOKEN`, `$base`).
