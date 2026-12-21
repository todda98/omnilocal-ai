# Modalità di errore e rimedi

Guida operativa ai guasti più frequenti di OmniLocal AI: cosa si vede, quale messaggio aspettarsi, perché succede, come si risolve e come verificare che sia tornato tutto a posto.

I comandi sono per **PowerShell su Windows** e vanno eseguiti dalla radice del repository (`omnilocal.ai`). Su Linux/macOS i comandi equivalenti sono in `bash`. Dove uno scenario non è stato verificato dal vivo, la voce è segnata **`DA VERIFICARE NEL REPO`** con i file da controllare.

## Comandi di base

Il blocco seguente prepara le variabili usate nelle sezioni successive. Se non sei nella cartella del progetto, imposta prima `$root` con il percorso completo e spostati lì con `Set-Location $root`.

```powershell
$root = (Get-Location).Path
$config = $null
if (Test-Path (Join-Path $root 'backend\config.json')) {
    $config = Get-Content (Join-Path $root 'backend\config.json') -Raw | ConvertFrom-Json
}
$token = if ($config -and $config.api_token) { $config.api_token } elseif ($env:OMNILOCAL_API_TOKEN) { $env:OMNILOCAL_API_TOKEN } else { 'INCOLLA_QUI_IL_TOKEN' }
$data = if ($env:OMNILOCAL_DATA_DIR) { $env:OMNILOCAL_DATA_DIR } else { Join-Path $root 'backend' }
$dbPath = if ($config -and $config.database_path) { $config.database_path } else { Join-Path $data 'app_data.db' }
```

Note:

