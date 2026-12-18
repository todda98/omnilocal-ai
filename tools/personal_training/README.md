# Training personale mensile

Obiettivo: un piccolo adapter LoRA che imiti stile/preferenze dell'utente, addestrato
sui dati locali di OmniLocal. La conoscenza stabile resta nelle memorie (RAG): l'adapter
non va usato per "memorizzare" fatti che cambiano spesso.

## Flusso mensile

1. **Raccolta dati (automatica mentre usi l'app)**
   - Memorie attive in `memory_items` (escluse `secret`).
   - Coppie utente/assistente dalle conversazioni.
   - Esempi curati aggiunti dalla UI (Programmi → Training personale) o via API.
   - Lo scheduler (`backend/agent_scheduler.py`) controlla la raccolta ogni minuto: quando
     ci sono `min_new_items` nuovi elementi (default 20) o sono passati `cadence_days`
     giorni (default 30) con nuovi dati, esporta il dataset e scrive un promemoria nella
     chat `Training personale · Promemoria`. Con `auto_train` attivo avvia anche il training.

2. **Dataset**
   - File: `training_data/datasets/<owner>/dataset-YYYYMMDD-HHMMSS.jsonl` + `latest.jsonl`.
   - Preview profilo: `training_data/datasets/<owner>/profile.md`.
   - Formato: `{"messages":[system, user, assistant], "meta": {...}}` per riga.
   - Backup/export manuale: `POST /api/training/dataset/build` oppure
     `python tools/personal_training/export_dataset.py --owner default`.

3. **Training (una volta al mese)**
   - Installa le dipendenze opzionali:
     `.\.venv\Scripts\pip.exe install -r tools\personal_training\requirements-train.txt`
     (o crea un ambiente dedicato e imposta `OMNILOCAL_TRAINING_PYTHON`).
   - Dalla UI: Programmi → Training personale → **Addestra**, oppure
     `POST /api/training/train`, oppure a mano:
     `.\.venv\Scripts\python.exe tools\personal_training\train_lora.py --dataset training_data\datasets\default\latest.jsonl --output-dir training_data\adapters\default\run-YYYYMMDD --base-model unsloth/Qwen3-14B-unsloth-bnb-4bit`
   - Su V100 32GB: QLoRA 4-bit è il default. Se manca VRAM riduci `--max-seq-length` o
     aumenta `--grad-accum`; se la GPU non supporta 4-bit usa `--no-4bit` (molta più VRAM).
   - Output: cartella adapter PEFT + `metrics.json` +, se `convert_lora_to_gguf.py` di
     llama.cpp è trovato (env `LLAMA_CPP_DIR`), `personal-lora.gguf`.
   - Gli adapter LoRA sono legati al modello base: se cambi modello vanno riaddestrati.

4. **Valutazione prima dell'attivazione**
   - Con il modello base attivo: `eval_adapter.py --label base --limit 20`.
   - Attiva l'adapter, ricarica il modello, ripeti con `--label adapter`.
   - I report finiscono in `training_data/evals/`. Se la qualità peggiora, disattiva.

5. **Attivazione e rollback**
   - Programmi → Training personale → Attiva adapter (o `POST /api/training/activate` con
     `{"adapter_path": "training_data/adapters/default/run-.../personal-lora.gguf"}`).
   - Il backend salva `personal_lora_path` / `personal_lora_scale`; `llama_manager` passa
     `--lora` (o `--lora-scaled`) al prossimo caricamento del modello.
   - Rollback immediato: **Disattiva** (o `POST /api/training/deactivate`) e ricarica il modello.

## Note
- `training_data/` è in `.gitignore`: sono dati personali, non finiscono nel repo.
- Il backend e i test funzionano senza `unsloth`/`trl` installati: le API di export e
  configurazione restano attive, il training risponde con un messaggio chiaro se mancano
  le dipendenze.
