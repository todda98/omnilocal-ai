# MCP (Model Context Protocol)

OmniLocal AI è client MCP per server **stdio**, **Streamable HTTP** e **SSE**.
I server collegano strumenti esterni (calendario, Home Assistant, filesystem,
ecc.) agli agenti; non sono necessari per la chat locale.

## Configurazione

1. Apri **Settings → Connessioni** (o la sezione MCP/Integrazioni).
2. Aggiungi un server scegliendo un preset o il tipo custom:
   - **stdio**: comando, argomenti ed eventuale environment esplicito;
   - **HTTP/SSE**: URL del server, con fallback automatico da Streamable HTTP a
     SSE se il server usa il vecchio endpoint.
3. Sincronizza gli strumenti e assegnali ai domini/agenti interessati.
4. In chat gli strumenti compaiono solo se il server è attivo e il profilo non
   ha `local_only` attivo.

La configurazione può essere importata/esportata come `mcp_config.json`.
I file e i segreti dei server vivono in `DATA_DIR`; non condividere backup o
`config.json` con altri.

## Sicurezza

- I server stdio non ereditano l'environment del backend: viene usato un
  ambiente ripulito (`pc_noca_layer.scrub_subprocess_env()`) più solo le chiavi
  configurate per quel server.
- Timeout delle chiamate MCP: 25 secondi (`mcp_client.py`).
- Con `local_only` attivo **nessun server MCP viene collegato**, anche se è su
  loopback o HTTP locale. Il lock è applicato in `routers/chat.py`,
  `pc_agent.py` e `agent_runner.py`.
- Le chiamate MCP sono eseguite dal processo backend con i permessi dell'utente:
  un server MCP compromesso non è isolato dal filesystem o dalla rete. Installa
  solo server di cui ti fidi.

## MCP 2.0: lazy schemas e `ui://`

- Se un server espone più di 6 strumenti (`MCP_LAZY_THRESHOLD`), OmniLocal
  passa a uno schema compatto con un indice e carica lo schema completo solo su
  richiesta, per non saturare il contesto dei modelli locali.
- Le risorse con URI `ui://` (MCP Apps) sono mostrate in un frame dedicato
  dell'interfaccia. Il contenuto del server è considerato non fidato secondo il
  modello di sicurezza del browser; non va usato per eseguire codice locale.

## Limiti noti

- I server MCP avviati manualmente restano processi esterni: `local_only` non
  li isola e non impedisce loro di usare la rete.
- Il client non offre un sandbox OS per i processi stdio.
- Il supporto dipende dalle versioni del pacchetto `mcp` installate e dalla
  conformità del server; alcuni server usano estensioni non standard.
- L'import di configurazioni MCP da fonti esterne non è un meccanismo di
  fiducia: controlla comando, URL ed environment prima di attivarlo.

## Test

`backend/tests/test_extensions_mcp2_memory.py`,
`backend/tests/test_privacy_enforcement.py`,
`backend/tests/security/test_mcp_env_scrub.py` e i test frontend in
`frontend/tests/extensionsMcp2Memory.test.ts`.
