# Test e verifiche

La CI in `.github/workflows/ci.yml` esegue quattro job: backend con coverage,
validazione percorsi Windows, build/lint/test frontend ed Expense Tracker. Un
cambio è considerato verificato quando la CI è verde sul commit.

## Backend

Da `backend/`, con il Python del virtualenv:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m pytest --cov=. --cov-report=term --cov-fail-under=48 -q
```

- La suite non richiede GPU, Internet o pesi reali: rete, motori vocali, worker
  e processi esterni sono simulati nei test.
- I test che servono `/apps/expense-tracker/` usano la build Vite reale in
  `programs/expense-tracker/dist`; in CI viene compilata prima di pytest.
- I test di sicurezza sono in `backend/tests/security/` e in
  `backend/tests/test_privacy_enforcement.py`.
- Non usare `skip`/`xfail` per nascondere fallimenti: vanno corretti o
  documentati come limite noto.
- I test non devono toccare `scratch/computer_agent/STOP` né file esterni al
  repository.

## Frontend ed Expense Tracker

CI esegue, nelle rispettive cartelle:

```bash
npm ci
npm run lint
npm test
npm run build
```

In locale su Windows il comando `npm` può essere bloccato dalla policy di
esecuzione degli script PowerShell (`npm.ps1`): in tal caso usa `npm.cmd` o
affidati alla CI. La build del frontend serve anche al backend per la SPA.

## Verifiche manuali non automatizzabili in CI

Alcune funzioni dipendono da hardware o servizi esterni e richiedono una smoke
test manuale prima di una release:

- avvio reale di llama.cpp e download di un modello;
- Desktop Windows `OmniLocal.exe` e WebView2;
- sintesi vocale reale con Piper/Qwen3-TTS/LuxTTS e Live Voice;
- generazione immagini con `media_venv` e GPU;
- server MCP reali, agenti CLI, PC control e Android su dispositivo;
- esposizione LAN/Tailscale con token.

Quando una verifica manuale non è stata eseguita, dichiaralo nel report del
cambiamento invece di dedurla dai test automatici.

## Coverage

La soglia minima in CI è **48%** (`--cov-fail-under=48`); il report è caricato
come artefatto `backend-coverage`. La soglia è una rete di sicurezza, non
un obiettivo: aggiungi test per il codice nuovo.
