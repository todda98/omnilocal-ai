# Installazione su Windows

OmniLocal AI supporta Windows 10/11 x64. L'app desktop usa Edge WebView2, avvia
il backend locale e resta in tray. Il backend può essere eseguito anche da
sorgente o in Docker (vedi [`DOCKER.md`](DOCKER.md)).

Architettura desktop, porte/host/token, avvio automatico, percorsi di log,
disinstallazione, firma, aggiornamenti manuali e troubleshooting sono descritti
in [`DESKTOP.md`](DESKTOP.md).

## Prerequisiti

- **Windows 10 o Windows 11 x64**.
- **WebView2 Runtime** (Evergreen). Spesso è già presente su Windows aggiornato;
  in assenza l'installer lo segnala con il link al bootstrapper.
- **Python 3.12+** per il backend (non è incorporato in `OmniLocal.exe`).
  Scaricalo da <https://www.python.org/downloads/windows/> e seleziona
  *Add python.exe to PATH*. In alternativa `py -3.12` deve essere disponibile.
- **Node.js 24+** solo per compilare il frontend o eseguire da sorgente.
- **VC++ Redistributable x64** solo se l'eseguibile segnala DLL mancanti
  (es. `VCRUNTIME140.dll` o `MSVCP140.dll`): installalo da
  <https://aka.ms/vs/17/release/vc_redist.x64.exe>. Non è stato possibile
  verificarlo in CI su una VM pulita senza l'eseguibile compilato.
- Connessione a Internet per scaricare la release e le dipendenze Python da
  PyPI durante la prima installazione.

## Installazione da release (consigliata)

Dalla pagina <https://github.com/todda98/omnilocal-ai/releases> scarica:

- `OmniLocal.exe`;
- `omnilocal-ai-<versione>-windows.zip` (backend, frontend compilato, app
  Expense Tracker, README, LICENSE, documentazione);
- `SHA256SUMS`.

Poi, da PowerShell nella cartella dei download:

```powershell
# Verifica gli hash rispetto a SHA256SUMS
$rows = Get-Content .\SHA256SUMS | ForEach-Object {
    if ($_ -match '^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') {
        [pscustomobject]@{ Hash = $Matches[1].ToLowerInvariant(); File = $Matches[2] }
    }
}
foreach ($r in $rows) {
    $actual = (Get-FileHash -LiteralPath $r.File -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $r.Hash) { throw "Hash non valido per $($r.File)" }
    Write-Host "OK $($r.File)"
}
```

Se gli hash corrispondono, esegui l'installer (recupera `install.ps1` dal
repository clonandolo o scaricando il codice sorgente):

```powershell
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai

# Installa l'ultima release in %LOCALAPPDATA%\OmniLocal
powershell -ExecutionPolicy Bypass -File .\install.ps1

# Versioni specifiche o cartella diversa
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Version v2.9.0
powershell -ExecutionPolicy Bypass -File .\install.ps1 -InstallDir "D:\Apps\OmniLocal"
```

`install.ps1` controlla Windows/WebView2/Python, scarica `OmniLocal.exe`, lo zip
e `SHA256SUMS`, verifica gli hash, estrae il bundle, crea `.venv` e installa
`backend\requirements.lock` (se presente) o `backend\requirements.txt`, quindi
crea la scorciatoia **OmniLocal AI** nel menu Start. Non usa `Invoke-Expression`
e non esegue script remoti; le dipendenze Python vengono installate da PyPI.

Installazione manuale equivalente:

```powershell
Expand-Archive .\omnilocal-ai-<versione>-windows.zip -DestinationPath "$env:LOCALAPPDATA\OmniLocal"
Copy-Item .\OmniLocal.exe "$env:LOCALAPPDATA\OmniLocal\OmniLocal.exe"

cd "$env:LOCALAPPDATA\OmniLocal"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements.lock
# se requirements.lock non esiste: -r backend\requirements.txt
```

## Primo avvio e configurazione

Avvia **OmniLocal AI** dal menu Start o con
`"$env:LOCALAPPDATA\OmniLocal\OmniLocal.exe"`. Al primo avvio il backend crea
`backend\config.json` e genera automaticamente `api_token`; conserva il file
perché contiene il token e le impostazioni locali.

