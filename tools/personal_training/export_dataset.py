r"""Esporta il dataset di training personale senza passare dall'API.

Uso:
    .\.venv\Scripts\python.exe tools\personal_training\export_dataset.py --owner default
    .\.venv\Scripts\python.exe tools\personal_training\export_dataset.py --status
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from features.training import service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Export dataset training personale OmniLocal")
    parser.add_argument("--owner", default="default")
    parser.add_argument("--max-examples", type=int, default=500)
    parser.add_argument("--status", action="store_true", help="Mostra solo lo stato della raccolta dati")
    args = parser.parse_args()
    if args.status:
        print(json.dumps(service.status(args.owner), ensure_ascii=False, indent=2))
        return 0
    result = service.build_dataset(args.owner, max_examples=args.max_examples, trigger="cli")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("examples_count") else 1


if __name__ == "__main__":
    raise SystemExit(main())
