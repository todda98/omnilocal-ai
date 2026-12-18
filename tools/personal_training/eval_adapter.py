r"""Valuta il modello servito da llama-server su un dataset JSONL di OmniLocal.

Confronta qualitativamente base vs adapter: avvia il server prima senza adapter,
poi attiva l'adapter (o riavvia llama-server con --lora) e ripeti con --label.
Il punteggio è un semplice F1 lessicale sulla risposta di riferimento: serve a
intercettare regressioni evidenti, non è una metrica accademica.

Esempio:
    python tools/personal_training/eval_adapter.py --label base --limit 20
    python tools/personal_training/eval_adapter.py --label adapter --limit 20
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
TOKEN_RE = re.compile(r"[a-zA-Z0-9àèéìòù]+", re.UNICODE)


def tokens(text: str) -> List[str]:
    return [t.lower() for t in TOKEN_RE.findall(text or "")]


def f1(pred: str, ref: str) -> float:
    p, r = tokens(pred), tokens(ref)
    if not p or not r:
        return 0.0
    from collections import Counter
    common = Counter(p) & Counter(r)
    overlap = sum(common.values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(p)
    recall = overlap / len(r)
    return 2 * precision * recall / (precision + recall)


def load_rows(path: Path, limit: int) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            msgs = item.get("messages") or []
            if not isinstance(msgs, list):
                continue
            rows.append(item)
            if limit and len(rows) >= limit:
                break
    return rows


def chat(base_url: str, api_key: str, model: str, messages: List[Dict[str, str]], timeout: int) -> str:
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": 512,
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {api_key}"} if api_key else {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        data = json.loads(res.read().decode("utf-8"))
    return str(data["choices"][0]["message"]["content"] or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Valutazione rapida adapter personale")
    parser.add_argument("--dataset", default="", help="JSONL (default: ultimo dataset in training_data/datasets/*/latest.jsonl)")
    parser.add_argument("--owner", default="default")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--model", default="local")
    parser.add_argument("--label", default="base")
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    dataset = Path(args.dataset) if args.dataset else ROOT / "training_data" / "datasets" / args.owner / "latest.jsonl"
    if not dataset.is_absolute():
        dataset = ROOT / dataset
    if not dataset.is_file():
        print(json.dumps({"ok": False, "error": f"Dataset non trovato: {dataset}"}, ensure_ascii=False))
        return 2
    rows = load_rows(dataset, args.limit)
    if not rows:
        print(json.dumps({"ok": False, "error": "Dataset vuoto"}, ensure_ascii=False))
        return 2

    results = []
    for idx, row in enumerate(rows, 1):
        msgs = row.get("messages") or []
        system = "\n\n".join(str(m.get("content") or "") for m in msgs if m.get("role") == "system")
        user = "\n\n".join(str(m.get("content") or "") for m in msgs if m.get("role") == "user")
        ref = "\n\n".join(str(m.get("content") or "") for m in msgs if m.get("role") == "assistant")
        prompt_msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        started = time.time()
        try:
            pred = chat(args.base_url, args.api_key, args.model, prompt_msgs, args.timeout)
            err = ""
        except Exception as exc:
            pred, err = "", str(exc)
        elapsed = time.time() - started
        score = f1(pred, ref) if pred else 0.0
        results.append({"index": idx, "f1": round(score, 4), "latency_sec": round(elapsed, 2),
                        "error": err, "reference": ref[:500], "prediction": pred[:500]})
        print(f"[{idx}/{len(rows)}] f1={score:.3f} {elapsed:.1f}s {err[:80]}", flush=True)

    ok_rows = [r for r in results if not r["error"]]
    summary: Dict[str, Any] = {
        "ok": bool(ok_rows),
        "label": args.label,
        "dataset": str(dataset),
        "examples": len(results),
        "answered": len(ok_rows),
        "avg_f1": round(sum(r["f1"] for r in ok_rows) / len(ok_rows), 4) if ok_rows else 0.0,
        "avg_latency_sec": round(sum(r["latency_sec"] for r in ok_rows) / len(ok_rows), 2) if ok_rows else 0.0,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    out_path = Path(args.out) if args.out else ROOT / "training_data" / "evals" / f"eval-{args.label}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.json"
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**summary, "out": str(out_path)}, ensure_ascii=False, indent=2))
    return 0 if ok_rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
