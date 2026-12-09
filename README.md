# OmniLocal AI

Studio di AI ibrido: inferenza LLM locale (llama.cpp + GPU NVIDIA), generazione
immagini, voce, modalità agent e workspace progetti — con web UI, app Android
(APK) ed estensione Chrome, tutti collegati a un unico server Python/FastAPI.

## Requisiti

- Windows 10/11 con **Python 3.10+** (testato con 3.12)
- GPU NVIDIA per l'inferenza locale (facoltativa: configurabili anche provider
  API esterni o Strata)
- Node.js 20+ **solo** se vuoi modificare/ricompilare la UI o l'APK

## Avvio rapido

1. Doppio click su **`avvia-server.bat`** — al primo avvio crea il `.venv`
   locale e installa le dipendenze da `backend/requirements.txt`.
2. Apri **http://127.0.0.1:8000** nel browser.

Variante per sviluppo: `start_server.bat` è identico ma avvia il server con
`--reload` (riavvio automatico a ogni modifica al codice backend).

## Esposizione in rete e token API

Il server viene avviato su `0.0.0.0:8000`. Da qui tre scenari:

| Scenario | Come | Quando |
|---|---|---|
| **Solo locale** (consigliato se usi il PC da solo) | Dalla cartella `backend`: `..\.venv\Scripts\python.exe run_server.py --host 127.0.0.1 --port 8000` | Nessun token necessario, il server non è raggiungibile dalla rete |
| **LAN / Tailscale con token** (consigliato per telefono) | Imposta un token (vedi sotto) e avviano con `avvia-server.bat` | UI web, APK ed estensione inviano il token alle API |
| **LAN aperta senza token** | Imposta `OMNILOCAL_INSECURE_LAN=1` prima dell'avvio (viene mostrato un warning) | Solo reti fidate; il server parte comunque |

Senza token configurato, un avvio su `0.0.0.0` viene **rifiutato** con
istruzioni a schermo: è il guard anti-esposizione accidentale.

### Generare e configurare il token

```powershell
[guid]::NewGuid().ToString('N')   # → esempio: 9f2c4a1b7e3d4c8fa6b5d0e21c9a8f73
```

Poi impostalo **una** delle due vie sul server:

- variabile d'ambiente `OMNILOCAL_API_TOKEN`, oppure
- `"api_token": "..."` in `backend/config.json` (copia da
  `backend/config.example.json`; il file è gitignored, non finisce su GitHub).

Lo **stesso token** va poi incollato nei client:

- **Web UI**: Impostazioni → "Indirizzo Endpoint Server PC" → campo *Token API* → Salva (resta solo sul dispositivo).
- **APK Android**: stesso campo nelle impostazioni dell'app.
- **Estensione Chrome**: ha il proprio campo token nel sidepanel.

## Collegare il telefono (APK)

1. Dal browser del PC (o del telefono sulla stessa rete) apri
   `http://<IP-PC>:8000/api/download-apk` e scarica l'APK.
2. Sul telefono installa l'APK (consenti "origini sconosciute" se richiesto).
3. nell'app: Impostazioni → indirizzo server (`http://<IP-PC>:8000`, oppure
   l'IP Tailscale se sei fuori casa) → incolla il token → Salva.

## Configurazione

Copia `backend/config.example.json` in `backend/config.json` e modifica i
campi (percorso modelli, database, dispositivo, porte…). `config.json` è
escluso dal versioning.

## Sviluppo

- **Test backend**: `cd backend` → `..\.venv\Scripts\python.exe -m pytest`
  (25 test: auth, sandbox workspace, API). Dipendenze dev in
  `backend/requirements-dev.txt`.
- **Frontend**: `cd frontend` → `npm install`, `npm run dev` (Vite con
  hot-reload) oppure `npm run build` (la dist viene servita dal backend).
- **Ricostruire l'APK**: dopo `npm run build` → `npm exec cap sync android`,
  poi `cd android` → `.\gradlew.bat assembleDebug`; l'APK è in
  `app\build\outputs\apk\debug\app-debug.apk` (da copiare in root come
  `omnilocal-ai.apk`, che il server serve via `/api/download-apk`).
- **Struttura backend**: `main.py` è il composition root (app, middleware,
  CORS, startup); le rotte sono in `routers/` (system, models, chat, media,
  projects, voice, agent, mesh); helper condivisi in `server_core.py`.

## Note di sicurezza

- CORS same-origin di default (più regex per le estensioni browser); per lo
  sviluppo cross-origin usa `OMNILOCAL_CORS_ORIGINS` (elenco separato da virgole).
- Il token è confrontato in constant-time; le rotte `/api/status`,
  `/api/mesh/status` e `/api/download-apk` sono escluse dall'autenticazione.
- Non committare mai `backend/config.json`, database o certificati: sono
  già coperti dal `.gitignore`.