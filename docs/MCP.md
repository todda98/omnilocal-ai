# MCP (Model Context Protocol)

OmniLocal AI integra server **MCP** esterni: il backend apre una sessione verso il server, ne scopre i tool e li mette a disposizione degli agenti autorizzati. I server MCP sono **server esterni**: eseguono codice e possono usare la rete, quindi vanno trattati come componenti di cui fidarsi esplicitamente.

Riferimenti nel codice: `backend/mcp_client.py` (client e sicurezza), `backend/routers/integrations.py` (API), `frontend/src/components/ConnectionsSection.tsx` (configurazione), `frontend/src/components/McpAppFrame.tsx` (MCP Apps), `backend/pc_agent.py` (approvazione ed esecuzione).

## Trasporti supportati

| Trasporto | Configurazione | Comportamento |
|---|---|---|
| `stdio` | `command`, `args`, `env` | Avvia un processo locale (es. `npx`, `uvx`, `python`). Non usa una shell; gli argomenti sono passati come lista. |
| `http` | `url`, `headers` | Usa Streamable HTTP (`streamable_http_client`); se la connessione fallisce, riprova automaticamente con SSE. Un URL che termina con `/sse` viene gestito direttamente come SSE. |
| `sse` | `url`, `headers` | Usa SSE (`sse_client`). |

Note operative:

- **Timeout:** ogni inizializzazione/chiamata ha un limite di **25 secondi** (`MCP_TIMEOUT_SEC` in `backend/mcp_client.py`). Le chiamate lunghe falliscono con errore.
- **Sessioni:** la sincronizzazione e ogni esecuzione aprono una nuova sessione verso il server MCP; non c'è una connessione persistente.
- **Sincronizzazione:** dopo aver salvato un server, premi **Test & Scopri** (o chiama `POST /api/integrations/mcp/servers/{id}/sync`) per scaricare i tool. Se la scoperta fallisce, lo stato e l'errore sono visibili nel server (`last_status`, `last_error`) e restano i tool precedentemente sincronizzati.
- **Nomi dei tool:** ogni tool viene esposto come `mcp__<server>__<tool>` (slug di massimo 14 e 38 caratteri). I nomi troncati che collidono vengono deduplicati.

### Preset inclusi nell'interfaccia

I preset servono solo a precompilare il modulo; non aggiungono fiducia né garanzie sul server.

| Preset | Trasporto | Comando/URL precompilato |
|---|---|---|
| Home Assistant | `http` | `http://homeassistant.local:8123/mcp_server/sse` con header `Authorization: Bearer ...` |
| Google Calendar | `stdio` | `npx -y @cocal/google-calendar-mcp` |
| Cartella Locale Extra | `stdio` | `npx -y @modelcontextprotocol/server-filesystem C:\Users\Public` |
| MCP Locale Custom | `stdio` | `uvx mcp-server-sqlite --db-path dati.db` |
| MCP Remoto Custom | `http` | `http://127.0.0.1:3000/mcp` |

Controlla comando, URL, argomenti e variabili prima di attivare un preset.

## Configurazione

### Dalla UI

1. Apri **Impostazioni → Connessioni** e seleziona la tab **Server MCP & App**.
2. Usa **Aggiungi MCP** e scegli un preset o il tipo custom:
   - **Locale (stdio: npx / uvx / python)**: `command`, `args` ed eventuale `env` JSON;
   - **Remoto (Streamable HTTP / fallback SSE)** oppure **Remoto (SSE esplicito)**: `url` ed eventuali `headers` JSON;
   - scegli **Sola lettura (consigliato)** e i domini autorizzati;
   - premi **Salva e Scopri Tool**.
3. Sulla card del server premi **Test & Scopri** per sincronizzare i tool. Da qui puoi anche attivare/disattivare il server, cambiare la modalità di scrittura e i domini.
4. Apri una chat con un agente il cui dominio è autorizzato: i tool compaiono solo se il server è abilitato, ha tool sincronizzati e il profilo non ha `local_only` attivo.

### Import/export `mcp_config.json`

