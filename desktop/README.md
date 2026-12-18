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

## Compilare l'`.exe`

Fai doppio click su [`build-desktop-exe.bat`](./build-desktop-exe.bat) oppure esegui da PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1
```

Il file risultante viene copiato automaticamente nella cartella principale come `OmniLocal.exe`.

> Se sposti `OmniLocal.exe` sul Desktop o in un'altra cartella (invece di creare un collegamento), crea un file `omnilocal_root.txt` accanto all'`.exe` contenente il percorso completo della cartella `omnilocal.ai`.
