# Appendice desktop Windows

OmniLocal AI Desktop è l'app nativa Windows (`OmniLocal.exe`) che apre la UI
in **Microsoft Edge WebView2**, avvia il backend locale se necessario e resta
in tray. È pensata per Windows 10/11 **x64**; il backend non è incorporato
nell'eseguibile e richiede Python 3.12+ (vedi
[`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)).

Per l'installazione da release, i requisiti e la verifica degli hash vedi
[`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md).

## Architettura

- **`desktop/omnilocal_desktop.py`**: launcher Python. Individua la cartella
  progetto, legge la configurazione del backend, avvia il processo backend se
  non è già attivo, crea la finestra WebView2, la tray e la scorciatoia
  globale.
- **`OmniLocal.exe`**: bundle PyInstaller onefile/windowed di
  `omnilocal_desktop.py`, pywebview, pystray, Pillow e icona. **Non include**
  Python, il backend né il frontend compilato.
- **Backend**: processo separato avviato con
  `.venv\Scripts\python.exe backend\run_server.py --host <host> --port <porta>`
  (o `.venv\Scripts\pythonw.exe` se presente). Il desktop riusa il backend
  già in ascolto su `http://127.0.0.1:<porta>` e ferma solo il processo che ha
  avviato lui.
- **Frontend**: servito dal backend da `frontend/dist`; l'exe carica
  `http://127.0.0.1:<porta>` in WebView2.

### Avvio e comportamento

- **Cartella progetto**: cercata in `OMNILOCAL_ROOT`, nel file
  `omnilocal_root.txt` accanto all'exe, nella cartella dell'exe e nelle cartelle
  superiori; deve contenere `backend/main.py`. Se non viene trovata compare un
  messaggio nativo e l'exe termina con codice 1.
- **Splash**: durante l'attesa del backend viene mostrata una finestra HTML
  locale (`build_splash_html`), poi la UI.
- **Token automatico**: se `backend/config.json` contiene `api_token` (o è
  impostato `OMNILOCAL_API_TOKEN`), il desktop lo salva in `localStorage`
  (`omnilocal_api_token`) solo se non è già presente e ricarica la UI.
- **System Tray**: la chiusura con `X` nasconde la finestra; il menu tray
  permette di aprire/nascondere, ricaricare la UI, aprire nel browser, inviare
  lo STOP all'agente PC, riavviare il backend, attivare l'avvio con Windows e
  uscire.
- **Single-instance**: un mutex Win32 impedisce due istanze e riporta in primo
  piano la finestra esistente.
