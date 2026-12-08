# OmniLocal Supervised Agent Loop (`Cord.md`)

Questo workspace include **entrambe** le modalità per usare un modello locale veloce (**Qwen4 35B A3B** su Strata o GGUF locale) sotto la supervisione selettiva di un modello più forte:

- **Opzione A — Supervisore Esterno via OpenRouter / API (`--supervisor openrouter`)**
  Il worker locale esegue tutti i passaggi operativi su file e shell a costo zero; OpenRouter interviene **solo** su stallo/errori ripetuti e per la verifica finale sulle prove.
- **Opzione B — Supervisore Esterno CLI / IDE (`--supervisor inbox`, protocollo `Cord.md`)**
  Compatibile con **Antigravity**, **Codex CLI**, **Claude Code**, **Gemini CLI**, **OpenCode** o **Pi (`pi`)**: quando il worker si blocca scrive atomicamente `H1.tmp` -> `H1.md` e legge `REPLY H1` da `R1.md`.

---

## Come usarlo in chat su OmniLocal (Web e Telefono)

1. Vai in **Impostazioni → Agent Loop Supervisionato (`/loop`)** e scegli:
   - **OpenRouter / API Esterna** (usa modello e chiave salvati in Provider Esterno), oppure
   - **Cord.md Inbox** (per far intervenire Antigravity / Codex / altro agente esterno via `H1.md` / `R1.md`).
2. In Chat usa lo slash command **`/loop`**:
   - `/loop Verifica i test del backend e sistemali`
   - oppure forza la modalità al volo:
     - `/loop --openrouter Analizza frontend e rimuovi dead code`
     - `/loop --inbox Controlla la build di Vite e correggi errori`

---

## Come usarlo da terminale (con Antigravity, Codex, Pi o OpenRouter)

### 1. Modalità Supervisore OpenRouter (automatica da terminale)
Assicurati di aver salvato chiave e modello OpenRouter in OmniLocal (o passali via flag):
```powershell
.venv\Scripts\python.exe agent-loop\run_loop.py --supervisor openrouter --goal "Verifica i componenti frontend e lancia lint"
```

### 2. Modalità Supervisore Antigravity / Codex / Claude Code (`Cord.md`)
Lancia il worker locale Qwen4 con inbox condivisa:
```powershell
.venv\Scripts\python.exe agent-loop\run_loop.py --supervisor inbox --goal "Esegui refactor e test"
```
Poi apri **Codex / Antigravity / Claude Code** e passa il file [`Cord.md`](./Cord.md) (oppure [`Cord_Universal.md`](./Cord_Universal.md)) puntandolo alla cartella `agent-loop/inbox/` e a `agent-loop/runtime/.../LOOP_STATE.md`.

### 3. Se vuoi usare esattamente `pi` + `codex` come nel video
1. Installa Pi Agent e (opzionale) Codex CLI:
   ```powershell
   npm install -g @mariozechner/pi-coding-agent @openai/codex
   ```
2. Punta `pi` al server OpenAI-compatibile locale di **Strata** (`http://127.0.0.1:18500/v1`, modello `qwen4-35b-a3b-balanced`).
3. Avvia il tuo supervisore preferito (`codex`, `claude`, `agy` o questa chat Antigravity) con il prompt contenuto in [`agent-loop/Cord.md`](./Cord.md).
