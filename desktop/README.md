# OmniLocal AI — App Desktop Windows (`OmniLocal.exe`)

App desktop nativa per Windows 10/11 costruita su **Microsoft Edge WebView2** (già integrato in Windows, zero Chromium duplicato) con:

- **Avvio 1-click senza terminale:** se il server backend locale non è già attivo su `:8000`, `OmniLocal.exe` lo avvia automaticamente in background nascosto (`CREATE_NO_WINDOW`) e mostra una splash screen fino a `/api/status` pronto.
- **Token API automatico:** se `backend/config.json` contiene `api_token`, il client desktop lo configura automaticamente al primo avvio (nessun errore `401`).
- **System Tray nativa:** chiudere la finestra con `X` la minimizza nell'area di notifica vicino all'orologio mantenendo attivi server, MCP e agenti pianificati. Tasto destro sulla tray per:
  - *Apri OmniLocal AI* / *Mostra o Nascondi (`Alt+Spazio`)*
  - *Apri nel Browser*
  - *STOP Agente PC (emergenza)*
  - *Riavvia Server Locale*
  - *Avvia con Windows* (toggle registro utente `HKCU\...\Run`)
  - *Esci da OmniLocal* (chiude pulitamente anche il server se avviato dall'app)
- **Scorciatoia globale `Alt + Spazio`:** richiama o nasconde la finestra di OmniLocal da qualunque programma Windows.
- **Single-instance:** un secondo doppio click su `OmniLocal.exe` porta in primo piano la finestra già aperta.
- **WebView2 check:** all'avvio verifica il runtime WebView2 e, se manca, mostra un messaggio nativo con il link al bootstrapper Evergreen.
- **Nessun updater automatico:** gli aggiornamenti sono manuali tramite release GitHub; dettagli, architettura, percorsi, firma e troubleshooting in [`docs/DESKTOP.md`](../docs/DESKTOP.md).

## Compilare l'`.exe`

Fai doppio click su [`build-desktop-exe.bat`](./build-desktop-exe.bat) oppure esegui da PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1

# versione esplicita (default: ultimo tag Git)
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1 -Version 2.9.0

# build senza firma anche con i secret presenti
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1 -SkipSign
```

Il file risultante viene copiato automaticamente nella cartella principale come `OmniLocal.exe`. Se i secret `WINDOWS_CERT_PFX` e `WINDOWS_CERT_PASSWORD` sono configurati, lo script firma l'exe con `signtool` e verifica la firma; senza certificato l'eseguibile è unsigned (vedi [`DESKTOP.md`](../docs/DESKTOP.md#firma-del-codice)). `OmniLocal.exe --version` stampa la versione incorporata.

> Se sposti `OmniLocal.exe` sul Desktop o in un'altra cartella (invece di creare un collegamento), crea un file `omnilocal_root.txt` accanto all'`.exe` contenente il percorso completo della cartella `omnilocal.ai`.