- **Importa mcp_config.json** accetta il formato standard `{"mcpServers": { ... }}` (è accettata anche la chiave `servers`). I server con lo stesso nome vengono aggiornati; le voci senza `command` né URL vengono saltate.
- **Esporta JSON** copia negli appunti il formato `mcpServers`. I valori di `env` e `headers` **non** vengono mai esportati in chiaro: le chiavi `env` diventano `${CHIAVE}`, i valori degli header diventano `<INSERISCI_VALORE>`. Lo stesso vale per la risposta dell'API di elenco server, che espone solo `env_keys` e `header_keys`.
- **Attenzione ai segnaposto:** l'import non risolve `${CHIAVE}` né sostituisce `<INSERISCI_VALORE>`. Se reimporti un file esportato, inserisci i valori reali prima di importare (o aggiornali dal modulo), altrimenti il server riceverà quelle stringhe letterali. Lo scenario è verificato in `backend/tests/test_extensions_mcp2_memory.py`.
- La configurazione vive nel database SQLite in `DATA_DIR`; `env` e `headers` sono cifrati nel database. Non condividere il database, i backup o `config.json` con altri.

### Esempio JSON completo

```json
{
  "mcpServers": {
    "documenti": {
      "transport": "stdio",
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\Users\\Public\\Documenti"],
      "env": {"MCP_DEBUG": "0"},
      "allowed_domains": ["global", "work"],
      "read_only": true,
      "enabled": true
    },
    "casa": {
      "transport": "http",
      "url": "http://homeassistant.local:8123/mcp_server/sse",
      "headers": {"Authorization": "Bearer INSERISCI_TOKEN"},
      "allowed_domains": ["home"],
      "read_only": true,
      "enabled": true
    }
  }
}
```

### Campi di configurazione

| Campo | Tipo | Default | Significato |
|---|---|---|---|
| `name` | stringa | obbligatorio nella UI/API; nel JSON è la chiave sotto `mcpServers` | Nome leggibile del server. |
| `transport` | `stdio` \| `http` \| `sse` | `stdio` via API; nell'import derivato da `command`/`url` | Trasporto MCP. |
| `command` | stringa | `""` | Eseguibile per `stdio`. Obbligatorio se `transport` è `stdio`. |
| `args` | lista di stringhe | `[]` | Argomenti passati al comando `stdio`. |
| `url` | stringa | `""` | URL per `http`/`sse`. Obbligatorio per i trasporti remoti. In import sono accettati anche `serverUrl` e `httpUrl`. |
| `env` | oggetto chiave-valore | `{}` | Variabili d'ambiente esplicite per il server `stdio`; cifrate a riposo. |
| `headers` | oggetto chiave-valore | `{}` | Header HTTP per `http`/`sse` (es. `Authorization`); cifrati a riposo. |
| `allowed_domains` | lista di stringhe | `["*"]` | Domini/agenti autorizzati; `*` o `all` consentono tutti. |
| `read_only` | booleano | `true` | Blocca i tool classificati come mutativi. |
| `enabled` | booleano | `true` | Se disattivato, i tool non vengono passati agli agenti. |
| `id` | stringa | generato | Identificativo interno; valorizzato per aggiornare un server esistente via API (`PATCH` accetta solo `enabled`, `read_only`, `allowed_domains`). |
| `owner_id` | stringa | `default` | Separazione dei profili/owner. |

I campi `last_status`, `last_error`, `last_sync_at`, `tools`, `env_keys`, `header_keys`, `has_env`, `has_headers` sono restituiti dall'API ma non si impostano manualmente.

### API MCP

Tutte le rotte sono in `backend/routers/integrations.py`:

- `GET /api/integrations/mcp/servers` — preset e server configurati (senza segreti).
- `POST /api/integrations/mcp/servers` — crea/aggiorna un server.
- `POST /api/integrations/mcp/servers/{id}/sync` — testa la connessione e scopre i tool.
- `PATCH /api/integrations/mcp/servers/{id}` — `enabled`, `read_only`, `allowed_domains`.
- `DELETE /api/integrations/mcp/servers/{id}` — elimina il server.
- `POST /api/integrations/mcp/import-config` — importa `mcp_config.json`.
- `GET /api/integrations/mcp/export-config` — esporta senza segreti in chiaro.
- `GET /api/integrations/mcp/apps`, `GET /api/integrations/mcp/apps/resource`, `POST /api/integrations/mcp/apps/call` — MCP Apps e bridge JSON-RPC.

