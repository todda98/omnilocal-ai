#!/usr/bin/env python3
"""Verify UTF-8 validity, forbid unwanted BOMs, and catch mojibake across repository text files."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SCAN_DIRS = ("docs", "scripts", "backend", "frontend/src", "frontend/tests", ".github")
SCAN_ROOT_FILES = ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE")
SCAN_EXTENSIONS = {".md", ".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".yml", ".yaml", ".toml", ".css", ".html"}

SKIP_PARTS = {
    "node_modules",
    ".venv",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    "omnilocal_pro",
    "android",
}

# Files that intentionally embed mojibake sample literals for detection/testing
MOJIBAKE_ALLOWLIST = {
    "scripts/check_utf8.py",
    "backend/tests/test_check_utf8.py",
}

MOJIBAKE_RE = re.compile(
    r"(?:\ufffd|ðŸ|â€”|â€“|â†’|âš¡|Ã¨|Ã¹|Ã²|Ã¬|Ã©|Ã |Ã—|ï¸\x8f|ï¸ )"
)


def iter_target_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in SCAN_ROOT_FILES:
        p = root / name
        if p.is_file():
            files.append(p)
    for rel_dir in SCAN_DIRS:
        base = root / rel_dir
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            if any(part in SKIP_PARTS for part in p.parts):
                continue
            if p.suffix.lower() not in SCAN_EXTENSIONS:
                continue
            files.append(p)
    return sorted(set(files))


def check_file(path: Path, root: Path) -> list[str]:
    issues: list[str] = []
    rel = path.relative_to(root).as_posix()
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        issues.append(f"{rel}: UTF-8 BOM detected (use UTF-8 without BOM)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        issues.append(f"{rel}: invalid UTF-8 ({exc})")
        return issues

    if rel in MOJIBAKE_ALLOWLIST:
        return issues

    for idx, line in enumerate(text.splitlines(), start=1):
        m = MOJIBAKE_RE.search(line)
        if m:
            issues.append(f"{rel}:{idx}: probable mojibake token {m.group(0)!r}")
            if len(issues) >= 12:
                break
    return issues


def _encode_cp1252_or_latin1(text: str) -> bytes:
    buf = bytearray()
    for ch in text:
        try:
            buf.extend(ch.encode("cp1252"))
        except UnicodeEncodeError:
            o = ord(ch)
            if o <= 0xFF:
                buf.append(o)
            else:
                raise
    return bytes(buf)


def _try_decode_mojibake(segment: str) -> str | None:
    for fn in (
        lambda s: s.encode("cp1252").decode("utf-8"),
        lambda s: s.encode("latin1").decode("utf-8"),
        lambda s: _encode_cp1252_or_latin1(s).decode("utf-8"),
    ):
        try:
            cand = fn(segment)
            if not MOJIBAKE_RE.search(cand):
                return cand
        except Exception:
            pass
    return None


def repair_mojibake_file(path: Path) -> int:
    """Repair cp1252/latin1-decoded UTF-8 mojibake lines in-place, returning number of lines fixed."""
    text = path.read_text(encoding="utf-8")
    fixed_count = 0
    out_lines: list[str] = []
    for line in text.splitlines():
        if not MOJIBAKE_RE.search(line):
            out_lines.append(line)
            continue
        repaired = _try_decode_mojibake(line)
        if repaired is None:
            parts = []
            for tok in re.split(r"(\s+|`[^`]*`|\"[^\"]*\")", line):
                if tok and MOJIBAKE_RE.search(tok):
                    parts.append(_try_decode_mojibake(tok) or tok)
                else:
                    parts.append(tok)
            repaired = "".join(parts)
            # Final pass over individual non-space runs inside quotes/backticks
            if MOJIBAKE_RE.search(repaired):
                sub_parts = []
                for tok in re.split(r"(\s+|\[|\]|`|\")", repaired):
                    if tok and MOJIBAKE_RE.search(tok):
                        sub_parts.append(_try_decode_mojibake(tok) or tok)
                    else:
                        sub_parts.append(tok)
                repaired = "".join(sub_parts)
        if repaired != line:
            fixed_count += 1
        out_lines.append(repaired)
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return fixed_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Check UTF-8 cleanliness and mojibake across the repository.")
    parser.add_argument("--root", default=str(REPO_ROOT), help="Repository root directory")
    parser.add_argument("--repair", default="", help="Repair mojibake lines in a single target file (relative to root)")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    if args.repair:
        target = (root / args.repair).resolve()
        n = repair_mojibake_file(target)
        print(f"Repaired {n} line(s) in {target.relative_to(root).as_posix()}.")
        return 0

    all_issues: list[str] = []
    files = iter_target_files(root)
    for f in files:
        all_issues.extend(check_file(f, root))

    if all_issues:
        print(f"UTF-8 / mojibake check FAILED ({len(all_issues)} issue(s) across {len(files)} files):", file=sys.stderr)
        for item in all_issues[:80]:
            print(f"  - {item}", file=sys.stderr)
        if len(all_issues) > 80:
            print(f"  ... and {len(all_issues) - 80} more", file=sys.stderr)
        return 1

    print(f"UTF-8 / mojibake check OK ({len(files)} files verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