- **`Alt + Spazio`**: scorciatoia globale per mostrare/nascondere la finestra
  (se già occupata da un'altra app viene ignorata e resta nel log).
- **WebView2 all'avvio**: prima di creare la finestra il desktop controlla il
  registro di Windows (le stesse chiavi usate da `install.ps1`:
  `HKLM/HKCU\...\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`,
  inclusa la vista `WOW6432Node`). Se il runtime manca mostra un `MessageBox`
  nativo con il link al bootstrapper Evergreen
  (<https://developer.microsoft.com/microsoft-edge/webview2/>) e termina con
  codice 1, senza crash.

`DA VERIFICARE NEL REPO`: il messaggio in assenza di WebView2 e l'avvio su una
VM Windows pulita non sono stati provati dal vivo in questo ambiente; il
controllo del registro è coperto da test unitari con registro simulato
(`backend/tests/security/test_desktop_launch.py`).

## Porta, host e token

La configurazione viene da `backend/config.json` (oppure da
`%OMNILOCAL_DATA_DIR%\config.json` se `OMNILOCAL_DATA_DIR` è impostata):

| Impostazione | Config JSON | Variabile d'ambiente | Default |
| --- | --- | --- | --- |
| Porta | `server_port` | `OMNILOCAL_PORT` | `8000` |
| Host del backend | `server_host` | — | `127.0.0.1` senza token; `0.0.0.0` con token |
| Token API | `api_token` | `OMNILOCAL_API_TOKEN` | vuoto |

- Il desktop si collega sempre a `http://127.0.0.1:<porta>`.
- Senza token il backend viene forzato su `127.0.0.1`.
- Con un token, il desktop usa `server_host` se configurato, altrimenti
  `0.0.0.0`; per restare in locale anche con token impostare
  `"server_host": "127.0.0.1"` in `config.json`.
- `OMNILOCAL_INSECURE_LAN` viene rimosso dall'ambiente del backend avviato dal
  desktop.
- Per il controllo del server si usa `GET /api/status`; i dettagli su LAN,
  firewall e token sono in [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md).

## Avvio automatico

Dal menu tray seleziona **Avvia con Windows**. L'opzione scrive il valore
`OmniLocalDesktop` in
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` con il comando
`"<percorso>\OmniLocal.exe" --minimized` (o Python + script se si esegue da
sorgente). Non richiede privilegi di amministratore. Lo stesso menu permette di
disattivarlo; in alternativa eliminare il valore dal registro.

`--minimized` avvia l'app direttamente in tray, senza mostrare la finestra.

## Percorsi di log, configurazione e dati

| Cosa | Percorso |
| --- | --- |
| Stato finestra | `%LOCALAPPDATA%\OmniLocalDesktop\window_state.json` |
| Log backend avviato dal desktop | `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` |
| Profilo WebView2 (cache, storage) | `%LOCALAPPDATA%\OmniLocalDesktop\webview2_profile\` |
| Configurazione backend | `backend\config.json` oppure `%OMNILOCAL_DATA_DIR%\config.json` |
| Database e dati backend | `backend\app_data.db`, `backend\media\` oppure `%OMNILOCAL_DATA_DIR%` |
| Modelli | cartella `models\` (es. `models\llm\`) oppure `MODELS_DIR` |

I log del backend avviato dal desktop vengono accodati a
`backend_desktop.log`; per i crash nativi dell'exe (prima che il logger sia
attivo) usare l'Event Viewer di Windows. Il logger del launcher è
`omnilocal.desktop`.

## Disinstallazione

1. Dal menu tray scegli **Esci da OmniLocal** (chiude anche il backend avviato
   dall'app).
2. Se era attivo **Avvia con Windows**, disattivalo dal menu tray oppure
   elimina il valore `OmniLocalDesktop` da
   `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
3. Elimina `OmniLocal.exe` (o l'intera cartella `%LOCALAPPDATA%\OmniLocal` se
   hai usato `install.ps1`).
4. Elimina `%LOCALAPPDATA%\OmniLocalDesktop` per rimuovere log, preferenze e
   profilo WebView2.
5. Se vuoi rimuovere anche i dati, elimina `backend\config.json`,
   `backend\app_data.db`, `backend\media\` (o la cartella `OMNILOCAL_DATA_DIR`)
   e i modelli scaricati. Conserva questi file se prevedi di reinstallare.

Non vengono creati servizi Windows né voci di disinstallazione in
`Programs and Features`.

## Build e firma dell'eseguibile

Dalla radice del repository:

```powershell
# Build standard (usa il tag Git più recente come versione, oppure 0.0.0-dev)
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1

# Versione esplicita e firma solo se i secret sono configurati
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1 -Version 2.9.0

# Build locale senza firma anche se i secret sono presenti
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1 -SkipSign
```

Lo script crea `.venv-desktop` se assente, installa
`desktop/requirements-desktop.txt`, genera le icone, crea
`desktop/build/version.txt` e `desktop/build/version_info.txt`, compila con
PyInstaller (onefile, windowed, WebView2, pystray) e copia il risultato in
`OmniLocal.exe` nella radice. La versione viene incorporata nelle risorse
dell'exe e controllata subito dopo la copia; una mancata corrispondenza blocca
la build. La firma, se configurata, avviene dopo la copia e prima del calcolo
dell'hash finale.

La versione dell'exe è quella del tag della release (senza prefisso `v`); in
assenza di tag o di `-Version` si usa `0.0.0-dev`. `OmniLocal.exe --version`
stampa `OmniLocal AI <versione>`. In sviluppo la variabile
`OMNILOCAL_DESKTOP_VERSION` può forzare la stringa stampata da `--version`
(usata dai test) senza modificare le risorse dell'exe.

### Firma del codice

Il workflow di release usa i secret GitHub:

- `WINDOWS_CERT_PFX`: certificato PFX codificato in **base64**;
- `WINDOWS_CERT_PASSWORD`: password del PFX.

Non committare mai certificati o password nel repository. Se i due secret non
sono configurati, `build_exe.ps1` produce un exe **unsigned** (non è un errore
di build). Se sono configurati, lo script:

1. scrive il PFX in un file temporaneo;
2. cerca `signtool.exe` (PATH o Windows Kits 10);
3. firma con `signtool sign /fd SHA256 ... /tr http://timestamp.digicert.com /td SHA256`;
4. verifica `Get-AuthenticodeSignature` e fallisce se lo stato non è `Valid`;
5. elimina sempre il PFX temporaneo nel blocco `finally`.

In CI `.github/workflows/release.yml` passa la versione del tag a
`build_exe.ps1`, verifica che `OmniLocal.exe` esista, che la versione
incorporata corrisponda a quella attesa e che la firma sia `Valid` quando i
secret sono presenti; il workflow di release allega `SHA256SUMS`.

Verifica locale:

```powershell
(Get-Item .\OmniLocal.exe).VersionInfo | Format-List FileVersion, ProductVersion
Get-AuthenticodeSignature .\OmniLocal.exe | Format-List Status, StatusMessage, SignerCertificate
Get-FileHash .\OmniLocal.exe -Algorithm SHA256
.\OmniLocal.exe --version
```

- `Valid`: eseguibile firmato con certificato considerato valido da Windows.
- `NotSigned`: normale per le release senza certificato; verificare sempre
  `SHA256SUMS` prima di eseguire.
- `HashMismatch` o `NotTrusted`: non eseguire il file; riscaricarlo dalla
  release ufficiale e segnalare il problema.

Con un exe non firmato SmartScreen può mostrare *Windows protected your PC*:
verifica prima l'hash, poi **Ulteriori informazioni** → **Esegui comunque**
(oppure `Unblock-File .\OmniLocal.exe` dopo aver verificato l'hash). Non
disattivare SmartScreen o Windows Defender per installare OmniLocal.

`DA VERIFICARE NEL REPO`: la firma con un certificato reale e il controllo
`Get-AuthenticodeSignature` sul runner GitHub Actions non sono riproducibili in
locale; la pipeline di rilascio va verificata con i secret configurati.

### Versioni interne

La versione del pacchetto desktop è indipendente dalle versioni interne del
backend e del frontend: al momento `backend/main.py` espone `2.0.0`,
`backend/config.example.json` riporta `2.5.0`, `CHANGELOG.md` arriva a
`2.7.10`, il client Android è `2.8.6` e l'ultimo tag disponibile è `v2.6.30`.
L'allineamento di queste versioni è tracciato separatamente (P2-15); fino ad
allora usare `--version` dell'exe e il tag della release come riferimento del
desktop.

## Aggiornamenti

**Non esiste un updater automatico.** In particolare non viene eseguito alcun
auto-update non firmato: l'aggiornamento è manuale tramite release GitHub.

Procedura consigliata:

1. Dal menu tray scegli **Esci da OmniLocal** e assicurati che il backend sia
   fermo.
2. Fai un backup di `backend\config.json`, `backend\app_data.db`,
   `backend\media\` (o della cartella `OMNILOCAL_DATA_DIR`) e dei modelli.
3. Scarica dalla pagina <https://github.com/todda98/omnilocal-ai/releases>
   la nuova release: `OmniLocal.exe`, lo zip del bundle e `SHA256SUMS`.
4. Verifica gli hash come descritto in
   [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md). Se usi l'installer, riesegui
   `install.ps1` con la versione desiderata; in alternativa sostituisci solo
   `OmniLocal.exe` nella cartella di installazione.
5. Riavvia l'app: `config.json`, `DATA_DIR`, database e modelli non vengono
   sovrascritti dalla sostituzione dell'exe. Se la nuova versione richiede
   dipendenze Python aggiornate, usa `install.ps1` o reinstalla
   `backend/requirements.lock` nel `.venv` del backend.

Non esiste uno storico di migrazioni automatiche documentato per il desktop;
prima di aggiornamenti importanti conserva il backup del punto 2.

## Troubleshooting

### WebView2 Runtime non trovato

- **Verifica**: esegui `.\OmniLocal.exe --version` (deve funzionare anche senza
  WebView2) e controlla le chiavi `EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`
  in `HKLM\SOFTWARE\WOW6432Node`, `HKLM\SOFTWARE` e `HKCU\Software`; in
  alternativa esegui `install.ps1`, che stampa un messaggio esplicito.
- **Rimedio**: installa il bootstrapper Evergreen da
  <https://developer.microsoft.com/microsoft-edge/webview2/> e riavvia
  `OmniLocal.exe` o `install.ps1`. Non serve installare Chromium.

### SmartScreen o eseguibile non firmato

Vedi [SmartScreen, firma e integrità](INSTALL_WINDOWS.md#smartscreen-firma-e-integrità)
e la sezione [Firma del codice](#firma-del-codice). Verifica sempre l'hash
prima di scegliere *Esegui comunque*.

### Porta 8000 occupata o backend non parte

- Controlla il processo in ascolto:
  ```powershell
  Get-NetTCPConnection -LocalPort 8000 -State Listen |
    Select-Object LocalAddress, LocalPort, OwningProcess
  ```
- Cambia `server_port` in `backend\config.json` (o imposta `OMNILOCAL_PORT`) e
  riavvia dal menu tray.
- Leggi `%LOCALAPPDATA%\OmniLocalDesktop\backend_desktop.log` per
  l'errore del backend.

### Python o `.venv` del backend mancante

Il desktop non incorpora Python: se manca `.venv` nella cartella progetto,
l'exe mostra un errore nella splash. Installa Python 3.12+, ricrea il `.venv`
o riesegui `install.ps1`; le dipendenze sono in `backend\requirements.lock`
(vedi [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)).

### La finestra non compare o resta in tray

- Controlla se l'app è già in esecuzione nell'area di notifica: un secondo
  avvio riporta in primo piano la finestra esistente.
- Usa `Alt + Spazio` o il menu tray **Apri OmniLocal AI**.
- Se `Alt + Spazio` era già occupato da un'altra applicazione, il logger
  `omnilocal.desktop` riporta un messaggio informativo; usa il menu tray.
- Per un crash nativo di PyInstaller con `console=False` controlla l'Event
  Viewer di Windows; la riproducibilità di questo caso su VM pulita resta
  `DA VERIFICARE NEL REPO`.
