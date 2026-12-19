"""Training personale mensile.

Flusso:
1. L'uso quotidiano di OmniLocal (memorie, chat, esempi curati) alimenta il dataset.
2. `build_dataset` esporta JSONL con prompt di sistema (profilo stabile) + coppie
   utente/assistente in `training_data/datasets/<owner>/`.
3. `launch_training` avvia in background `tools/personal_training/train_lora.py`
   (Unsloth/QLoRA) e registra l'esito in `training_runs`.
4. `activate_adapter` salva `personal_lora_path` nelle impostazioni: llama-server
   lo carica al prossimo caricamento del modello (`--lora`). Rollback = deactivate.
5. Lo scheduler mensile (`agent_scheduler.maybe_training_export`) esporta il
   dataset quando ci sono abbastanza nuovi dati o è trascorsa la cadenza.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import database

ROOT = Path(__file__).resolve().parents[3]
TRAINING_ROOT = Path(os.environ.get("OMNILOCAL_TRAINING_DIR", "").strip() or (ROOT / "training_data")).resolve()
TRAIN_SCRIPT = ROOT / "tools" / "personal_training" / "train_lora.py"
TRAIN_REQUIREMENTS = ROOT / "tools" / "personal_training" / "requirements-train.txt"
DEFAULT_BASE_MODEL = "unsloth/Qwen3-14B-unsloth-bnb-4bit"
MAX_MEMORY_CHARS = 900
MAX_PROFILE_CHARS = 7000
MAX_USER_CHARS = 3500
MAX_ASSISTANT_CHARS = 5000
DIGEST_TITLES = {"Dispensa · Avvisi", "Training personale · Promemoria"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except Exception:
        return str(path)


def _resolve(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (ROOT / p)


def _safe_owner(owner_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", (owner_id or "default")).strip("_-")[:64]
    return cleaned or "default"


# ---------------------------------------------------------------------------
# Impostazioni training
# ---------------------------------------------------------------------------
def get_settings(owner_id: str = "default") -> Dict[str, Any]:
    now = _now_iso()
    with database.get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO training_settings (owner_id, base_model, updated_at) VALUES (?, ?, ?)",
            (owner_id, DEFAULT_BASE_MODEL, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM training_settings WHERE owner_id = ?", (owner_id,)).fetchone()
    data = dict(row)
    data["enabled"] = bool(data.get("enabled"))
    data["auto_train"] = bool(data.get("auto_train"))
    data["cadence_days"] = int(data.get("cadence_days") or 30)
    data["min_new_items"] = int(data.get("min_new_items") or 20)
    data["base_model"] = data.get("base_model") or DEFAULT_BASE_MODEL
    return data


def update_settings(owner_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    get_settings(owner_id)
    fields: Dict[str, Any] = {}
    if "enabled" in patch:
        fields["enabled"] = 1 if patch["enabled"] else 0
    if "auto_train" in patch:
        fields["auto_train"] = 1 if patch["auto_train"] else 0
    if "cadence_days" in patch:
        try:
            cadence_val = int(patch["cadence_days"])
        except (TypeError, ValueError):
            raise ValueError("cadence_days deve essere un numero tra 1 e 365")
        if cadence_val < 1 or cadence_val > 365:
            raise ValueError("cadence_days deve essere un numero tra 1 e 365")
        fields["cadence_days"] = cadence_val
    if "min_new_items" in patch:
        try:
            min_val = int(patch["min_new_items"])
        except (TypeError, ValueError):
            raise ValueError("min_new_items deve essere un numero tra 1 e 5000")
        if min_val < 1 or min_val > 5000:
            raise ValueError("min_new_items deve essere un numero tra 1 e 5000")
        fields["min_new_items"] = min_val
    if "base_model" in patch:
        value = str(patch["base_model"] or "").strip()[:200] or DEFAULT_BASE_MODEL
        fields["base_model"] = value
    fields["updated_at"] = _now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    with database.get_connection() as conn:
        conn.execute(
            f"UPDATE training_settings SET {sets} WHERE owner_id = ?",
            (*fields.values(), owner_id),
        )
        conn.commit()
    return get_settings(owner_id)


# ---------------------------------------------------------------------------
# Esempi curati (coppie prompt/risposta approvate manualmente)
# ---------------------------------------------------------------------------
def list_examples(owner_id: str = "default") -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM training_examples WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id,),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["approved"] = bool(item.get("approved"))
        out.append(item)
    return out


def add_example(owner_id: str, prompt: str, response: str, kind: str = "curated", source: str = "manual") -> Dict[str, Any]:
    prompt = str(prompt or "").strip()
    response = str(response or "").strip()
    if len(prompt) < 2:
        raise ValueError("Il prompt è troppo corto")
    if len(response) < 2:
        raise ValueError("La risposta è troppo corta")
    if len(prompt) > MAX_USER_CHARS or len(response) > MAX_ASSISTANT_CHARS:
        raise ValueError("Prompt o risposta troppo lunghi")
    now = _now_iso()
    ex_id = uuid.uuid4().hex[:12]
    with database.get_connection() as conn:
        conn.execute(
            "INSERT INTO training_examples (id, owner_id, prompt, response, kind, source, approved, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (ex_id, owner_id, prompt, response, kind or "curated", source or "manual", now, now),
        )
        conn.commit()
    return {"id": ex_id, "owner_id": owner_id, "prompt": prompt, "response": response,
            "kind": kind or "curated", "source": source or "manual", "approved": True,
            "created_at": now, "updated_at": now}


def update_example(owner_id: str, example_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM training_examples WHERE id = ? AND owner_id = ?", (example_id, owner_id)
        ).fetchone()
        if not row:
            raise ValueError("Esempio non trovato")
        prompt = str(patch.get("prompt", row["prompt"]) or "").strip()
        response = str(patch.get("response", row["response"]) or "").strip()
        approved = 1 if patch.get("approved", bool(row["approved"])) else 0
        if len(prompt) < 2 or len(response) < 2:
            raise ValueError("Prompt e risposta non possono essere vuoti")
        conn.execute(
            "UPDATE training_examples SET prompt = ?, response = ?, approved = ?, updated_at = ? "
            "WHERE id = ? AND owner_id = ?",
            (prompt, response, approved, _now_iso(), example_id, owner_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM training_examples WHERE id = ?", (example_id,)).fetchone()
    item = dict(row)
    item["approved"] = bool(item["approved"])
    return item


def delete_example(owner_id: str, example_id: str) -> bool:
    with database.get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM training_examples WHERE id = ? AND owner_id = ?", (example_id, owner_id)
        )
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Costruzione dataset
# ---------------------------------------------------------------------------
def _profile_text(owner_id: str) -> Tuple[str, int]:
    try:
        with database.get_connection() as conn:
            rows = conn.execute(
                "SELECT content, category, layer, importance FROM memory_items "
                "WHERE COALESCE(owner_id, 'default') = ? AND status = 'active' "
                "AND COALESCE(sensitivity, 'normal') != 'secret' AND content IS NOT NULL AND TRIM(content) != '' "
                "ORDER BY importance DESC, updated_at DESC LIMIT 200",
                (owner_id,),
            ).fetchall()
    except Exception:
        rows = []
    lines: List[str] = []
    total = 0
    seen = set()
    for row in rows:
        content = re.sub(r"\s+", " ", str(row["content"] or "")).strip()
        if not content or content in seen:
            continue
        seen.add(content)
        piece = f"- [{row['category'] or row['layer'] or 'nota'}] {content[:MAX_MEMORY_CHARS]}"
        if total + len(piece) > MAX_PROFILE_CHARS:
            break
        lines.append(piece)
        total += len(piece)
    base = (
        "Sei l'assistente personale locale di OmniLocal. Rispondi in italiano, in modo diretto e concreto. "
        "Usa ciò che sai dell'utente quando è pertinente, senza ripetere le memorie a memoria."
    )
    if lines:
        base += "\n\n## Profilo e memorie stabili\n" + "\n".join(lines)
    return base, len(lines)


def _clean(text: str, limit: int) -> str:
    value = str(text or "").strip()
    if len(value) > limit:
        value = value[:limit].rstrip() + "…"
    return value


def _conversation_pairs(owner_id: str) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        convs = conn.execute(
            "SELECT id, title FROM conversations WHERE COALESCE(owner_id, 'default') = ? "
            "AND COALESCE(title, '') NOT IN ('" + "','".join(DIGEST_TITLES) + "') "
            "ORDER BY updated_at DESC LIMIT 80",
            (owner_id,),
        ).fetchall()
        pairs: List[Dict[str, Any]] = []
        for conv in convs:
            msgs = conn.execute(
                "SELECT id, role, content, created_at FROM messages "
                "WHERE conversation_id = ? AND role IN ('user', 'assistant') "
                "ORDER BY created_at ASC, rowid ASC",
                (conv["id"],),
            ).fetchall()
            pending: Optional[Dict[str, Any]] = None
            for msg in msgs:
                role = msg["role"]
                content = str(msg["content"] or "").strip()
                if role == "user":
                    pending = {"content": content, "id": msg["id"]}
                    continue
                if role == "assistant":
                    if not pending or len(pending["content"]) < 3 or len(content) < 8:
                        pending = None
                        continue
                    if content.startswith("ERROR:") or "tool_call" in content[:80]:
                        pending = None
                        continue
                    pairs.append({
                        "conversation_id": conv["id"],
                        "conversation_title": conv["title"] or "",
                        "user": pending["content"],
                        "assistant": content,
                        "created_at": msg["created_at"] or "",
                        "source": "conversation",
                    })
                    pending = None
    return pairs


def _stats(owner_id: str) -> Dict[str, int]:
    try:
        with database.get_connection() as conn:
            mem = conn.execute(
                "SELECT COUNT(*) AS c FROM memory_items WHERE COALESCE(owner_id, 'default') = ? "
                "AND status = 'active' AND COALESCE(sensitivity, 'normal') != 'secret'",
                (owner_id,),
            ).fetchone()["c"]
            convs = conn.execute(
                "SELECT COUNT(*) AS c FROM conversations WHERE COALESCE(owner_id, 'default') = ?", (owner_id,)
            ).fetchone()["c"]
            msgs = conn.execute(
                "SELECT COUNT(*) AS c FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                "WHERE COALESCE(c.owner_id, 'default') = ? AND m.role IN ('user', 'assistant')",
                (owner_id,),
            ).fetchone()["c"]
            curated = conn.execute(
                "SELECT COUNT(*) AS c FROM training_examples WHERE owner_id = ? AND approved = 1", (owner_id,)
            ).fetchone()["c"]
    except Exception:
        return {"memories": 0, "conversations": 0, "messages": 0, "curated": 0}
    return {"memories": mem, "conversations": convs, "messages": msgs, "curated": curated}


def new_data_counts(owner_id: str = "default") -> Dict[str, int]:
    last = get_settings(owner_id).get("last_dataset_at") or ""
    if not last:
        stats = _stats(owner_id)
        return {"memories": stats["memories"], "messages": stats["messages"],
                "curated": stats["curated"], "total": stats["messages"] + stats["memories"] + stats["curated"]}
    with database.get_connection() as conn:
        mem = conn.execute(
            "SELECT COUNT(*) AS c FROM memory_items WHERE COALESCE(owner_id, 'default') = ? "
            "AND status = 'active' AND COALESCE(sensitivity, 'normal') != 'secret' AND created_at > ?",
            (owner_id, last),
        ).fetchone()["c"]
        msgs = conn.execute(
            "SELECT COUNT(*) AS c FROM messages m JOIN conversations c ON c.id = m.conversation_id "
            "WHERE COALESCE(c.owner_id, 'default') = ? AND m.role IN ('user', 'assistant') AND m.created_at > ?",
            (owner_id, last),
        ).fetchone()["c"]
        curated = conn.execute(
            "SELECT COUNT(*) AS c FROM training_examples WHERE owner_id = ? AND approved = 1 AND created_at > ?",
            (owner_id, last),
        ).fetchone()["c"]
    return {"memories": mem, "messages": msgs, "curated": curated, "total": mem + msgs + curated}


def is_due(owner_id: str = "default", now: Optional[datetime] = None) -> Tuple[bool, str]:
    settings = get_settings(owner_id)
    if not settings.get("enabled"):
        return False, "Raccolta dati disattivata"
    now = now or datetime.now(timezone.utc)
    counts = new_data_counts(owner_id)
    total = counts["total"]
    minimum = int(settings.get("min_new_items") or 20)
    last_dt = _parse_iso(settings.get("last_dataset_at") or "")
    if not last_dt:
        if total >= minimum:
            return True, f"{total} nuovi elementi raccolti (soglia {minimum}): pronto per il primo dataset"
        return False, f"Raccolta dati in corso: {total}/{minimum} nuovi elementi"
    elapsed_days = (now - last_dt).total_seconds() / 86400.0
    cadence = int(settings.get("cadence_days") or 30)
    if total >= minimum:
        return True, f"{total} nuovi elementi (soglia {minimum})"
    if elapsed_days >= cadence and total > 0:
        return True, f"cadenza mensile raggiunta ({int(elapsed_days)} giorni) con {total} nuovi elementi"
    if elapsed_days >= cadence and total == 0:
        return False, "Cadenza raggiunta ma nessun nuovo dato raccolto"
    return False, f"{total}/{minimum} nuovi elementi; prossimo controllo tra {max(0, int(cadence - elapsed_days))} giorni"


def build_dataset(owner_id: str = "default", max_examples: int = 500, trigger: str = "manual") -> Dict[str, Any]:
    max_examples = max(1, min(int(max_examples or 500), 5000))
    profile, profile_items = _profile_text(owner_id)
    examples: List[Dict[str, Any]] = []
    seen = set()

    def add(user_text: str, assistant_text: str, meta: Dict[str, Any]) -> None:
        user_text = _clean(user_text, MAX_USER_CHARS)
        assistant_text = _clean(assistant_text, MAX_ASSISTANT_CHARS)
        if len(user_text) < 2 or len(assistant_text) < 2:
            return
        digest = hashlib.sha256((user_text + "\x00" + assistant_text).encode("utf-8")).hexdigest()
        if digest in seen:
            return
        seen.add(digest)
        examples.append({
            "messages": [
                {"role": "system", "content": profile},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": assistant_text},
            ],
            "meta": meta,
        })

    # Prima gli esempi curati (più affidabili), poi le conversazioni reali.
    for ex in reversed(list_examples(owner_id)):
        if ex.get("approved"):
            add(ex["prompt"], ex["response"], {"source": "curated", "id": ex["id"]})
    pairs = _conversation_pairs(owner_id)
    for pair in pairs:
        add(pair["user"], pair["assistant"], {
            "source": "conversation", "id": pair["conversation_id"], "title": pair["conversation_title"],
            "created_at": pair["created_at"],
        })
    examples = examples[:max_examples]

    data_dir = TRAINING_ROOT / "datasets" / _safe_owner(owner_id)
    data_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dataset_file = data_dir / f"dataset-{stamp}.jsonl"
    with dataset_file.open("w", encoding="utf-8") as fh:
        for ex in examples:
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")
    latest = data_dir / "latest.jsonl"
    shutil.copyfile(dataset_file, latest)
    (data_dir / "profile.md").write_text(profile, encoding="utf-8")
    meta = {
        "owner_id": owner_id,
        "created_at": _now_iso(),
        "examples_count": len(examples),
        "conversation_pairs_available": len(pairs),
        "profile_memories": profile_items,
        "max_examples": max_examples,
        "trigger": trigger,
    }
    (data_dir / "latest.json").write_text(json.dumps({**meta, "file": dataset_file.name}, ensure_ascii=False, indent=2), encoding="utf-8")

    now = _now_iso()
    run_id = uuid.uuid4().hex[:12]
    status = "ok" if examples else "empty"
    message = (
        f"Dataset creato con {len(examples)} esempi"
        if examples else
        "Nessun dato sufficiente: continua a usare chat e memorie, il dataset verrà creato automaticamente."
    )
    with database.get_connection() as conn:
        conn.execute(
            "INSERT INTO training_runs (id, owner_id, kind, status, dataset_path, base_model, examples_count, message, created_at, finished_at) "
            "VALUES (?, ?, 'dataset', ?, ?, ?, ?, ?, ?, ?)",
            (run_id, owner_id, status, _rel(dataset_file), get_settings(owner_id)["base_model"], len(examples), message, now, now),
        )
        if examples:
            conn.execute(
                "UPDATE training_settings SET last_dataset_at = ?, updated_at = ? WHERE owner_id = ?",
                (now, now, owner_id),
            )
        conn.commit()
    return {
        "ok": True,
        "run_id": run_id,
        "status": status,
        "examples_count": len(examples),
        "conversation_pairs": len(pairs),
        "profile_memories": profile_items,
        "dataset_path": _rel(dataset_file),
        "latest_path": _rel(latest),
        "message": message,
    }


# ---------------------------------------------------------------------------
# Training / adapter
# ---------------------------------------------------------------------------
def _missing_deps() -> List[str]:
    missing = []
    for name in ("torch", "datasets", "transformers", "peft", "trl", "unsloth"):
        try:
            if importlib.util.find_spec(name) is None:
                missing.append(name)
        except Exception:
            missing.append(name)
    return missing


def _insert_run(owner_id: str, kind: str, status: str, **fields: Any) -> Dict[str, Any]:
    run_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    dataset_path = fields.get("dataset_path", "")
    adapter_path = fields.get("adapter_path", "")
    base_model = fields.get("base_model", "")
    examples_count = int(fields.get("examples_count") or 0)
    message = fields.get("message", "")
    metrics_json = fields.get("metrics_json", "{}")
    log_path = fields.get("log_path", "")
    finished_at = fields.get("finished_at", "")
    with database.get_connection() as conn:
        conn.execute(
            "INSERT INTO training_runs (id, owner_id, kind, status, dataset_path, adapter_path, base_model, "
            "examples_count, message, metrics_json, log_path, created_at, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, owner_id, kind, status, dataset_path, adapter_path, base_model,
             examples_count, message, metrics_json, log_path, now, finished_at),
        )
        conn.commit()
    return get_run(run_id)


def get_run(run_id: str) -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute("SELECT * FROM training_runs WHERE id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def update_run(run_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    allowed = {"status", "adapter_path", "message", "metrics_json", "log_path", "finished_at", "examples_count", "dataset_path"}
    patch = {k: v for k, v in fields.items() if k in allowed}
    if not patch:
        return get_run(run_id)
    sets = ", ".join(f"{k} = ?" for k in patch)
    with database.get_connection() as conn:
        conn.execute(f"UPDATE training_runs SET {sets} WHERE id = ?", (*patch.values(), run_id))
        conn.commit()
    return get_run(run_id)


def list_runs(owner_id: str = "default", limit: int = 30) -> List[Dict[str, Any]]:
    with database.get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM training_runs WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?",
            (owner_id, max(1, min(int(limit or 30), 100))),
        ).fetchall()
    return [dict(r) for r in rows]


def latest_dataset_info(owner_id: str = "default") -> Optional[Dict[str, Any]]:
    with database.get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM training_runs WHERE owner_id = ? AND kind = 'dataset' AND status = 'ok' "
            "ORDER BY created_at DESC LIMIT 1",
            (owner_id,),
        ).fetchone()
    return dict(row) if row else None


def _train_python() -> str:
    env = os.environ.get("OMNILOCAL_TRAINING_PYTHON", "").strip()
    return env or sys.executable


def launch_training(owner_id: str = "default", base_model: str = "", trigger: str = "manual") -> Dict[str, Any]:
    settings = get_settings(owner_id)
    base = (base_model or settings.get("base_model") or DEFAULT_BASE_MODEL).strip()
    missing = _missing_deps()
    if missing:
        raise ValueError(
            "Dipendenze training mancanti: " + ", ".join(missing) +
            ". Installa con: pip install -r tools/personal_training/requirements-train.txt "
            "(oppure imposta OMNILOCAL_TRAINING_PYTHON verso un ambiente con Unsloth)."
        )
    if not TRAIN_SCRIPT.is_file():
        raise ValueError("Script di training non trovato: tools/personal_training/train_lora.py")
    if not shutil.which(_train_python()) and not Path(_train_python()).is_file():
        raise ValueError("Interprete Python per il training non trovato: " + _train_python())
    info = latest_dataset_info(owner_id)
    dataset_abs: Optional[Path] = None
    if info and info.get("dataset_path"):
        candidate = _resolve(info["dataset_path"])
        if candidate.is_file():
            dataset_abs = candidate
    if dataset_abs is None:
        built = build_dataset(owner_id, trigger=trigger)
        if built.get("examples_count", 0) == 0:
            raise ValueError("Nessun dato da addestrare: continua a usare l'assistente per raccogliere dati.")
        dataset_abs = _resolve(built["dataset_path"])
    adapter_root = TRAINING_ROOT / "adapters" / _safe_owner(owner_id)
    run_name = datetime.now(timezone.utc).strftime("run-%Y%m%d-%H%M%S")
    out_dir = adapter_root / run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir = TRAINING_ROOT / "logs" / _safe_owner(owner_id)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"train-{run_name}.log"
    run = _insert_run(
        owner_id, "training", "queued", dataset_path=_rel(dataset_abs), base_model=base,
        examples_count=int(info.get("examples_count") or 0) if info else 0,
        message="In coda", log_path=_rel(log_file),
    )
    cmd = [
        _train_python(), str(TRAIN_SCRIPT),
        "--dataset", str(dataset_abs),
        "--output-dir", str(out_dir),
        "--base-model", base,
        "--owner", owner_id,
    ]
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        with log_file.open("ab") as log_fh:
            proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=log_fh, stderr=subprocess.STDOUT, creationflags=creation_flags)
    except Exception as exc:
        update_run(run["id"], status="error", message=f"Avvio training fallito: {exc}", finished_at=_now_iso())
        raise ValueError(f"Avvio training fallito: {exc}")
    update_run(run["id"], status="running", message="Training in corso in background")

    def _watch() -> None:
        try:
            code = proc.wait()
            adapter_path = ""
            for cand in (out_dir / "adapter_model.safetensors", out_dir / "adapter_model.bin"):
                if cand.is_file():
                    adapter_path = _rel(cand)
                    break
            ggufs = sorted(out_dir.glob("*.gguf"))
            if ggufs:
                adapter_path = _rel(ggufs[0])
            elif not adapter_path and (out_dir / "adapter_config.json").is_file():
                adapter_path = _rel(out_dir)
            tail = ""
            try:
                with log_file.open("r", encoding="utf-8", errors="replace") as fh:
                    tail = fh.read()[-1500:]
            except Exception:
                pass
            metrics = {}
            metrics_file = out_dir / "metrics.json"
            if metrics_file.is_file():
                try:
                    metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
                except Exception:
                    metrics = {}
            if code == 0:
                now = _now_iso()
                update_run(
                    run["id"], status="ok", adapter_path=adapter_path, metrics_json=json.dumps(metrics),
                    message="Training completato" + (f" — adapter: {adapter_path}" if adapter_path else ""),
                    finished_at=now,
                )
                with database.get_connection() as conn:
                    conn.execute(
                        "UPDATE training_settings SET last_trained_at = ?, updated_at = ? WHERE owner_id = ?",
                        (now, now, owner_id),
                    )
                    conn.commit()
            else:
                update_run(
                    run["id"], status="error", adapter_path=adapter_path, metrics_json=json.dumps(metrics),
                    message=f"Training terminato con codice {code}. {tail[-500:]}", finished_at=_now_iso(),
                )
        except Exception:
            update_run(run["id"], status="error", message="Monitoraggio training fallito", finished_at=_now_iso())

    threading.Thread(target=_watch, name=f"training-watch-{run['id']}", daemon=True).start()
    return get_run(run["id"]) or run


def activate_adapter(owner_id: str = "default", adapter_path: str = "", scale: float = 1.0) -> Dict[str, Any]:
    raw = str(adapter_path or "").strip()
    if not raw:
        raise ValueError("Indica il percorso dell'adapter (.gguf o cartella adapter)")
    path = _resolve(raw)
    if not path.exists():
        raise ValueError(f"Adapter non trovato: {raw}")
    try:
        scale_f = max(0.0, min(float(scale or 1.0), 2.0))
    except (TypeError, ValueError):
        scale_f = 1.0
    database.save_settings({
        "personal_lora_path": str(path),
        "personal_lora_scale": str(scale_f),
    })
    warning = ""
    if path.is_file() and path.suffix.lower() != ".gguf":
        warning = "llama-server accetta adapter GGUF con --lora: converti la cartella con convert_lora_to_gguf.py prima di ricaricare il modello."
    elif path.is_dir():
        warning = "Indica il file adapter .gguf (convertito da convert_lora_to_gguf.py) per l'attivazione in llama-server."
    return {
        "ok": True,
        "adapter_path": str(path),
        "scale": scale_f,
        "warning": warning,
        "restart_required": True,
        "message": "Adapter attivo nelle impostazioni: ricarica il modello per applicarlo.",
    }


def deactivate_adapter() -> Dict[str, Any]:
    database.save_settings({"personal_lora_path": "", "personal_lora_scale": "1.0"})
    return {"ok": True, "restart_required": True, "message": "Adapter disattivato: ricarica il modello per tornare alla base."}


def _latest_adapter_dir(owner_id: str) -> str:
    root = TRAINING_ROOT / "adapters" / _safe_owner(owner_id)
    if not root.is_dir():
        return ""
    candidates = [p for p in root.iterdir() if p.is_dir()]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for cand in candidates:
        ggufs = sorted(cand.glob("*.gguf"))
        if ggufs:
            return _rel(ggufs[0])
        if any((cand / f).is_file() for f in ("adapter_config.json", "adapter_model.safetensors", "adapter_model.bin")):
            return _rel(cand)
    return ""


def status(owner_id: str = "default") -> Dict[str, Any]:
    settings = get_settings(owner_id)
    stats = _stats(owner_id)
    new_counts = new_data_counts(owner_id)
    due, reason = is_due(owner_id)
    data_info = latest_dataset_info(owner_id)
    latest_adapter = _latest_adapter_dir(owner_id)
    deps_missing = _missing_deps()
    live_settings = database.get_settings()
    active_adapter = live_settings.get("personal_lora_path") or ""
    active_scale = live_settings.get("personal_lora_scale") or "1.0"
    return {
        "owner_id": owner_id,
        "settings": settings,
        "stats": stats,
        "new_data": new_counts,
        "due": due,
        "due_reason": reason,
        "latest_dataset": data_info,
        "latest_adapter_available": latest_adapter,
        "active_adapter": active_adapter,
        "active_scale": active_scale,
        "dependencies_missing": deps_missing,
        "can_train": not deps_missing,
        "training_python": _train_python(),
        "requirements": _rel(TRAIN_REQUIREMENTS),
        "runs": list_runs(owner_id, limit=15),
        "examples": list_examples(owner_id)[:30],
        "data_dir": _rel(TRAINING_ROOT),
    }
