# Installazione su Windows

## Prerequisiti

- **Python 3.12+** (la CI usa 3.12; 3.10+ è il minimo dichiarato).
- **Node.js 24+** solo per compilare frontend e app interne.
- Per la GPU NVIDIA: driver CUDA e, se usi llama.cpp, il runtime/binarie
  corrispondenti; in assenza di GPU si può usare la CPU.
- WebView2 per il desktop shell (presente di solito su Windows 11/10 aggiornato).

## Avvio rapido

```powershell
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai

# Build del desktop (OmniLocal.exe in root)
powershell -ExecutionPolicy Bypass -File .\desktop\build_exe.ps1

# Avvio server in produzione o sviluppo
.\avvia-server.bat
# oppure
.\start_server.bat
# HTTPS su Tailscale MagicDNS (richiesto per WebGPU mobile)
.\start_standalone.bat --https
```

Dopo l'avvio apri <http://127.0.0.1:8000>. Se leggerai da un altro dispositivo in
LAN/Tailscale, imposta un token API e usa HTTPS/una rete privata.

## Avvio manuale da clone pulito

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

cd frontend
npm ci
npm run build
cd ..

cd programs\expense-tracker
npm ci
npm run build
cd ..\..

.\.venv\Scripts\python.exe backend\run_server.py --host 127.0.0.1 --port 8000
```

Il backend serve la SPA compilata e le app in `programs/<slug>/dist`. Senza
build del frontend vedrai solo API e file statici esistenti.

## Dati e configurazione

- `OMNILOCAL_DATA_DIR` (default `backend/`): `config.json`, `app_data.db`,
  `media/`, backup.
- `MODELS_DIR` / `models/`: modelli locali (GGUF, voce, immagini).
- Il token API si imposta con `OMNILOCAL_API_TOKEN` o in `config.json`. Il
  bind su interfacce non localhost senza token viene rifiutato salvo override
  esplicito `OMNILOCAL_INSECURE_LAN=1` (sconsigliato).
- Non committare `config.json`, database, modelli o backup: contengono dati
  personali o segreti locali.

## Desktop Windows

`desktop/build_exe.ps1` crea un virtualenv dedicato `.venv-desktop`, installa
`desktop/requirements-desktop.txt` e compila con PyInstaller un eseguibile
`OmniLocal.exe` (WebView2, tray, hotkey). L'eseguibile avvia il backend in
background; verifica i log in caso di mancato avvio.

## Problemi comuni

- **`npm.ps1` bloccato dalla policy**: usa `npm.cmd` o esegui `npm` in una
  shell con policy adeguata; la CI resta il riferimento.
- **Porta 8000 occupata**: cambia `--port` o ferma il processo precedente.
- **Modello non trovato**: controlla `MODELS_DIR`, scarica dal Model Hub o
  copia il GGUF in `models/llm/`.
- **Build frontend mancante**: esegui `npm run build` in `frontend/`; gli errori
  di 404 su `/apps/...` indicano che manca la build dell'app corrispondente.
- **Privacy Lock attivo**: con `local_only` sono bloccati provider esterni,
  rete, MCP, CLI e TTS cloud; vedi
  [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