- **Dati**: `backend\config.json`, `backend\app_data.db`, `backend\media\`.
  Per spostarli imposta `OMNILOCAL_DATA_DIR`.
- **Modelli**: per default `models\` (es. `models\llm\`) oppure `MODELS_DIR`.
  I modelli non sono inclusi nel bundle e vanno scaricati dal Model Hub o
  copiati a mano.
- **Log desktop/backend**: `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log`
  e `window_state.json` nella stessa cartella.
- **Porta**: predefinita `8000`; si cambia con `server_port` in
  `config.json` o con `OMNILOCAL_PORT`.

## SmartScreen, firma e integrità

Le release sono **non firmate** finché il repository non ha i secret
`WINDOWS_CERT_PFX` (certificato PFX in base64) e `WINDOWS_CERT_PASSWORD`
configurati. In quel caso il workflow di release firma `OmniLocal.exe` con
`signtool` e timestamp; nessun certificato è committato nel repository.
Dettagli su build, firma e verifica in [`DESKTOP.md`](DESKTOP.md#build-e-firma-delleseguibile).

Con eseguibile non firmato SmartScreen può mostrare *Windows protected your PC*:

1. verifica prima `SHA256SUMS` con il comando qui sopra;
2. seleziona **Ulteriori informazioni** → **Esegui comunque** (oppure
   `Unblock-File .\OmniLocal.exe` per rimuovere il Mark-of-the-Web, sempre dopo
   aver verificato l'hash);
3. non disattivare SmartScreen o Windows Defender per installare OmniLocal.

Verifica della firma quando disponibile:

```powershell
Get-AuthenticodeSignature .\OmniLocal.exe | Format-List Status, StatusMessage, SignerCertificate
```

- `Valid` con firmatario atteso: eseguibile firmato e non alterato.
- `NotSigned`: normale per le release attuali senza certificato; confronta lo
  SHA256 con `SHA256SUMS` prima di eseguire.
- `HashMismatch` o `NotTrusted`: non eseguire il file e segnala il problema.

## Firewall, porta 8000, token e LAN/Tailscale

- Senza token il desktop avvia il backend in ascolto su `127.0.0.1`: è
  raggiungibile solo dal PC. Se in `config.json` è presente `api_token`, il
  desktop usa `server_host` (default `0.0.0.0`) e richiede il token sulle API
  protette. Per restare in locale anche con token impostato, imposta
  `"server_host": "127.0.0.1"` in `config.json` e riavvia.
- Per la LAN o Tailscale usa un token robusto (quello generato o
  `OMNILOCAL_API_TOKEN`) e apri la porta solo sul profilo di rete privato:
  ```powershell
  # Da PowerShell amministratore, solo se serve l'accesso da altri dispositivi
  New-NetFirewallRule -DisplayName "OmniLocal AI (LAN/Tailscale)" `
    -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
  ```
  Non esporre la porta 8000 direttamente su Internet: usa Tailscale, HTTPS e un
  reverse proxy. Su Windows `start_standalone.bat --https` o
  `backend\run_server.py --https` abilitano HTTPS con certificati Tailscale;
  entrambi ascoltano su `0.0.0.0` e richiedono quindi `OMNILOCAL_API_TOKEN`
  (oppure `api_token` in `config.json`), altrimenti il server non parte.
- Le API protette accettano `Authorization: Bearer <token>` oppure
  `X-OmniLocal-Token: <token>`; `/api/status` è pubblica. Esempio:
  ```powershell
  $token = (Get-Content .\backend\config.json -Raw | ConvertFrom-Json).api_token
  curl.exe -i http://127.0.0.1:8000/api/status
  curl.exe -i http://127.0.0.1:8000/api/system/config   # senza token: 401
  curl.exe -i -H "X-OmniLocal-Token: $token" http://127.0.0.1:8000/api/system/config
  ```

## Problemi comuni

### Windows protected your PC / SmartScreen

- **Verifica**: `Get-Content .\SHA256SUMS` e `Get-FileHash .\OmniLocal.exe -Algorithm SHA256`.
- **Rimedio**: confronta l'hash; se coincide, *Ulteriori informazioni* →
  *Esegui comunque*. Se non coincide, riscarica dalla release ufficiale.

### WebView2 Runtime missing

- **Verifica**: l'installer controlla le chiavi
  `HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`
  e il pacchetto `Microsoft.Win32WebView2`; anche il desktop controlla il
  registro all'avvio e mostra un messaggio nativo con il link al download. In
  alternativa esegui `install.ps1` e leggi il messaggio.
