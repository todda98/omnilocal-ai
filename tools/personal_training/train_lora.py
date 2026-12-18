r"""Addestra un adapter LoRA personale (QLoRA) dal dataset JSONL di OmniLocal.

Si aspetta righe JSON con `{"messages": [{"role": "system"|"user"|"assistant", "content": "..."}]}`.
Usa Unsloth + TRL; va eseguito con un Python dove sono installate le dipendenze
di `tools/personal_training/requirements-train.txt` (puoi indicarlo con la
variabile d'ambiente OMNILOCAL_TRAINING_PYTHON lato backend).

Esempio:
    .\.venv\Scripts\python.exe tools\personal_training\train_lora.py ^
        --dataset training_data\datasets\default\latest.jsonl ^
        --output-dir training_data\adapters\default\run-YYYYMMDD ^
        --base-model unsloth/Qwen3-14B-unsloth-bnb-4bit
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def load_jsonl(path: Path, limit: int = 0) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except Exception as exc:
                raise ValueError(f"Riga {lineno} non è JSON valido: {exc}")
            msgs = item.get("messages")
            if not isinstance(msgs, list) or not any(isinstance(m, dict) and m.get("role") == "assistant" and str(m.get("content") or "").strip() for m in msgs):
                raise ValueError(f"Riga {lineno}: manca un messaggio assistant valido")
            rows.append({"messages": msgs})
            if limit and len(rows) >= limit:
                break
    return rows


def find_convert_script() -> Optional[Path]:
    env_dir = os.environ.get("LLAMA_CPP_DIR", "").strip()
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / "convert_lora_to_gguf.py")
    which = shutil.which("convert_lora_to_gguf.py")
    if which:
        candidates.append(Path(which))
    candidates.extend([
        ROOT / "llama.cpp" / "convert_lora_to_gguf.py",
        ROOT.parent / "llama.cpp" / "convert_lora_to_gguf.py",
        ROOT / "tools" / "llama.cpp" / "convert_lora_to_gguf.py",
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def convert_to_gguf(output_dir: Path) -> str:
    script = find_convert_script()
    if not script:
        log("convert_lora_to_gguf.py non trovato: salto la conversione GGUF (imposta LLAMA_CPP_DIR per abilitarla).")
        return ""
    out_file = output_dir / "personal-lora.gguf"
    cmd = [sys.executable, str(script), str(output_dir), "--outfile", str(out_file), "--outtype", "f16"]
    log("Conversione adapter in GGUF: " + " ".join(cmd))
    try:
        proc = subprocess.run(cmd, cwd=str(script.parent), capture_output=True, text=True, timeout=1800)
        if proc.returncode != 0:
            log("Conversione GGUF fallita (puoi convertirla a mano in seguito):")
            log((proc.stderr or proc.stdout or "")[-2000:])
            return ""
        if out_file.is_file():
            log(f"Adapter GGUF pronto: {out_file}")
            return str(out_file)
        log("Conversione completata ma file GGUF non trovato.")
        return ""
    except Exception as exc:
        log(f"Conversione GGUF non riuscita: {exc}")
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Training LoRA personale OmniLocal (Unsloth/QLoRA)")
    parser.add_argument("--dataset", required=True, help="File JSONL con messaggi chat")
    parser.add_argument("--output-dir", required=True, help="Cartella dove salvare l'adapter")
    parser.add_argument("--base-model", default="unsloth/Qwen3-14B-unsloth-bnb-4bit", help="Modello base HuggingFace/Unsloth")
    parser.add_argument("--owner", default="default")
    parser.add_argument("--max-seq-length", type=int, default=2048)
    parser.add_argument("--epochs", type=float, default=2.0)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0, help="Usa solo i primi N esempi (0 = tutti)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-4bit", action="store_true", help="Disabilita il caricamento 4-bit (più VRAM)")
    parser.add_argument("--no-fp16", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Valida solo il dataset, senza training")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.is_absolute():
        dataset_path = ROOT / dataset_path
    if not dataset_path.is_file():
        log(f"Dataset non trovato: {dataset_path}")
        return 2
    try:
        rows = load_jsonl(dataset_path, args.limit)
    except Exception as exc:
        log(f"Dataset non valido: {exc}")
        return 2
    if not rows:
        log("Dataset vuoto: impossibile addestrare.")
        return 2
    log(f"Dataset: {len(rows)} esempi da {dataset_path}")
    if args.dry_run:
        log("Dry-run completato (nessun training eseguito).")
        return 0

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        import torch
        from datasets import Dataset
        from unsloth import FastLanguageModel
        from trl import SFTTrainer
        from transformers import TrainingArguments
    except Exception as exc:
        log("Dipendenze training mancanti. Installa con: pip install -r tools/personal_training/requirements-train.txt")
        log(f"Dettaglio: {exc}")
        return 3

    started = time.time()
    log(f"Carico il modello base {args.base_model} ...")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base_model,
        max_seq_length=args.max_seq_length,
        dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        load_in_4bit=not args.no_4bit,
    )
    if getattr(tokenizer, "chat_template", None) is None:
        log("Attenzione: il tokenizer non ha un chat_template; il trainer userà il formato di default del modello.")
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_r,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=args.lora_alpha,
        lora_dropout=0.0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=args.seed,
    )

    dataset = Dataset.from_list(rows)
    train_args = TrainingArguments(
        output_dir=str(output_dir / "checkpoints"),
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        warmup_steps=5,
        num_train_epochs=args.epochs,
        learning_rate=args.learning_rate,
        fp16=(not args.no_fp16) and torch.cuda.is_available(),
        bf16=False,
        logging_steps=1,
        optim="adamw_8bit" if not args.no_4bit else "adamw_torch",
        weight_decay=0.01,
        lr_scheduler_type="linear",
        seed=args.seed,
        report_to="none",
        save_strategy="no",
        dataloader_num_workers=0,
    )

    import inspect
    trainer_kwargs: Dict[str, Any] = {
        "model": model,
        "train_dataset": dataset,
        "args": train_args,
    }
    sig = inspect.signature(SFTTrainer.__init__).parameters
    if "processing_class" in sig:
        trainer_kwargs["processing_class"] = tokenizer
    elif "tokenizer" in sig:
        trainer_kwargs["tokenizer"] = tokenizer
    if "max_seq_length" in sig:
        trainer_kwargs["max_seq_length"] = args.max_seq_length

    trainer = SFTTrainer(**trainer_kwargs)
    log("Avvio training...")
    train_result = trainer.train()
    log("Training completato, salvo l'adapter...")
    model.save_pretrained(str(output_dir))
    try:
        tokenizer.save_pretrained(str(output_dir))
    except Exception:
        pass
    metrics: Dict[str, Any] = {
        "owner": args.owner,
        "base_model": args.base_model,
        "examples": len(rows),
        "epochs": args.epochs,
        "lora_r": args.lora_r,
        "elapsed_sec": round(time.time() - started, 1),
        "train_loss": getattr(train_result, "training_loss", None),
    }
    try:
        metrics["train_runtime"] = getattr(train_result, "metrics", {}).get("train_runtime")
    except Exception:
        pass
    gguf = convert_to_gguf(output_dir)
    if gguf:
        metrics["gguf_adapter"] = gguf
    (output_dir / "training_meta.json").write_text(
        json.dumps({**metrics, "created_at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    log("Fatto: " + json.dumps(metrics, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
