#!/usr/bin/env python3
"""Generate and audit the AGPL-3.0 third-party license inventory from Core lockfiles."""
from __future__ import annotations

import argparse
import importlib.metadata as importlib_meta
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DOC = REPO_ROOT / "docs" / "THIRD_PARTY_LICENSES.md"

# Known incompatible SPDX / license expressions for AGPL-3.0-only Core distribution
INCOMPATIBLE_MARKERS = (
    "gpl-2.0-only",
    "cddl",
    "sspl",
    "bsl-1.1",
    "commons-clause",
    "proprietary",
)

COMPATIBLE_MARKERS = (
    "mit",
    "bsd",
    "apache",
    "isc",
    "mpl",
    "psf",
    "python software foundation",
    "lgpl",
    "gpl-3",
    "agpl-3",
    "unlicense",
    "cc0",
    "0bsd",
    "blueoak",
    "zlib",
    "hpnd",
    "public domain",
)

_REQ_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)==([^\s\\;]+)")


def _parse_pip_lock(path: Path) -> List[Tuple[str, str]]:
    if not path.is_file():
        return []
    pkgs: List[Tuple[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "-", "--")):
            continue
        m = _REQ_LINE_RE.match(line)
        if m:
            pkgs.append((m.group(1), m.group(2)))
    return pkgs


def _installed_python_licenses() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for dist in importlib_meta.distributions():
        name = (dist.metadata.get("Name") or "").strip().lower().replace("_", "-")
        if not name:
            continue
        lic = (dist.metadata.get("License-Expression") or "").strip()
        if not lic:
            raw_lic = (dist.metadata.get("License") or "").strip()
            if raw_lic and len(raw_lic) <= 80 and "\n" not in raw_lic:
                lic = raw_lic
        if not lic:
            classifiers = dist.metadata.get_all("Classifier") or []
            lic_cls = [c.split(" :: ")[-1].strip() for c in classifiers if c.startswith("License ::")]
            if lic_cls:
                lic = " / ".join(dict.fromkeys(lic_cls))
        out[name] = lic or "Declared in wheel metadata"
    return out


def _parse_npm_lock(path: Path) -> List[Tuple[str, str, str]]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = data.get("packages") or {}
    root_deps = set((packages.get("") or {}).get("dependencies", {}).keys())
    rows: List[Tuple[str, str, str]] = []
    for pkg_path, meta in sorted(packages.items()):
        if not pkg_path.startswith("node_modules/"):
            continue
        name = pkg_path[len("node_modules/"):]
        if "node_modules/" in name:
            continue
        if root_deps and name not in root_deps:
            continue
        ver = str(meta.get("version") or "")
        lic = meta.get("license")
        if isinstance(lic, dict):
            lic = lic.get("type") or "Unknown"
        rows.append((name, ver, str(lic or "Declared in npm package")))
    return rows


def classify_agpl_compat(license_str: str) -> str:
    low = (license_str or "").strip().lower()
    if any(m in low for m in INCOMPATIBLE_MARKERS):
        return "incompatible"
    if any(m in low for m in COMPATIBLE_MARKERS):
        return "compatible"
    return "review"


def build_inventory(root: Path) -> Tuple[str, List[str]]:
    py_lic_map = _installed_python_licenses()
    py_core = _parse_pip_lock(root / "backend" / "requirements.lock")
    py_audio = _parse_pip_lock(root / "backend" / "requirements-audio.lock")
    npm_deps = _parse_npm_lock(root / "frontend" / "package-lock.json")

    seen_py = set()
    py_rows: List[Tuple[str, str, str, str]] = []
    incompatible: List[str] = []

    for name, ver in sorted(py_core + py_audio, key=lambda x: x[0].lower()):
        norm = name.lower().replace("_", "-")
        if norm in seen_py:
            continue
        seen_py.add(norm)
        lic = py_lic_map.get(norm, "Declared in wheel metadata")
        status = classify_agpl_compat(lic)
        if status == "incompatible":
            incompatible.append(f"PyPI:{name}=={ver} ({lic})")
        py_rows.append((name, ver, lic, status))

    npm_rows: List[Tuple[str, str, str, str]] = []
    for name, ver, lic in npm_deps:
        status = classify_agpl_compat(lic)
        if status == "incompatible":
            incompatible.append(f"npm:{name}@{ver} ({lic})")
        npm_rows.append((name, ver, lic, status))

    lines = [
        "# Third-Party License Inventory (Core AGPL-3.0 Audit)",
        "",
        "Generated automatically by `scripts/generate_license_inventory.py` from Core lockfiles:",
        "- `backend/requirements.lock` + `backend/requirements-audio.lock` (Python Core)",
        "- `frontend/package-lock.json` (direct production npm dependencies)",
        "",
        "All Core runtime dependencies must remain compatible with **GNU AGPL-3.0-only**.",
        "Optional model weights (GGUF / Whisper / Flux / Piper) are downloaded separately by the user",
        "under their respective upstream model licenses and are not redistributed inside this repository.",
        "",
        f"## Summary",
        "",
        f"- **Python locked packages:** {len(py_rows)}",
        f"- **Frontend direct production packages:** {len(npm_rows)}",
        f"- **Detected AGPL-3.0 incompatibilities:** {len(incompatible)}",
        "",
        "## Frontend Direct Production Dependencies (`frontend/package-lock.json`)",
        "",
        "| Package | Version | License | AGPL-3.0 Status |",
        "|---|---:|---|---|",
    ]
    for name, ver, lic, status in npm_rows:
        lines.append(f"| `{name}` | `{ver}` | {lic.replace('|', '/')} | `{status}` |")

    lines.extend([
        "",
        "## Backend Locked Dependencies (`backend/requirements*.lock`)",
        "",
        "| Package | Version | License | AGPL-3.0 Status |",
        "|---|---:|---|---|",
    ])
    for name, ver, lic, status in py_rows:
        lines.append(f"| `{name}` | `{ver}` | {lic.replace('|', '/')} | `{status}` |")
    lines.append("")

    return "\n".join(lines), incompatible


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or check Core AGPL-3.0 third-party license inventory.")
    parser.add_argument("--check", action="store_true", help="Verify inventory doc exists and no incompatible licenses are present.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    doc_text, incompatible = build_inventory(root)
    target = root / "docs" / "THIRD_PARTY_LICENSES.md"

    if incompatible:
        print("AGPL-3.0 license incompatibility detected:", file=sys.stderr)
        for item in incompatible:
            print(f"  - {item}", file=sys.stderr)
        return 1

    if args.check:
        if not target.is_file():
            print(f"Missing {target.relative_to(root)} — run python scripts/generate_license_inventory.py", file=sys.stderr)
            return 1
        print(f"Third-party license audit OK ({target.relative_to(root)} present, 0 incompatibilities).")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc_text, encoding="utf-8")
    print(f"Wrote {target.relative_to(root)} (0 incompatibilities).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