## Domini e allowlist

Ogni server dichiara `allowed_domains` (confronto in minuscolo; `*` o `all` = tutti). I domini usati dalla UI sono `mail`, `home`, `health`, `fitness`, `work`, `dev` e `*`; l'elenco è in `frontend/src/components/ConnectionsSection.tsx`.

- Un agente di un dominio non autorizzato **non vede** i tool del server (`get_mcp_tools_for_domain`).
- Se un tool viene comunque invocato con un dominio non autorizzato (es. chiamata diretta o tool rimasto in una conversazione), l'esecuzione viene rifiutata con un errore esplicito (`execute_mcp_tool`).
- L'allowlist è una separazione per **dominio/agente**, non un'autenticazione: un server autorizzato per `*` è disponibile in tutti i domini.

## Tool read-only e mutativi

### Classificazione

Al momento della sincronizzazione ogni tool viene classificato con `is_mutative_mcp_tool(raw_name, readOnlyHint)`:

1. se l'annotazione MCP `readOnlyHint` è `false` → **mutativo**;
2. se `readOnlyHint` è `true` e il nome non contiene verbi mutativi → **non mutativo**;
3. altrimenti decide il nome: è considerato mutativo se contiene `send`, `write`, `edit`, `delete`, `remove`, `drop`, `create`, `insert`, `update`, `post`, `put`, `patch`, `set`, `turn`, `toggle`, `execute`, `run`, `trigger`, `reply`, `move`, `archive`, `trash`, `modify`, `start`, `stop`, `call_service` (anche all'interno di nomi con `_` o `-`).

Il risultato è salvato nel campo `mutative` del tool. Non è una garanzia perfetta: un tool senza annotazioni e con un nome non riconoscibile può essere classificato come non mutativo. Per questo si consiglia `read_only: true` sui server che non devono modificare dati.

### Server `read_only: true`

- I tool non mutativi funzionano normalmente.
- I tool mutativi vengono **bloccati a runtime** con un errore che invita a disattivare **Sola lettura** nelle Impostazioni: nessuna chiamata arriva al server.
- Il blocco vale sia per le chiamate dirette dei tool sia per il wrapper lazy `mcp_call_tool` e per il bridge MCP Apps.

### Server `read_only: false` e approvazione

Con `read_only: false` i tool mutativi sono eseguibili ma l'agente deve ottenere una conferma umana:

- `backend/pc_agent.py::_requires_human_approval` chiede approvazione per i tool MCP mutativi, sia chiamati direttamente (`mcp__server__tool`) sia tramite il wrapper lazy `mcp_call_tool` (viene controllato il tool interno).
- L'evento SSE `tool_approval_required` arriva alla UI; la decisione si invia a `POST /api/agent/approve/{call_id}`. In alternativa la UI può approvare per la sessione (`session_approved`) o l'agente/automazione può avere l'auto-approvazione attiva (`auto_approve_tools`/`skip_approval`), che salta la conferma.
- I tool non mutativi e i server `read_only: true` non generano richieste di approvazione.

> **MCP Apps e approvazione:** il bridge delle MCP App (`/api/integrations/mcp/apps/call`) rispetta `read_only` ma **non** passa da `tool_approval`. Un server con `read_only: false` che espone un'app può quindi eseguire tool mutativi visibili all'app senza la finestra di conferma. Usa `read_only: true` o server fidati quando abiliti le MCP Apps.

## Lazy schema

Per non inviare al modello locale tutti gli schemi JSON, OmniLocal può usare due meta-tool:

- `mcp_get_tool_schema(tool_name)` restituisce descrizione, server, `read_only`, `mutative` e parametri del tool;
- `mcp_call_tool(tool_name, arguments)` esegue il tool con gli argomenti conformi allo schema.

Comportamento (`MCP_LAZY_THRESHOLD = 6`):

- la modalità si sceglie in **Impostazioni → Connessioni**, campo **Caricamento Lazy degli schemi MCP** (`mcp_lazy_tools`: `auto` predefinito, `on`, `off`);
- `auto`: lazy solo se i tool MCP visibili al modello sono **più di 6**;
- `on`: lazy se c'è almeno un tool MCP;
- `off`: tutti gli schemi completi vengono inviati al modello.

In modalità lazy al modello viene aggiunto un indice testuale con al massimo 80 tool. I tool con visibilità `["app"]` non sono mostrati al modello e non compaiono nell'indice. Se il modello chiama direttamente un tool non presente in modalità lazy, il server risponde che il tool non è noto: deve prima leggere lo schema. L'approvazione dei tool mutativi resta attiva anche in modalità lazy.

## MCP Apps (`ui://`)

Un server può esporre una UI dichiarando sul tool `_meta.ui.resourceUri` (o il formato legacy `_meta["ui/resourceUri"]`) con URI `ui://...`; `_meta.ui.visibility` può valere `["model"]`, `["app"]` o entrambi (default `["model", "app"]`).

- La risorsa viene letta con `read_resource` dal server e deve contenere testo HTML; limite massimo **10 MiB** (`MAX_MCP_APP_HTML_BYTES`).
- La UI la mostra in `McpAppFrame` tramite `<iframe srcDoc>` con `sandbox="allow-scripts allow-forms"` (senza `allow-same-origin`), `referrerPolicy="no-referrer"`. Il contenuto del server è considerato **non fidato**.
- Il bridge JSON-RPC 2.0 accetta: `ui/initialize`, `ui/notifications/initialized`, `ui/size-changed`, `ui/open-link` (solo http/https), `ui/message` e `tools/call`. `tools/call` può chiamare solo tool dello stesso server con visibilità `app` e rispetta `read_only`.
- Il campo `csp` restituito dalla risorsa non viene applicato come header dall'iframe in questa versione: la protezione si basa sul sandbox dell'iframe e sullo stesso bridge.
- Le MCP App non ricevono il token API di OmniLocal; il bridge passa dal backend.

## Sicurezza

- **Fiducia nel server:** un server MCP è codice che gira con i permessi del tuo utente. Un server compromesso può leggere/scrivere file accessibili, usare la rete e chiamare altri processi. Installa solo server locali o di fornitori verificati.
- **Supply chain:** preset come `npx -y ...` e `uvx ...` scaricano ed eseguono pacchetti. Verifica il pacchetto e la versione, evita comandi che eseguono script non ispezionati.
- **Prompt injection:** descrizioni, risultati dei tool e contenuto delle risorse MCP possono contenere istruzioni malevole. Il modello può essere indotto a chiamare tool mutativi o a rivelare dati; usa `read_only: true` e domini ristretti come difesa predefinita.
- **Segreti:** `env` e `headers` sono cifrati a riposo con il vault locale (`DATA_DIR/.vault.key` o `OMNILOCAL_VAULT_KEY`) e non vengono restituiti dall'API. Non mettere segreti in `args` o nella riga di comando: sono visibili nel processo e nella configurazione. L'export non contiene valori in chiaro.
- **Environment dei processi `stdio`:** il client usa `pc_noca_layer.scrub_subprocess_env()` (rimuove variabili sensibili del backend) e aggiunge solo l'`env` esplicito del server. Il test di riferimento è `backend/tests/security/test_mcp_env_scrub.py`.
- **`local_only`:** quando il profilo ha `local_only` attivo, **nessun server MCP viene collegato** (nemmeno su localhost) nelle route di chat/agente. Vedi [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- **Nessun sandbox OS:** i processi `stdio` e i server remoti non sono isolati da filesystem o rete; `local_only` non impedisce a un server avviato manualmente di usare la rete.
- **Import:** un `mcp_config.json` importato non è verificato né considerato fidato: controlla comando, URL, argomenti ed `env` prima di attivarlo.

## Esempio testato con un server MCP locale

Il test `backend/tests/test_integrations.py::test_real_stdio_mcp_server_discovery_and_execution` avvia un vero server MCP `stdio` usando `MCPServer` del pacchetto `mcp` 2.x. Per riprodurre lo stesso scenario sul tuo computer:

1. Crea nella radice del repo il file `demo_mcp_server.py`:

```python
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("DemoOmniMCP")


@mcp.tool()
def ping(name: str) -> str:
    """Restituisce un saluto di test."""
    return f"pong:{name}"


@mcp.tool()
def write_note(text: str) -> str:
    """Tool di esempio classificato come mutativo dal nome."""
    return f"wrote:{text}"


if __name__ == "__main__":
    mcp.run(transport="stdio")
```

2. In **Impostazioni → Connessioni → Server MCP & App**, incolla il JSON seguente in **Importa mcp_config.json** (sostituisci il percorso del progetto se diverso; usa percorsi assoluti con `\\` oppure `/`):

```json
{
  "mcpServers": {
    "demo": {
      "transport": "stdio",
      "command": "C:\\Users\\TUO_UTENTE\\Documenti\\omnilocal.ai\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\TUO_UTENTE\\Documenti\\omnilocal.ai\\demo_mcp_server.py"],
      "allowed_domains": ["global"],
      "read_only": true,
      "enabled": true
    }
  }
}
```

3. Premi **Importa Server MCP** e poi **Test & Scopri** sulla card: devono comparire 2 tool (`mcp__...__ping` e `mcp__...__write_note`).
4. In chat, su un agente del dominio autorizzato:
   - chiedi di usare `ping`: viene eseguito e restituisce `pong:...`;
   - con **Sola lettura** attivo, l'uso di `write_note` viene rifiutato con l'errore sulla modalità Sola Lettura;
   - disattiva **Sola lettura** e richiedi `write_note`: compare la richiesta di approvazione prima dell'esecuzione (anche con schema lazy attivo).

Verifica automatica equivalente:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest tests/test_integrations.py::test_real_stdio_mcp_server_discovery_and_execution -q
```

Il server di esempio usa `MCPServer` di `mcp` 2.x; con `mcp` 1.x l'equivalente è `from mcp.server.fastmcp import FastMCP` e `FastMCP("DemoOmniMCP")`.

## Limiti noti e `DA VERIFICARE NEL REPO`

- **OAuth per HTTP/SSE:** non c'è un flusso OAuth interattivo implementato; l'autenticazione remota va fornita tramite header (es. Bearer). `DA VERIFICARE NEL REPO` per eventuali integrazioni OAuth future.
- Le MCP Apps non passano dalla conferma umana per `tools/call` (vedi sopra) e il `csp` della risorsa non viene applicato.
- L'indice lazy è limitato a 80 tool; oltre quel numero alcuni tool non compaiono nel testo dell'indice (restano comunque raggiungibili con il nome completo e `mcp_get_tool_schema`).
- Il timeout fisso di 25 s può essere insufficiente per server che fanno operazioni lente.
- I server MCP non sono sandboxati e non sono isolati da `local_only` quando vengono eseguiti come processi esterni avviati da te.
- I preset non sono testati in CI (alcuni richiedono `npx`/`uvx` e accesso alla rete); l'esempio Python locale è coperto dal test citato.
- Il supporto dipende dalla versione del pacchetto `mcp` installata e dalla conformità del server.
- La sincronizzazione dei tool e i test automatici non verificano la sicurezza del server né la qualità dei dati restituiti.

## Test

- `backend/tests/test_integrations.py` — server MCP `stdio` reale: scoperta tool, esecuzione, blocco `read_only`, dominio, approvazione.
- `backend/tests/test_extensions_mcp2_memory.py` — import/export con placeholder, lazy schema, risorse `ui://`, app.
- `backend/tests/security/test_mcp_env_scrub.py` — ambiente ripulito per i server `stdio`.
- `backend/tests/test_privacy_enforcement.py` — blocco MCP con `local_only`.
- `frontend/tests/extensionsMcp2Memory.test.ts` — UI/estensioni correlate.