- **Rimedio**: installa il bootstrapper Evergreen da
  <https://developer.microsoft.com/microsoft-edge/webview2/> e rilancia
  `install.ps1` o l'eseguibile. Non serve Chromium. Dettagli in
  [`DESKTOP.md`](DESKTOP.md#webview2-runtime-non-trovato).

### Porta 8000 occupata

- **Verifica**:
  ```powershell
  Get-NetTCPConnection -LocalPort 8000 -State Listen |
    Select-Object LocalAddress, LocalPort, OwningProcess
  Get-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess
  ```
- **Rimedio**: chiudi il processo che occupa la porta oppure imposta
  `server_port` in `config.json` (o `OMNILOCAL_PORT`) e riavvia. Se hai cambiato
  porta, aggiorna anche firewall e reverse proxy.

### 401 Autenticazione richiesta

- **Verifica**: `curl.exe -i http://127.0.0.1:8000/api/system/config` deve dare
  `401`; con `-H "X-OmniLocal-Token: $token"` deve dare `200`. Controlla che il
  token usato coincida con `api_token` in `config.json` o con
  `OMNILOCAL_API_TOKEN`.
- **Rimedio**: imposta l'header `Authorization: Bearer <token>` o
  `X-OmniLocal-Token`; se il desktop ha un token diverso da quello atteso,
  riavvia il backend dopo aver aggiornato `config.json`. Un vecchio token in un
  altro dispositivo/browser produce 401 finché non viene aggiornato.

### Token perso o da rigenerare

- **Verifica**: `(Get-Content .\backend\config.json -Raw | ConvertFrom-Json).api_token`.
  Se manca la chiave o il file, il backend non protegge le API.
- **Rimedio**: aggiungi o sostituisci `api_token` in `backend\config.json` con
  un valore casuale robusto e riavvia il backend (gli altri dispositivi devono
  usare il nuovo token). Il file deve restare JSON UTF-8 senza BOM; questo
  comando evita problemi di BOM:
  ```powershell
  $env:NEW_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
  & .\.venv\Scripts\python.exe -c "import json, os, pathlib; p=pathlib.Path('backend/config.json'); d=json.loads(p.read_text(encoding='utf-8')); d['api_token']=os.environ['NEW_TOKEN']; p.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding='utf-8')"
  Remove-Item Env:\NEW_TOKEN
  ```
  In alternativa imposta `OMNILOCAL_API_TOKEN` (ha precedenza) o, solo se accetti
  di perdere le impostazioni, fai un backup e rimuovi `backend\config.json`:
  al riavvio viene rigenerato con un nuovo token.

### Il backend non parte

- **Verifica**: leggi le ultime righe di
  `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log`; poi prova il backend
  manualmente:
  ```powershell
  cd "$env:LOCALAPPDATA\OmniLocal"
  .\.venv\Scripts\python.exe .\backend\run_server.py --host 127.0.0.1 --port 8000
  ```
- **Rimedio**: se manca `.venv` o un modulo, reinstalla con `install.ps1`. Se
  compare l'errore di sicurezza su host non-localhost senza token, imposta
  `OMNILOCAL_API_TOKEN` o usa `--host 127.0.0.1`. Controlla che `backend\main.py`
  esista e che l'antivirus non abbia messo in quarantena file del bundle.

### Modello mancante

- **Verifica**: `Get-ChildItem .\models`, `Get-ChildItem .\models\llm` e
  `$env:MODELS_DIR`; controlla `primary_models_dir` in `config.json`.
- **Rimedio**: scarica il modello dal Model Hub dell'app oppure copia il file
  GGUF in `models\llm\`; imposta `MODELS_DIR` prima di avviare se usi un'altra
  cartella. Un modello troppo grande per la RAM/VRAM può sembrare "mancante":
  controlla i requisiti e il log.

### Crash all'avvio

- **Verifica**: avvia il backend da PowerShell come sopra per vedere l'errore;
  controlla `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` e Visualizza
  eventi di Windows → Registri applicazioni.
- **Rimedio**: reinstalla WebView2 e, se richiesto, VC++ Redistributable x64;
  verifica di avere spazio libero in `%TEMP%` (l'eseguibile onefile si estrae
  lì); prova a spostare l'eseguibile in una cartella locale non sincronizzata
  (OneDrive/antivirus possono bloccare l'avvio). Per un crash del backend
  riparti dal punto precedente.

## Eseguire da sorgente

```powershell
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements.lock

cd frontend
npm.cmd ci
npm.cmd run build
cd ..\programs\expense-tracker
npm.cmd ci
npm.cmd run build
cd ..\..

.\.venv\Scripts\python.exe backend\run_server.py --host 127.0.0.1 --port 8000
```

Per ricompilare l'eseguibile desktop:

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1
```

## Disinstallazione

Chiudi OmniLocal, poi elimina la cartella di installazione (default
`%LOCALAPPDATA%\OmniLocal`), la scorciatoia Start Menu, la cartella
`%LOCALAPPDATA%\OmniLocalDesktop` e l'eventuale voce di avvio automatico creata
dal menu tray. Se hai spostato i dati con `OMNILOCAL_DATA_DIR`, elimina anche
quella cartella solo dopo averne fatto backup.

Vedi anche [`DOCKER.md`](DOCKER.md), [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md),
[`TESTING.md`](TESTING.md) e [`FAILURE_MODES.md`](FAILURE_MODES.md).
