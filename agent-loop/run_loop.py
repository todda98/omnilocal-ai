"""
CLI standalone per lanciare un Agent Loop supervisionato (stile Cord.md / arXiv:2510.26585):
- Worker locale: Qwen4 35B A3B (Strata auto-rilevato o URL custom) / GGUF locale.
- Supervisore a scelta:
    --supervisor openrouter  -> Chiama OpenRouter/API esterna solo su blocchi (H1/H2) e verifica finale.
    --supervisor inbox       -> Usa cartella condivisa `agent-loop/inbox/` (H1.md <-> R1.md) per Antigravity, Codex, Claude Code, Gemini CLI o Pi.

Esempio:
    .venv/Scripts/python.exe agent-loop/run_loop.py --supervisor openrouter --goal "Aggiungi test per api_status"
    .venv/Scripts/python.exe agent-loop/run_loop.py --supervisor inbox --goal "Verifica i componenti React"
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import database  # noqa: E402
import supervisor_loop  # noqa: E402


async def _main() -> int:
    parser = argparse.ArgumentParser(description="OmniLocal Supervised Agent Loop (Cord.md)")
    parser.add_argument("--goal", "-g", required=True, help="Obiettivo operativo per il worker locale.")
    parser.add_argument(
        "--supervisor",
        "-s",
        choices=["openrouter", "inbox"],
        default=None,
        help="Modalita supervisore: 'openrouter' (API esterna) oppure 'inbox' (Antigravity / Codex / CLI via file .md).",
    )
    parser.add_argument("--worker-url", default="", help="Override URL OpenAI-compatible del worker (es. http://127.0.0.1:18500).")
    parser.add_argument("--worker-model", default="", help="Override model ID del worker.")
    parser.add_argument("--supervisor-url", default="", help="Override base URL API supervisore (default: da Impostazioni OmniLocal / OpenRouter).")
    parser.add_argument("--supervisor-key", default="", help="Override API key supervisore (default: da Impostazioni OmniLocal).")
    parser.add_argument("--supervisor-model", default="", help="Override model ID supervisore OpenRouter.")
    parser.add_argument("--inbox-dir", default="", help="Cartella inbox condivisa H1.md/R1.md (solo modalita inbox).")
    parser.add_argument("--max-rounds", type=int, default=4, help="Numero massimo di round worker/supervisore.")
    parser.add_argument("--timeout", type=int, default=300, help="Secondi di attesa per risposta esterna in modalita inbox.")
    args = parser.parse_args()

    database.init_db()
    settings = database.get_settings()

    if args.worker_url:
        settings["strata_url"] = args.worker_url
    if args.worker_model:
        settings["strata_model"] = args.worker_model
    if args.supervisor_url:
        settings["api_base_url"] = args.supervisor_url
    if args.supervisor_key:
        settings["api_key"] = args.supervisor_key
    if args.supervisor_model:
        settings["api_model"] = args.supervisor_model

    inbox_path = Path(args.inbox_dir).resolve() if args.inbox_dir else (ROOT_DIR / "agent-loop" / "inbox")

    async for ev in supervisor_loop.run_supervised_loop(
        goal=args.goal,
        settings=settings,
        llama_manager=None,
        supervisor_mode=args.supervisor,
        worker_pref="strata",
        max_rounds=max(1, args.max_rounds),
        inbox_wait_timeout_s=max(15, args.timeout),
        custom_inbox_dir=inbox_path if (args.inbox_dir or args.supervisor == "inbox") else None,
    ):
        et = ev.get("type")
        if et == "status" and ev.get("message"):
            print(f"[STATUS] {ev['message']}", flush=True)
        elif et == "content" and ev.get("text"):
            print(ev["text"], end="", flush=True)
        elif et == "tool_call":
            print(f"\n[TOOL ->] {ev.get('name')} {ev.get('arguments')}", flush=True)
        elif et == "tool_result":
            mark = "OK" if ev.get("ok") else "ERR"
            print(f"[TOOL <- {mark} {ev.get('duration_ms')}ms] {ev.get('name')}", flush=True)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