- Il token viene prima da `OMNILOCAL_API_TOKEN` (variabile d'ambiente) e poi da `backend\config.json`.
- Il database è in `database_path` (se configurato) oppure in `app_data.db` dentro `OMNILOCAL_DATA_DIR` / `backend\`.
- Non incollare mai il token in issue, schermate o log condivisi.

## Riepilogo

| # | Area | Sintomo tipico |
| --- | --- | --- |
| 1 | Backend e porta | Il backend non parte, porta 8000 occupata, il browser non si apre |
| 2 | Token API (401) | 401, banner "Token API mancante o non valido" |
| 3 | Desktop, `.venv`, WebView2, PyInstaller | Finestra che non si apre, splash di errore, crash senza finestra |
| 4 | GGUF, llama-server, VRAM | Modello non trovato, motore che non parte, memoria GPU insufficiente |
| 5 | Ollama, LM Studio, API esterne | Server API offline, API key mancante, errori upstream |
| 6 | SQLite | Database occupato, corrotto o in manutenzione |
| 7 | Backup, ripristino, disco pieno | Errori 400/413/500/503/507, ripristino bloccato |
| 8 | Server MCP | Server non trovato, tool non eseguito, sola lettura |
| 9 | CLI degli agenti | CLI non trovata, comando non valido, Privacy Lock |
| 10 | SSE mobile, Tailscale, Stop | Streaming che si interrompe, risposta che continua, Stop |
| 11 | Tailscale e HTTPS | Certificato non ottenuto, server avviato in HTTP |
| 12 | Docker | `.env` mancante, container unhealthy, permessi sui volumi |

---

## 1. Backend non parte o porta 8000 occupata

**Sintomo.** Il backend non risponde su `http://127.0.0.1:8000`, la finestra di avvio si chiude subito oppure il browser mostra "impossibile raggiungere il sito". Il log può riportare un errore di bind o un errore di configurazione.

**Messaggio o errore atteso.**

- Porta già in uso: l'output di uvicorn contiene `[WinError 10048]` / `[Errno 10048]` e `address already in use`.
- Permesso negato sulla porta o su una cartella protetta: `[WinError 10013]` oppure `PermissionError`.
- Avvio su host non locale senza token: `[SICUREZZA] Rifiuto di avviare: host '0.0.0.0' non è localhost e nessun token API è configurato.`
- Avvio manuale corretto: `Avvio OmniLocal AI HTTP su http://127.0.0.1:8000 ...` (oppure `HTTP`/`HTTPS` con l'host indicato).
- Configurazione non valida: `ConvertFrom-Json` segnala un errore su `backend\config.json`.

**Causa.** Un altro processo (spesso un secondo OmniLocal, o un altro server) occupa la porta; il backend è stato avviato da una cartella non scrivibile (es. `C:\Program Files`) o il file `config.json` è stato modificato a mano in modo non valido; mancano le dipendenze nella `.venv`.

**Rimedio passo-passo.**

1. Controlla chi ascolta sulla porta 8000 e quale processo sia:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess

$listenerPids = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
foreach ($procId in $listenerPids) {
    Get-Process -Id $procId | Select-Object Id, ProcessName, Path
}
```

Se è un'altra istanza di OmniLocal o un processo che hai avviato tu, chiudila e riprova. Se è un'applicazione che non vuoi chiudere, usa un'altra porta (punto 3).

2. Verifica che `config.json` sia JSON valido e che la `.venv` esista:

```powershell
$cfgPath = Join-Path $root 'backend\config.json'
if (Test-Path $cfgPath) {
    try { Get-Content $cfgPath -Raw | ConvertFrom-Json | Out-Null; 'config.json valido' }
    catch { "config.json non valido: $($_.Exception.Message)" }
} else {
    'config.json non trovato'
}

Test-Path (Join-Path $root 'backend\main.py')
Test-Path (Join-Path $root '.venv\Scripts\python.exe')
& (Join-Path $root '.venv\Scripts\python.exe') --version
```

Se la `.venv` o `backend\main.py` mancano, reinstalla dalla radice:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

3. Avvia il backend in primo piano per vedere il log completo:

```powershell
Set-Location $root
& .\.venv\Scripts\python.exe backend\run_server.py --host 127.0.0.1 --port 8000
```

Se la porta 8000 è occupata e vuoi usare la 8001:

```powershell
$env:PORT = '8001'
& .\.venv\Scripts\python.exe backend\run_server.py --host 127.0.0.1 --port 8001
```

Per l'app desktop, imposta `server_port` a `8001` in `backend\config.json` (oppure avvia il desktop con la variabile `OMNILOCAL_PORT=8001`) e riavviala. Ricorda che la UI web va poi aperta su `http://127.0.0.1:8001`.

4. Se compare `[SICUREZZA] Rifiuto di avviare...`, il server non può essere esposto in LAN/Tailscale senza token: usa `--host 127.0.0.1` in locale oppure configura il token come indicato nella sezione 2.

5. Non installare il progetto in `C:\Program Files` o dentro OneDrive: il backend deve poter scrivere `config.json`, `app_data.db` e i file temporanei.

**Dove guardare i log.** Console di avvio; in modalità desktop `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log`; con gli script di watchdog `watchdog.log`, `server.log` e `server.err` nella cartella di avvio.

**Verifica.**

```powershell
curl.exe -sS -o NUL -w "%{http_code}`n" http://127.0.0.1:8000/api/status
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
```

Deve rispondere `200` e la porta deve avere un solo processo in ascolto.

---

## 2. Token API mancante o non valido (401)

**Sintomo.** La UI mostra il banner di autenticazione o una richiesta API risponde 401; da un client esterno (curl, app mobile, integrazione) le chiamate a `/api/*` vengono rifiutate.

**Messaggio o errore atteso.**

- Risposta 401: `{"detail":"Autenticazione richiesta: token API mancante o non valido."}`
- Banner della UI: `Token API mancante o non valido — il server risponde 401`
- `/api/local-token` senza token configurato: 404 `Nessun token API configurato sul server.`
- `/api/local-token` da un client non loopback: 403 `Endpoint consentito solo dal loopback del server.`
- `/api/local-token` con `Origin` esterna: 403 `Origine non autorizzata per il token API.`

**Causa.** Il client non invia il token, usa un token vecchio dopo una rotazione, oppure il backend usa un token diverso da quello atteso (variabile `OMNILOCAL_API_TOKEN` che ha priorità su `config.json`). Il telefono o un browser in LAN non può leggere `/api/local-token`: deve usare il token ricevuto con il QR di pairing.

**Rimedio passo-passo.**

1. Recupera il token attivo dal loopback (funziona solo dalla stessa macchina del backend):

```powershell
$token = (curl.exe -s http://127.0.0.1:8000/api/local-token | ConvertFrom-Json).token
"Token di $($token.Length) caratteri"
```

2. Verifica la precedenza della variabile d'ambiente:

```powershell
if ($env:OMNILOCAL_API_TOKEN) {
    "OMNILOCAL_API_TOKEN è attiva ($($env:OMNILOCAL_API_TOKEN.Length) caratteri): ha priorità su config.json"
} else {
    "Nessuna variabile d'ambiente OMNILOCAL_API_TOKEN"
}
```

Se la variabile è impostata nel sistema ma non la vuoi più usare, rimuovila (richiede un nuovo terminale o il riavvio del backend) e riparti da `config.json`.

3. Prova una chiamata autenticata e una non autenticata:

```powershell
curl.exe -s -o NUL -w "senza token: %{http_code}`n" http://127.0.0.1:8000/api/system/config
curl.exe -s -o NUL -w "con token:   %{http_code}`n" -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/system/config
```

Il primo codice deve essere `401`, il secondo `200`. In alternativa all'header `X-OmniLocal-Token` è accettato anche `Authorization: Bearer <token>`.

4. Se il token è andato perso, ferma il backend e rigeneralo in `backend\config.json` (senza BOM, così Python lo legge correttamente):

```powershell
$cfgPath = Join-Path $root 'backend\config.json'
$env:OMNILOCAL_CFG = $cfgPath
$env:OMNILOCAL_NEW_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
& (Join-Path $root '.venv\Scripts\python.exe') -c "import json, os; p=os.environ['OMNILOCAL_CFG']; d=json.load(open(p, encoding='utf-8')); d['api_token']=os.environ['OMNILOCAL_NEW_TOKEN']; json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)"
$token = $env:OMNILOCAL_NEW_TOKEN
Remove-Item Env:\OMNILOCAL_CFG, Env:\OMNILOCAL_NEW_TOKEN
```

Se `OMNILOCAL_API_TOKEN` è impostata, aggiorna quella invece del file. Dopo la rotazione tutti i client devono usare il nuovo token: ricarica la UI da localhost, rigenera il QR per il telefono e riconnetti le app.

5. In LAN/Tailscale il browser non può chiamare `/api/local-token`: usa il token inserito a mano nella UI oppure il QR di pairing dell'app mobile. Non esporre il QR a estranei: contiene il token.

**Dove guardare i log.** Log del backend (richieste 401); con un token valido `GET /api/diag/requests` mostra le ultime richieste.

**Verifica.** La chiamata con token risponde `200`; `/api/status` risponde `200` ed è pubblico; la UI locale si carica senza banner 401.

---

## 3. Desktop, `.venv`, WebView2 o PyInstaller

**Sintomo.** `OmniLocal.exe` non parte o mostra una schermata di errore; il backend non viene trovato; WebView2 risulta assente; il processo si chiude poco dopo l'avvio senza finestra.

**Messaggio o errore atteso.**

- `.venv` mancante: `Python backend (.venv) non trovato nella cartella di OmniLocal.`
- Server chiuso durante l'avvio: `Il server locale si è chiuso con codice N. Controlla backend_desktop.log.`
- Radice del progetto non trovata: `Posiziona OmniLocal.exe nella cartella omnilocal.ai oppure crea un file omnilocal_root.txt con il percorso completo.`
- Errore di caricamento WebView2: nel log compare `Errore caricamento URL in WebView2: ...`.
- Installer senza WebView2: `WebView2 Runtime non trovato. Installalo dal bootstrapper Evergreen: ... (poi riesegui questo script).`
- Installer senza Python 3.12+: `Python 3.12 o superiore non trovato. Installalo da ... (seleziona 'Add python.exe to PATH') e riesegui questo script.`

**Causa.** La cartella del progetto è stata spostata o l'exe è stato copiato fuori dalla radice; la `.venv` non è stata creata o è stata creata con un'altra versione di Python; manca il WebView2 Runtime; antivirus, OneDrive o spazio insufficiente in `%TEMP%` bloccano l'estrazione dell'eseguibile one-file di PyInstaller.

**Rimedio passo-passo.**

1. Controlla la radice e la `.venv`:

```powershell
Test-Path (Join-Path $root 'backend\main.py')
Test-Path (Join-Path $root '.venv\Scripts\python.exe')
Get-Item (Join-Path $root '.venv\Scripts\python.exe') -ErrorAction SilentlyContinue |
    Select-Object FullName, Length, LastWriteTime
```

Se `backend\main.py` non è sotto `$root`, crea accanto all'exe `omnilocal_root.txt` con dentro il percorso completo della cartella `omnilocal.ai`. Se manca la `.venv`, esegui `install.ps1` dalla radice (comando nella sezione 1).

2. Verifica il WebView2 Runtime (stessa logica di `install.ps1`):

```powershell
$guid = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
$keys = @(
    "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$guid",
    "HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients\$guid",
    "HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\$guid"
)
$keys | ForEach-Object { if (Test-Path $_) { [pscustomobject]@{ Chiave = $_; Versione = (Get-ItemProperty $_).pv } } }
Get-AppxPackage -Name Microsoft.Win32WebView2 -ErrorAction SilentlyContinue |
    Select-Object Name, Version
```

Se non compare alcuna versione valida, installa il bootstrapper Evergreen da <https://developer.microsoft.com/microsoft-edge/webview2/> oppure, se hai `winget`:

```powershell
winget install --id Microsoft.EdgeWebView2Runtime -e
```

Poi chiudi e riavvia OmniLocal.

3. Se il desktop si apre ma la pagina resta bianca, chiudi OmniLocal e prova a reimpostare il profilo WebView2 (viene ricreato al successivo avvio):

```powershell
$wv = Join-Path $env:LOCALAPPDATA 'OmniLocalDesktop\webview2_profile'
if (Test-Path $wv) {
    Rename-Item $wv ("webview2_profile.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
}
```

4. Se il processo si chiude senza finestra, controlla spazio libero, log applicativi di Windows e avvia il backend a mano per vedere l'errore:

```powershell
Get-PSDrive C | Select-Object @{n='FreeGB';e={[math]::Round($_.Free/1GB,2)}}
$env:TEMP
Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime=(Get-Date).AddDays(-1)} -MaxEvents 300 -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match 'OmniLocal' } |
    Select-Object -First 10 TimeCreated, ProviderName, Message | Format-List
& .\.venv\Scripts\python.exe backend\run_server.py --host 127.0.0.1 --port 8000
```

Se l'exe è in OneDrive o su una cartella di rete, copialo in una cartella locale; se l'antivirus blocca l'estrazione in `%TEMP%`, aggiungi un'esclusione o sposta il progetto in una cartella non sincronizzata.

5. Per ricostruire l'eseguibile (dalla radice, con Python/uv disponibili):

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1
```

**Dove guardare i log.** `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` (stdout/stderr del backend avviato dal desktop), l'Event Viewer di Windows per i crash e, se presente, `%LOCALAPPDATA%\OmniLocalDesktop\webview2_profile` per lo stato del browser integrato. Il desktop usa il logger `omnilocal.desktop`.

**Verifica.** L'exe si apre, compare la splash e poi la UI; `backend_desktop.log` non contiene errori di avvio; il backend risponde su `/api/status`.

**Da verificare.** Il controllo runtime del WebView2 è ora implementato in `desktop/omnilocal_desktop.py` (`is_webview2_installed` / `show_webview2_missing_message`): se il runtime manca il desktop mostra un messaggio nativo con il link al bootstrapper Evergreen ed esce senza crash; la logica del registro è coperta da test con registro simulato. La prova su una VM Windows pulita senza WebView2 e il comportamento di un crash nativo di PyInstaller con `console=False` restano **`DA VERIFICARE NEL REPO`** su VM (vedi [`DESKTOP.md`](DESKTOP.md#webview2-runtime-non-trovato)).

---

## 4. GGUF, llama-server e VRAM

**Sintomo.** Il modello non compare o non parte; il motore llama.cpp resta in caricamento o va in errore; la GPU è occupata da un altro processo; il download automatico fallisce.

**Messaggio o errore atteso.**

- `Primo avvio: download automatico motore llama.cpp...`
- `Eseguibile llama-server non trovato e download automatico fallito.`
- `Primo avvio: download automatico modello chat starter Qwen 2.5 3B (2.1 GB)...`
- `Nessun modello GGUF trovato sul disco (<percorso>).`
- `Impossibile avviare il processo: <errore>`
- `Processo terminato con codice <N>`
- `Timeout caricamento modello (360s superati)`
- `Un altro motore/processo sta occupando <X> GB di VRAM (<Y> GB liberi). Chiudi l'altro runtime (es. Strata, ninfer o Diffusers) prima di caricare un modello grande.`
- Download corrotto (bootstrap): `Digest SHA-256 non corrispondente per <file>: file scaricato corrotto o manomesso, installazione annullata.` per i binari llama.cpp, oppure `... download annullato.` per un GGUF.
- Modello richiesto non in catalogo: `Modello GGUF '<id>' non presente nel catalogo.`

**Causa.** Il file GGUF non è nella cartella modelli configurata; il download automatico è disabilitato o bloccato dalla rete; il binario `llama-server` manca o non è compatibile; il modello è troppo grande per la VRAM libera; un altro runtime occupa la GPU; il caricamento supera il timeout di 360 secondi.

**Rimedio passo-passo.**

1. Controlla lo stato del motore, del runtime e del modello attivo:

```powershell
$status = curl.exe -s http://127.0.0.1:8000/api/status | ConvertFrom-Json
$status.llama_engine | Select-Object status, installed, binary_path, message, error
if ($status.llama_engine.binary_path) { Test-Path $status.llama_engine.binary_path }

$active = curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/models/active | ConvertFrom-Json
$active | Select-Object status, status_message, model_path
$active.gpu | Select-Object name, vram_total_mb, vram_used_mb, vram_free_mb, vram_warning
$active.logs_tail | Select-Object -Last 20
```

2. Elenca i modelli GGUF nella cartella configurata e il binario in `bin\`:

```powershell
$modelsDir = if ($config -and $config.primary_models_dir) { $config.primary_models_dir } else { Join-Path $root 'models' }
"Cartella modelli: $modelsDir"
Get-ChildItem -Path $modelsDir -Recurse -Filter *.gguf -ErrorAction SilentlyContinue |
    Select-Object FullName, @{n='GB';e={[math]::Round($_.Length/1GB,2)}}, LastWriteTime
Get-ChildItem (Join-Path $root 'bin\llama-server.exe') -ErrorAction SilentlyContinue
```

Se non ci sono GGUF, scarica un modello da **Model Hub** oppure carica un file con estensione `.gguf` dalla UI. Se il download automatico è disabilitato, controlla:

```powershell
if ($env:OMNILOCAL_AUTO_DOWNLOAD_GGUF -eq '0') { 'Download automatico GGUF disattivato' } else { 'Download automatico GGUF attivo (o non impostato)' }
```

Per riattivarlo nella sessione corrente: `Remove-Item Env:\OMNILOCAL_AUTO_DOWNLOAD_GGUF -ErrorAction SilentlyContinue` e riavvia il backend. Un download interrotto va eliminato e rifatto dal Model Hub.

3. Se `llama-server` non è installato, avvia l'installazione automatica (o forzala):

```powershell
curl.exe -s -X POST -H "X-OmniLocal-Token: $token" "http://127.0.0.1:8000/api/engines/llama/install?force=true"
Start-Sleep -Seconds 3
curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/engines/llama/status
```

Controlla in particolare `status`, `message` ed `error`. La porta interna di `llama-server` parte da 8080 e viene spostata automaticamente su una porta libera (8081–8089) se 8080 è occupata.

4. Se la GPU è occupata, individua i processi CUDA e chiudi quelli che non ti servono:

```powershell
Get-Command nvidia-smi -ErrorAction SilentlyContinue
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
```

Chiudi altri runtime (Strata, ninfer, Diffusers, una seconda istanza di llama.cpp) oppure scegli un modello più piccolo. Il backend ridimensiona automaticamente `ctx_size` a 16384 quando la VRAM totale è inferiore a 14 GB e calibra `n_gpu_layers` quando la VRAM libera è inferiore a 20 GB: lo vedi nel log con `VRAM totale (...) < 14GB: ridimensionamento automatico ctx_size a 16384.` e `VRAM libera (...) < 20GB: calibrazione n_gpu_layers impostata a <N>.`.

5. Se il caricamento va in timeout, aspetta almeno 6 minuti solo se il disco è lento; altrimenti scegli un modello più piccolo o una quantizzazione più leggera e riprova.

**Dove guardare i log.** Log del backend (comandi di avvio, righe VRAM, errori di bootstrap) e il campo `logs_tail` di `/api/models/active`, che contiene le ultime righe catturate da `llama-server`. Non risulta un file di log separato per `llama-server`: stdout e stderr vengono letti dal backend.

**Verifica.**

```powershell
$status = curl.exe -s http://127.0.0.1:8000/api/status | ConvertFrom-Json
$active = curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/models/active | ConvertFrom-Json
$status.engine_online
$status.active_model
$active.status
$active.status_message
```

Dopo il caricamento `engine_online` deve essere `True` e `active.status` deve essere `ready` (la fase intermedia è `loading`). Per un modello più grande della VRAM libera il comportamento atteso è un errore esplicito o un caricamento parziale su CPU, non un blocco silenzioso.

---

## 5. Ollama, LM Studio e API esterne

**Sintomo.** Il provider locale non risponde, la test connessione fallisce, il gateway `/v1/chat/completions` restituisce 502/503 oppure il modello segnala API key mancante o non valida.

**Messaggio o errore atteso.**

- In `/api/status`: `API key non valida (<url>)` oppure `Server API offline (<url>)` per un endpoint non raggiungibile; `API non configurata` quando non c'è provider esterno configurato.
- API cloud senza chiave: `API Key cloud mancante — inseriscila in Impostazioni → API e Provider → API Cloud`.
- Gateway: 401 `Invalid API key: token OmniLocal mancante o non valido.`
- Gateway: 400 `JSON body non valido`, `Parametri non validi: <errore>` oppure `Il campo 'messages' e' obbligatorio e non puo' essere vuoto`.
- Gateway: 503 `Motore LLM locale non pronto (modello in caricamento?). Riprova tra poco.` oppure `Provider '<provider>' non configurato o modello mancante.`
- Gateway: 502 `Upstream LLM non raggiungibile: <errore>`, `Upstream error HTTP <stato>: <testo>` oppure `Risposta upstream non valida (non e' JSON)`.
- In streaming l'errore upstream arriva come evento SSE `data: {"error": {"message": "Upstream ...", "type": "upstream_error"}}` seguito da `data: [DONE]`.

**Causa.** Ollama o LM Studio non sono in esecuzione, non hanno un modello caricato o ascoltano su una porta diversa; l'URL o il nome modello configurati non corrispondono; una API key esterna è mancante, scaduta o senza quota; il provider upstream è irraggiungibile o troppo lento.

**Rimedio passo-passo.**

1. Controlla i server locali e le porte:

```powershell
Get-NetTCPConnection -LocalPort 11434,1234 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
curl.exe -i http://127.0.0.1:11434/v1/models
curl.exe -i http://127.0.0.1:1234/v1/models
```

- **Ollama** (`http://127.0.0.1:11434/v1`): avvia Ollama, poi verifica i modelli con `ollama list`; se manca il modello del preset (`qwen2.5:14b`), esegui `ollama pull qwen2.5:14b` oppure scegli un modello già installato.
- **LM Studio** (`http://127.0.0.1:1234/v1`): avvia LM Studio, carica un modello, attiva il server locale sulla porta 1234 e verifica che il modello predefinito (`local-model` o quello scelto) sia esposto.

2. Scopri i server locali visti da OmniLocal e fai un test dalla UI in **Impostazioni → API e Provider → Testa Connessione**:

```powershell
curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/providers/discover
```

Se un server non compare, controlla che sia in ascolto su `127.0.0.1` (non solo su una interfaccia diversa) e che la porta sia quella attesa.

3. Per le API esterne (OpenRouter, OpenAI, Groq o endpoint compatibile) verifica nella UI che base URL, nome modello e API key siano corretti. Dopo una modifica salva e premi **Testa Connessione**. Non incollare la chiave nei log.

4. Prova il gateway OpenAI-compatibile con un messaggio breve:

```powershell
$body = @{ model = 'omnilocal-local'; messages = @(@{ role = 'user'; content = 'ciao' }) } | ConvertTo-Json -Depth 5
$r = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/v1/chat/completions' `
    -Headers @{ Authorization = "Bearer $token" } -ContentType 'application/json' -Body $body
$r.choices[0].message.content
```

Se ricevi `401`, controlla il token OmniLocal (sezione 2). Se ricevi `502` con `Upstream error HTTP 401/403`, la chiave del provider è errata o senza permessi; con `429`, la quota è esaurita o stai facendo troppe richieste; con `Upstream LLM non raggiungibile`, il server non è in ascolto o l'URL non è raggiungibile dalla macchina.

**Dove guardare i log.** Log del backend (errori upstream e provider); `engine_error` e `active_model` in `GET /api/status`; per il gateway le risposte stesse e `/api/diag/requests` con un token valido.

**Verifica.** `GET /api/providers/discover` elenca il server; la Testa Connessione va a buon fine; la chiamata al gateway restituisce `choices[0].message.content`; in `/api/status` `engine_error` è vuoto e `active_model` è quello atteso.

---

## 6. SQLite bloccato o corrotto

**Sintomo.** Le operazioni di scrittura falliscono o restano in attesa; il backend risponde 503 "Database occupato" oppure l'avvio/ricezione di backup segnala un database corrotto; dopo un ripristino il servizio resta in manutenzione.

**Messaggio o errore atteso.**

- `sqlite3.OperationalError: database is locked` nel log del backend.
- Export backup: 503 `Database occupato: limite di attesa superato durante lo snapshot. Riprova tra poco.`
- Backup di sicurezza pre-ripristino: 503 `Database occupato: impossibile creare il backup di sicurezza pre-ripristino.`
- Manutenzione attiva: 503 `Servizio in manutenzione: ripristino database in corso. Riprova tra poco.` (con campo `maintenance`); `GET /api/status` risponde con `"status": "maintenance"`.
- Database corrotto: `sqlite3.DatabaseError: file is not a database` o `database disk image is malformed`; in fase di backup 400 `Database nel backup corrotto` oppure 500 `Verifica di integrita' dello snapshot di backup fallita`.
- Connessione in manutenzione: `Database in manutenzione (ripristino in corso). Riprova tra poco.`

**Causa.** Un altro processo o una seconda istanza del backend tiene il database aperto; un backup o ripristino concorrente è in corso; il disco è pieno o il file è su un supporto instabile; una scrittura interrotta (arresto forzato, perdita di corrente) ha danneggiato il database; il file `app_data.db` è stato sostituito a caldo.

**Rimedio passo-passo.**

1. Assicurati che ci sia una sola istanza del backend e controlla chi ascolta sulla porta:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
Get-Process | Where-Object { $_.ProcessName -match 'OmniLocal|python' } |
    Select-Object Id, ProcessName, Path
```

2. Controlla l'integrità del database con Python (non modifica i dati):

```powershell
if (-not (Test-Path $dbPath)) { throw "Database non trovato: $dbPath" }
$env:OMNILOCAL_DB_PATH = $dbPath
& (Join-Path $root '.venv\Scripts\python.exe') -c "import sqlite3, os; c=sqlite3.connect(os.environ['OMNILOCAL_DB_PATH'], timeout=5); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()"
Remove-Item Env:\OMNILOCAL_DB_PATH -ErrorAction SilentlyContinue
```

Se il risultato è `ok`, il file è integro. Se ottieni `database is locked`, riprova dopo qualche secondo dopo aver chiuso altre istanze/backup. Se ottieni un errore di database malformato o un risultato diverso da `ok`, il file è danneggiato.

3. Schema di ripristino "database occupato": non cancellare `-wal` e `-shm` a server acceso. Chiudi altre istanze e attività in scrittura, attendi la fine di eventuali backup/ripristini e riprova. Se il blocco dipende da un backup grande, libera spazio (sezione 7) e riprova.

4. Se il database è corrotto o il server non parte:

```powershell
Get-ChildItem (Split-Path $dbPath) -Filter ((Split-Path $dbPath -Leaf) + '.bak-*') -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 5 FullName, Length, LastWriteTime
```

Ferma il backend, salva una copia dei file attuali (inclusi `-wal` e `-shm`, se esistono), poi ripristina il backup più recente:

```powershell
# Eseguire solo a backend fermo
$bak = Get-ChildItem (Split-Path $dbPath) -Filter ((Split-Path $dbPath -Leaf) + '.bak-*') -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $bak) { throw "Nessun backup .bak-* trovato in $(Split-Path $dbPath)" }
Copy-Item $dbPath "$dbPath.prima-del-rollback" -Force -ErrorAction SilentlyContinue
Copy-Item $bak.FullName $dbPath -Force
Remove-Item "$dbPath-wal", "$dbPath-shm" -Force -ErrorAction SilentlyContinue
"Ripristinato da $($bak.FullName)"
```

Se non esiste un `.bak-*`, ripristina l'ultimo backup esportato con `POST /api/backup/restore` (sezione 7). I `.bak-*` vengono creati automaticamente prima di ogni ripristino e ruotano mantenendo gli ultimi 3.

5. Se il server è in manutenzione, verifica che il ripristino sia ancora in corso con `GET /api/status`. Se è bloccato da troppo tempo, riavvia il backend e controlla i log; non avviare un secondo ripristino.

**Dove guardare i log.** Log del backend per `database is locked`, `OperationalError` e `DatabaseError`; `GET /api/status` per `status` e `maintenance`; i file `.bak-*` accanto al database. `init_db()` viene eseguito all'import del backend: un errore di permessi o di file corrotto compare all'avvio, prima che il server risponda.

**Verifica.**

```powershell
$status = curl.exe -s http://127.0.0.1:8000/api/status | ConvertFrom-Json
$status.status
$status.maintenance
```

`status` deve tornare `online` (non `maintenance`) e `PRAGMA integrity_check` deve restituire `ok`. Ripeti poi un export di backup (sezione 7) per confermare che le letture funzionano.

---

## 7. Backup, ripristino e disco pieno

**Sintomo.** L'export non riesce, il file scaricato non è un archivio valido, il ripristino viene rifiutato o si blocca, oppure il disco si riempie durante il backup.

**Messaggio o errore atteso.**

- 507 `Spazio su disco insufficiente per completare il backup ...` oppure `Spazio su disco insufficiente durante la creazione del backup: <errore>`; durante l'archivio finale `Spazio su disco insufficiente durante la creazione dell'archivio: <errore>`; durante il backup di sicurezza `Spazio su disco insufficiente ...` / `Impossibile creare il backup di sicurezza pre-ripristino: <errore>`.
- 500 `Errore di I/O durante la creazione del backup: <errore>`; 500 `Snapshot di backup non leggibile o corrotto: <errore>`; 500 `Verifica di integrita' dello snapshot di backup fallita`; 503 `Database occupato: limite di attesa superato durante lo snapshot. Riprova tra poco.`
- 400 `File vuoto`, `Backup troppo grande (max 300 MB)`, `Archive zip non valida`, `Voce non valida nell'archive: <nome>`, `Archive senza app_data.db: non sembra un backup OmniLocal`, `Contenuto decompresso troppo grande`.
- 400 `Database nel backup corrotto`; 400 `Database nel backup non valido (tabella obbligatoria mancante: <tabella>)`; 400 `Modalita' ripristino non valida '<modo>' (ammesse: auto, data_only, data_and_config)`; 400 `Modalita' 'data_and_config' richiesta ma config.json non e' presente nell'archivio`.
- 404 `Database non trovato`; 409 `Un altro ripristino e' gia' in corso. Attendi il completamento o riprova al riavvio.`
- 200 con `warning` nel ripristino se `config.json` viene ripristinato e il token cambia: aggiorna i client con il nuovo token.
- Se dopo lo scambio del database qualcosa va storto: `Errore dopo lo scambio del database (<errore>). ...` e, se il rollback automatico è incompleto, `Rollback automatico incompleto: recupera manualmente da <nome-backup>.`

**Causa.** Spazio insufficiente sul volume del database o in `%TEMP%` (dove il ripristino estrae l'archivio in una cartella temporanea); backup più grande dei limiti (300 MB compresso, 600 MB decompresso); archivio danneggiato o non generato da OmniLocal; un altro ripristino è già in corso; il database è occupato; dopo lo scambio il processo non riesce a completare il riavvio/migrazione.

**Rimedio passo-passo.**

1. Controlla lo spazio su tutti i volumi e in `%TEMP%`:

```powershell
Get-PSDrive -PSProvider FileSystem |
    Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,2)}}, Root
$env:TEMP
```

Libera spazio sul volume del database e su quello di `%TEMP%`. Il backup richiede almeno lo spazio del database/snapshot più un margine di 1 MB; il ripristino richiede spazio per la copia temporanea estratta, per la migrazione e per il backup di sicurezza. Non cancellare i `.bak-*` se non hai verificato che esista un'altra copia valida.

2. Esporta un backup e controllane il codice HTTP:

```powershell
$backup = Join-Path $root 'backup-omnilocal.zip'
curl.exe -sS -o $backup -w "HTTP %{http_code}`n" -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/backup/export
if ($LASTEXITCODE -ne 0 -or (Get-Item $backup -ErrorAction SilentlyContinue).Length -lt 1000) {
    Get-Content $backup -Raw -ErrorAction SilentlyContinue
}
```

In caso di errore, il corpo del file contiene il JSON con il `detail`. Se il backup è valido, elenca il contenuto:

```powershell
& (Join-Path $root '.venv\Scripts\python.exe') -c "import zipfile, sys; z=zipfile.ZipFile(sys.argv[1]); print('\n'.join(z.namelist())); z.close()" $backup
```

Devono esserci `app_data.db`, `manifest.json` e, se previsto, `config.json`.

3. Se il codice è `507`, libera spazio e ripeti l'export. Se è `413` (`Backup troppo grande` o `Contenuto decompresso troppo grande`), il backup supera i limiti dell'API: riduci i dati multimediali o esegui una copia manuale dell'intera cartella dati (database e file collegati) a server fermo. Se è `503`, attendi che finisca l'attività in corso e riprova: il timeout di attesa è di circa 15 secondi.

4. Per ripristinare, usa il backup esportato (il body è lo zip grezzo, non multipart):

```powershell
curl.exe -sS -X POST -H "X-OmniLocal-Token: $token" -H "Content-Type: application/zip" `
    --data-binary "@$backup" "http://127.0.0.1:8000/api/backup/restore?mode=auto"
```

`mode=auto` ripristina anche `config.json` se è presente nell'archivio; usa `mode=data_only` per mantenere il `config.json` e il token attuali, oppure `mode=data_and_config` per pretendere il ripristino della configurazione (errore 400 se manca `config.json`). Durante il ripristino il servizio entra in manutenzione: le altre API rispondono 503 e `GET /api/status` mostra `maintenance`. Attendi la fine e ricarica la pagina; se la configurazione è stata ripristinata, aggiorna il token nei client.

5. Se il ripristino fallisce dopo lo scambio, segui le istruzioni del messaggio: recupera manualmente dal backup indicato (`<nome-backup>.bak-*` nella cartella del database). Il campo `db_backup` della risposta indica il file di sicurezza creato. A backend fermo:

```powershell
# Eseguire solo dopo aver letto il nome esatto dal messaggio o dal campo db_backup
$bak = Join-Path (Split-Path $dbPath) '<nome-backup-da-recuperare>'
if (-not (Test-Path $bak)) { throw "Backup non trovato: $bak" }
Copy-Item $bak $dbPath -Force
Remove-Item "$dbPath-wal", "$dbPath-shm" -Force -ErrorAction SilentlyContinue
```

Poi riavvia il backend e controlla l'integrità del database (sezione 6).

**Dove guardare i log.** Log del backend; risposta HTTP e corpo JSON (contengono `detail` e, nel ripristino, `db_backup`, `migrations_applied`, `warning`); file `.bak-*` nella cartella del database. Lo scenario "disco pieno" e "database occupato" è coperto dai test automatici in `backend/tests/test_backup.py`; la verifica su un disco fisicamente pieno non è stata eseguita dal vivo: **`DA VERIFICARE NEL REPO`** in `backend/routers/backup.py` e `backend/tests/test_backup.py`.

**Verifica.** L'export restituisce HTTP 200 e uno zip valido; il ripristino restituisce `success: true` (e `restore_mode` atteso); `GET /api/status` torna `online`; i dati ripristinati sono visibili nella UI e l'integrità del database è `ok`.

---

## 8. Server MCP

**Sintomo.** Un server MCP non si connette, un tool non viene eseguito, il server risulta "non trovato", l'azione viene bloccata in sola lettura o un dominio non è autorizzato.

**Messaggio o errore atteso.**

- `Comando stdio mancante.` / `URL server MCP HTTP/SSE mancante.`
- `Server MCP '<id>' non trovato.` / `Server MCP non trovato o disabilitato.`
- `ERROR: Tool MCP '<tool>' non trovato o server disabilitato.`
- `ERROR: Tool '<tool>' non trovato sul server '<nome>'.`
- `ERROR: Il server MCP '<nome>' non e' autorizzato per il dominio '<dominio>'.`
- `ERROR: Il server MCP '<nome>' e' in modalita' Sola Lettura e blocca il comando <tool>. L'utente puo' disattivare 'Sola lettura' nelle Impostazioni -> Connessioni & MCP se desidera consentire modifiche.`
- `ERROR: Esecuzione tool MCP '<tool>' su '<nome>' fallita: <dettaglio>`
- Importazione JSON non valida: `Il JSON deve essere un oggetto con chiave 'mcpServers'.` oppure `Nessuna voce valida trovata in 'mcpServers'.`
- Timeout di inizializzazione: il server non risponde entro il limite di 25 secondi (`MCP_TIMEOUT_SEC`).

**Causa.** Il server MCP non è installato o il comando non è nel PATH del processo backend; manca l'URL per un server HTTP/SSE; il server remoto non è raggiungibile o richiede autenticazione; il server è disabilitato; il tool non esiste; il server è in sola lettura o il dominio non è tra quelli autorizzati; un server lento supera il timeout; il JSON importato non ha la struttura `mcpServers`.

**Rimedio passo-passo.**

1. Verifica che il comando esista e funzioni dal terminale (stesso utente del backend):

```powershell
Get-Command node, npx, uv, python, python3 -ErrorAction SilentlyContinue |
    Select-Object Name, Source
node --version
npx --version
```

Se il server usa `npx`, provalo a mano. Se `npx` non viene risolto, usa il percorso completo di `npx.cmd`:

```powershell
(Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
```

e inserisci quel percorso nel campo comando del server nella UI.

2. Per un server HTTP/SSE controlla l'URL dal terminale:

```powershell
curl.exe -i https://esempio.interno/mcp
```

Se il server richiede un token, configuralo nella scheda del server e verifica che l'URL sia raggiungibile dalla macchina.

3. In **Impostazioni → Connessioni & MCP** premi **Test & Scopri** sul server e controlla i tool elencati. Se il server è stato appena aggiunto o modificato, salva e ripeti il test. Per un file `mcp_config.json` usa **Importa mcp_config.json**: la radice deve essere un oggetto con `mcpServers`.

4. Se il tool è bloccato in scrittura:

- Sola lettura: disattiva `Sola lettura` nella scheda del server (l'azione è consapevole: da quel momento il server può modificare dati).
- Dominio: aggiungi il dominio richiesto tra quelli autorizzati del server.
- Tool non trovato: premi di nuovo **Test & Scopri** e verifica che il nome del tool corrisponda a quello esposto dal server.

5. Se un server lento va in timeout, verifica che non sia bloccato in un prompt di installazione o di autenticazione: eseguilo una volta a mano, completa login/download e riavvia il backend. Il timeout di 25 secondi non è esposto nella UI: **`DA VERIFICARE NEL REPO`** in `backend/mcp_client.py` (`MCP_TIMEOUT_SEC`) se serve renderlo configurabile.

6. Le variabili d'ambiente del backend non vengono passate automaticamente ai server stdio (l'ambiente viene filtrato): dichiara nel campo `env` del server le variabili necessarie.

**Dove guardare i log.** Log del backend; il dettaglio dell'errore compare nel messaggio `ERROR: ...` nel risultato del tool e nella UI. Per i server stdio il loro `stderr` viene incorporato nel dettaglio dell'eccezione (fino a 3 sotto-eccezioni). I server MCP possono avere log propri, ma non c'è un percorso standard: **`DA VERIFICARE NEL REPO`** per il singolo server.

**Verifica.** **Test & Scopri** completa senza errori e mostra i tool; una chiamata a un tool di lettura restituisce un risultato; un tool di scrittura funziona solo dopo aver disattivato la sola lettura e autorizzato il dominio.

---

## 9. CLI degli agenti

**Sintomo.** In modalità agente `cli` il messaggio non viene eseguito, il comando non viene trovato, il processo va in errore o l'esecuzione è bloccata dal Privacy Lock.

**Messaggio o errore atteso.**

- `⚠️ CLI \`<binario>\` non trovato nel PATH di sistema. Installalo o scegli un altro comando nella scheda Agenti.`
- `Comando CLI dell'agente non configurato o non valido. Impostalo nella sezione Agenti.`
- `⚠️ Errore esecuzione agente CLI: <errore>`
- `⚠️ CLI terminato con codice <N>:` seguito da `stderr` (oppure `(nessun output dal comando CLI)`).
- Privacy Lock: `🔒 Privacy Lock attivo: l'esecuzione di agenti CLI esterni è bloccata per questo profilo. Usa un modello locale o un profilo non local_only.`
- `/loop` bloccato: `🔒 Privacy Lock attivo: /loop è bloccato perché usa worker/supervisore e strumenti di rete. Usa un profilo non local_only.`
- `GET /api/system/check-cli` restituisce `installed: false` e un `hint` con le istruzioni di installazione.

**Causa.** Il binario della CLI non è installato o non è nel PATH del processo backend; il preset non corrisponde al comando; il comando custom contiene metacaratteri non ammessi; la CLI richiede un login o una API key che non ha; il profilo ha `local_only` attivo; l'esecuzione supera il timeout di 180 secondi.

**Rimedio passo-passo.**

1. Controlla quali preset sono installati nel PATH visto dal backend:

```powershell
$rows = foreach ($p in 'agy','codex','claude','gemini','aider','noca') {
    try {
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/system/check-cli?preset=$p" -Headers @{ 'X-OmniLocal-Token' = $token }
        [pscustomobject]@{ Preset = $p; Installato = $r.installed; Percorso = $r.path; Suggerimento = $r.hint }
    } catch {
        [pscustomobject]@{ Preset = $p; Installato = $false; Percorso = $null; Suggerimento = $_.Exception.Message }
    }
}
$rows | Format-Table -AutoSize -Wrap
```

Per un comando custom:

```powershell
curl.exe -s -G -H "X-OmniLocal-Token: $token" `
    --data-urlencode "preset=custom" `
    --data-urlencode "custom_cmd=mytool --prompt {prompt}" `
    http://127.0.0.1:8000/api/system/check-cli
```

2. Se il binario manca, installalo e assicurati che sia nel PATH. I comandi suggeriti dal backend sono:

- `agy`: installa Antigravity CLI e accedi una volta con `agy`.
- `codex`: `npm.cmd i -g @openai/codex`, poi `codex login`.
- `claude`: `npm.cmd i -g @anthropic-ai/claude-code`, poi avvia `claude`.
- `gemini`: `npm.cmd i -g @google/gemini-cli`, poi avvia `gemini`.
- `aider`: `pip install aider-chat` e imposta la chiave API necessaria nel terminale.
- `noca`: installa NVIDIA NOCA (OpenShell/Docker su Linux/WSL2). Su Windows nativo la CLI deve comunque essere raggiungibile nel PATH di Windows: **`DA VERIFICARE NEL REPO`** per il supporto nativo (`backend/system.py` e `backend/personas.py`).

Dopo l'installazione riavvia OmniLocal: il processo backend non vede i cambiamenti al PATH fatti mentre è in esecuzione. Verifica con `Get-Command codex, claude, gemini, aider, agy, noca -ErrorAction SilentlyContinue | Select-Object Name, Source`.

3. In **Agenti** scegli il preset corretto oppure `custom`. Il comando custom non passa da una shell: i metacaratteri `; & | < >` e i backtick non sono ammessi; se contiene `{prompt}` viene sostituito, altrimenti il prompt viene aggiunto come ultimo argomento. I preset usano questi argv:

- `agy`: `agy -p <prompt>`
- `codex`: `codex exec <prompt>`
- `claude`: `claude -p <prompt>`
- `gemini`: `gemini -p <prompt>`
- `aider`: `aider --message <prompt> --yes-always --no-git`
- `noca`: `noca run <prompt>`

4. Se compare il messaggio del Privacy Lock, usa un profilo non `local_only` o passa a un modello locale (per `/loop` prova un profilo non `local_only`). Le CLI esterne non vengono eseguite con Privacy Lock attivo.

5. Se la CLI parte ma va in errore, provala manualmente dallo stesso terminale con gli stessi argomenti e controlla il login (es. `codex login`). Le variabili d'ambiente sensibili del backend non vengono passate alla CLI: usa il login persistente della CLI o configura le sue credenziali.

**Dove guardare i log.** L'output (stdout/stderr) viene riportato nel messaggio della chat; non c'è un file di log separato per la CLI. Il log del backend e `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` aiutano per l'avvio, ma l'esito del comando resta nel transcript della chat.

**Verifica.** `check-cli` restituisce `installed: true` con il percorso; in chat il messaggio viene eseguito e compare l'output della CLI; con Privacy Lock attivo il blocco è esplicito e non viene lanciato alcun processo.

---

## 10. SSE mobile, Tailscale e Stop

**Sintomo.** Da telefono o tramite Tailscale lo streaming si interrompe o sembra bloccarsi; dopo una perdita di rete la risposta arriva comunque o resta salvata; premendo Stop la generazione a volte non si ferma; la UI mostra errori di connessione.

**Messaggio o errore atteso.**

- `⚠️ **Errore connessione server GPU:** <dettaglio>. Riprova tra qualche secondo (il modello potrebbe essere in ricaricamento in VRAM).` (se manca il dettaglio: `Connessione interrotta con il server GPU`).
- `Impossibile aprire la chat: connessione al server fallita. Controlla la connessione e riprova.`
- `Errore HTTP <stato>` se il server risponde con un errore non gestito.
- `Stream SSE non disponibile nella risposta HTTP.` se la risposta non contiene il body dello stream.
- Gateway: 499 `Richiesta annullata: client disconnesso.` se il client chiude prima della risposta.
- Lo streaming è progettato per non troncare la risposta alla perdita di rete: la generazione lato server può proseguire fino al completamento e salvare il messaggio. Solo lo Stop esplicito cancella il task.

**Causa.** Rete mobile instabile o cambio Wi-Fi/4G; compilazione/elaborazione lunga senza eventi SSE visibili; sospensione della scheda del browser; VPN o Tailscale non attivo; la disconnessione del client non interrompe il lavoro del server; il pulsante Stop non raggiunge il backend se la rete è già caduta.

**Rimedio passo-passo.**

1. Verifica che il telefono raggiunga il backend. Da telefono apri `http://<lan_ip>:8000/api/status` oppure `https://<tailscale_dns>/api/status`; dal PC controlla l'indirizzo e la rete:

```powershell
$status = curl.exe -s http://127.0.0.1:8000/api/status | ConvertFrom-Json
$status.lan_ip
$status.tailscale_ip
$status.tailscale_dns
Get-ChildItem (Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe') -ErrorAction SilentlyContinue
```

Se usi Tailscale, su entrambi i dispositivi `tailscale status` deve mostrare la connessione attiva. Se il telefono non raggiunge il PC, controlla il firewall di Windows e che il server ascolti su un'interfaccia raggiungibile (non solo `127.0.0.1`). Per WebGPU/PWA da mobile serve HTTPS: vedi sezione 11.

2. Identifica la conversazione attiva e, se serve, interrompila esplicitamente. Il pulsante Stop invoca sia `/api/agent/computer/stop` sia `/api/conversations/<id>/stop`:

```powershell
$convs = curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/conversations | ConvertFrom-Json
$convs | Select-Object -First 10 id, title, updated_at
$convId = 'INCOLLA_QUI_L_ID_CONVERSAZIONE'
curl.exe -s -X POST -H "X-OmniLocal-Token: $token" "http://127.0.0.1:8000/api/conversations/$convId/stop"
```

La risposta attesa è `{"ok": true, "cancelled": true}` se c'era una generazione attiva (`false` se era già finita). Da quel momento il contenuto parziale viene salvato nel turno. Se vuoi fermare anche un task di controllo computer, chiama `POST /api/agent/computer/stop`.

3. Se la connessione cade e vuoi interrompere la generazione, ristabilisci la rete e premi Stop (senza Stop il server continua e salva la risposta al termine). Se il server non è più raggiungibile, l'unico rimedio immediato è riavviarlo; evita di chiudere il processo se non è necessario, perché la risposta parziale viene salvata nel blocco `finally`.

4. Controlla le richieste recenti e i log per capire se il problema è lato rete o modello:

```powershell
curl.exe -s -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/diag/requests
```

Per un client OpenAI-compatibile esterno, gli errori di stream arrivano come evento SSE con `"type": "upstream_error"` e poi `[DONE]`: non sono un troncamento silenzioso. Con 4G instabile aumenta la stabilità della rete (Wi-Fi stabile o Tailscale) e verifica che il proxy/VPN non bufferizzi le risposte SSE.

**Dove guardare i log.** Log del backend per l'inizio/fine generazione e per lo Stop; `GET /api/diag/requests` per le ultime richieste; log del gateway per gli errori upstream. Lato client, la console del browser mostra `Errore streaming: ...`.

**Verifica.** Dopo lo Stop la chiamata a `/api/conversations/<id>/stop` restituisce `cancelled: true`, lo streaming termina subito e il messaggio parziale resta nella conversazione; con la rete stabile lo stream arriva fino a fine risposta anche da mobile/Tailscale.

---

## 11. Certificati Tailscale e HTTPS

**Sintomo.** Il server non parte in HTTPS, il browser segnala un errore di certificato, la WebGPU non è disponibile da mobile oppure il server ripiega in HTTP.

**Messaggio o errore atteso.**

- Errore di richiesta certificato: `[HTTPS] Impossibile ottenere certificato Tailscale (<errore>); avvio in HTTP.`
- Avvio corretto: `Avvio OmniLocal AI HTTPS su https://<host>:<porta> ...`; in HTTP: `Avvio OmniLocal AI HTTP su http://<host>:<porta> ...`.
- Nessun nome MagicDNS/Tailscale disponibile: il server parte in HTTP senza un messaggio dedicato.
- `GET /api/status` espone `tailscale_ip`, `tailscale_dns` e `https_configured`.

**Causa.** Tailscale non è installato o non è connesso; MagicDNS o i certificati HTTPS non sono abilitati nel pannello Tailscale; il certificato in `certs\` è scaduto o non corrisponde al nome; `tailscale cert` fallisce per permessi o login; il server viene avviato senza `--https` e non ci sono certificati in `certs\`.

**Rimedio passo-passo.**

1. Verifica Tailscale e il nome MagicDNS:

```powershell
$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts) { $ts = 'C:\Program Files\Tailscale\tailscale.exe' }
& $ts status
$tsStatus = & $ts status --json | ConvertFrom-Json
$tsStatus.CertDomains
$tsStatus.Self.DNSName
```

Se `tailscale` non viene trovato, installa Tailscale e accedi. Se `CertDomains` è vuoto, abilita MagicDNS e HTTPS Certificates nel pannello di amministrazione Tailscale, poi riprova.

2. Genera o rinnova il certificato per il nome MagicDNS (la cartella `certs\` è nella radice del progetto):

```powershell
$dns = "$($tsStatus.Self.DNSName)".TrimEnd('.')
if (-not $dns) { throw 'Nessun MagicDNS Tailscale disponibile' }
$certsDir = Join-Path $root 'certs'
New-Item -ItemType Directory -Path $certsDir -Force | Out-Null
& $ts cert --cert-file (Join-Path $certsDir "$dns.crt") --key-file (Join-Path $certsDir "$dns.key") $dns
Get-ChildItem $certsDir | Select-Object Name, Length, LastWriteTime
```

Se `tailscale cert` segnala che l'HTTPS non è abilitato, attivalo nel pannello Tailscale. I certificati Tailscale scadono (tipicamente dopo 90 giorni): se il browser segnala un certificato scaduto, ripeti questo comando o rimuovi i vecchi file da `certs\` e riavvia il server con `--https`.

3. Ferma l'eventuale server già in esecuzione e avvia con HTTPS:

```powershell
Set-Location $root
& .\.venv\Scripts\python.exe backend\run_server.py --host 0.0.0.0 --port 8000 --https
```

Il server usa i certificati in `certs\` anche quando `--https` non è passato, se trova una coppia `.crt`/`.key` valida. Con `--host 0.0.0.0` il token è obbligatorio (sezione 2). Non committare i file di `certs\`.

4. Se vuoi mantenere l'accesso solo locale, usa `--host 127.0.0.1` e apri `http://127.0.0.1:8000`: la WebGPU da mobile non sarà disponibile finché non usi HTTPS.

**Dove guardare i log.** Output di avvio del backend (righe `[HTTPS]` e `Avvio OmniLocal AI ...`); `GET /api/status` per `https_configured`, `tailscale_dns` e `tailscale_ip`. I certificati sono in `certs\`.

**Verifica.**

```powershell
curl.exe -sS -o NUL -w "HTTP %{http_code}`n" "https://$dns/api/status"
$s = curl.exe -s "https://$dns/api/status" | ConvertFrom-Json
$s.https_configured
$s.tailscale_dns
```

Il codice deve essere `200` senza errori di certificato, `https_configured` deve essere `true` e da telefono `https://<tailscale_dns>` deve caricare la UI (e abilitare la WebGPU).

**Da verificare.** Il ramo in cui Tailscale è assente o non ha MagicDNS ripiega in HTTP senza un messaggio esplicito: **`DA VERIFICARE NEL REPO`** in `backend/run_server.py` (`ensure_tailscale_certs`) e `backend/projects_manager.py` (`get_https_cert_paths`).

---

## 12. Docker: volumi, healthcheck e token

**Sintomo.** `docker compose up` si rifiuta di partire, il container è `unhealthy`, le API rispondono 401, il container non riesce a scrivere su `/data` o `/models`, oppure da LAN/Tailscale la porta non è raggiungibile.

**Messaggio o errore atteso.**

- `.env` mancante: `Imposta OMNILOCAL_API_TOKEN nel .env` (errore di Compose).
- Token non valido: 401 `Autenticazione richiesta: token API mancante o non valido.`
- Healthcheck: `docker inspect` mostra `starting`, `healthy` o `unhealthy`; il comando interno è `curl -fsS http://127.0.0.1:8000/api/status || exit 1`, con intervallo 30 s, timeout 5 s, `start-period` 30 s e 3 tentativi.
- Permessi: `PermissionError` o `sqlite3.OperationalError: attempt to write a readonly database` nei log del container.
- Porta non raggiungibile da LAN: il compose la pubblica solo su `127.0.0.1` se `OMNILOCAL_BIND` non è impostato.

**Causa.** Manca il file `.env` o la variabile `OMNILOCAL_API_TOKEN`; il container non ha finito l'avvio (il primo avvio può superare i 30 s); l'utente non root del container (UID/GID 1000) non può scrivere su volumi bind; il server è in ascolto ma il healthcheck fallisce; la porta è legata al solo loopback; il token nel `.env` non coincide con quello usato dal client.

**Rimedio passo-passo.**

1. Crea `.env` se manca e verifica la presenza del token (senza stamparlo in chiaro nei log):

```powershell
if (-not (Test-Path .env)) {
    $envToken = [guid]::NewGuid().ToString('N')
    "OMNILOCAL_API_TOKEN=$envToken" | Set-Content .env -Encoding ascii
}
$line = Get-Content .env | Where-Object { $_ -match '^OMNILOCAL_API_TOKEN=' } | Select-Object -First 1
if (-not $line) { throw 'Aggiungi OMNILOCAL_API_TOKEN=<token> al file .env' }
$token = $line.Substring($line.IndexOf('=') + 1)
"Token letto dal .env: $($token.Length) caratteri"
```

2. Avvia (o ricrea dopo una modifica a `.env`) e controlla stato e salute:

```powershell
docker compose up -d --build
docker compose ps
docker inspect --format '{{.State.Health.Status}}' omnilocal-ai
docker compose logs --tail=200 omnilocal
```

Se lo stato è `starting`, attendi ancora; se `unhealthy`, guarda i log e prova il healthcheck dall'interno:

```powershell
docker compose exec omnilocal curl -fsS http://127.0.0.1:8000/api/status
```

3. Verifica il token dall'host:

```powershell
curl.exe -s -o NUL -w "senza token: %{http_code}`n" http://127.0.0.1:8000/api/system/config
curl.exe -s -o NUL -w "con token:   %{http_code}`n" -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/system/config
```

Se ottieni `401` con il token, controlla che il container sia stato ricreato dopo l'ultima modifica a `.env`: `docker compose up -d --force-recreate`.

4. Controlla i permessi dei volumi:

```powershell
docker compose exec omnilocal id
docker compose exec omnilocal ls -ld /data /models
```

L'utente del container ha UID/GID 1000 per default; `id` deve mostrare `uid=1000`. Se `/data` o `/models` non sono scrivibili, correggi il proprietario. Per volumi nominati o bind mount su Linux/WSL:

```powershell
docker compose exec -u root omnilocal chown -R 1000:1000 /data /models
```

Su un host Linux con bind mount puoi anche usare `sudo chown -R 1000:1000 ./data ./models`. Su Windows con Docker Desktop usa i volumi nominati predefiniti (`omnilocal-data`, `omnilocal-models`), che non richiedono `chown` sull'host. Per cambiare UID/GID alla build imposta `OMNILOCAL_UID` e `OMNILOCAL_GID` nel `.env`.

5. Per l'accesso da LAN o Tailscale, imposta nel `.env`:

```powershell
Add-Content .env 'OMNILOCAL_BIND=0.0.0.0'
docker compose up -d
```

Il token resta obbligatorio; prendi le opportune precauzioni di rete. Se non ti serve, lascia il default `127.0.0.1`.

6. I volumi sono nominati: `docker compose down` conserva i dati, mentre `docker compose down -v` elimina anche i volumi (e quindi `config.json`, database e modelli). Fai un backup prima di rimuovere i volumi.

**Dove guardare i log.** `docker compose logs -f omnilocal` (stdout/stderr del backend); `docker inspect --format '{{json .State.Health}}' omnilocal-ai` per l'output dell'healthcheck; `docker compose ps` per lo stato dei container. I dati e i backup sono nei volumi `omnilocal-data` e `omnilocal-models`.

**Verifica.** `docker compose ps` mostra il container `Up` e l'healthcheck `healthy`; `curl.exe http://127.0.0.1:8000/api/status` risponde 200; una chiamata con token risponde 200 e senza token 401; i log non mostrano errori di permessi o di database readonly.

**Da verificare.** In questo ambiente Docker non è installato, quindi i comandi Docker sopra non sono stati eseguiti dal vivo: **`DA VERIFICARE NEL REPO`** su `Dockerfile`, `docker-compose.yml` e `docs/DOCKER.md` (in particolare build, healthcheck e permessi dei volumi). La configurazione di riferimento rimane valida.

---

## Vedi anche

- [README.md](../README.md)
- [INSTALL_WINDOWS.md](INSTALL_WINDOWS.md)
- [DOCKER.md](DOCKER.md)
- [DATA_LIFECYCLE.md](DATA_LIFECYCLE.md)
- [PRIVACY_ENFORCEMENT.md](PRIVACY_ENFORCEMENT.md)
- [TESTING.md](TESTING.md)
