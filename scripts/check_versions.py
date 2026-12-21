#!/usr/bin/env python3
"""Verifica la coerenza della versione di prodotto OmniLocal AI.

Fonte di verità: ``backend/version.py`` (``PRODUCT_VERSION``).
Lo script controlla i file di prodotto, il changelog e, con ``--tag``, che il
tag di release corrisponda alla versione dichiarata.

Uso:
    python scripts/check_versions.py
    python scripts/check_versions.py --tag v2.8.6
    python scripts/check_versions.py --root C:\\percorso\\repo
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
UNRELEASED_RE = re.compile(r"^##\s+\[Unreleased\]\s*$", re.MULTILINE)
CHANGELOG_HEADING_RE = re.compile(
    r"^##\s+\[([^\]]+)\]\s*(?:-\s*(\d{4}-\d{2}-\d{2}))?\s*$",
    re.MULTILINE,
)
CHANGELOG_ANY_HEADING_RE = re.compile(r"^##\s+", re.MULTILINE)


class CheckError(Exception):
    """Errore di coerenza riportato all'utente."""


def _read_text(path: Path, label: str, errors: list[str]) -> str | None:
    if not path.is_file():
        errors.append(f"{label}: file non trovato ({path})")
        return None
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"{label}: impossibile leggere {path}: {exc}")
        return None


def _semver_key(version: str) -> tuple[int, int, int, int, str]:
    match = SEMVER_RE.fullmatch(version)
    if not match:
        raise CheckError(f"versione non SemVer: {version!r}")
    major, minor, patch = (int(match.group(i)) for i in range(1, 4))
    prerelease = match.group(4) or ""
    # Una release stabile (senza suffisso) viene dopo le prerelease con lo
    # stesso numero; il confronto lessicografico basta per l'ordinamento base.
    return (major, minor, patch, 0 if prerelease else 1, prerelease)


def _find_literal_assign(source: str, name: str) -> ast.expr | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return node.value
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == name:
                return node.value
    return None


def _imports_product_version(source: str) -> bool:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "version":
            if any(alias.name == "PRODUCT_VERSION" for alias in node.names):
                return True
    return False


def _uses_product_version_in_fastapi(source: str) -> bool:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "FastAPI")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "FastAPI")
        )
    ]
    if not calls:
        return False
    for call in calls:
        version_kw = next((kw for kw in call.keywords if kw.arg == "version"), None)
        value = version_kw.value if version_kw is not None else None
        if not (isinstance(value, ast.Name) and value.id == "PRODUCT_VERSION"):
            return False
    return True


def _uses_product_version_in_default_config(source: str) -> bool:
    value = _find_literal_assign(source, "DEFAULT_CONFIG")
    if not isinstance(value, ast.Dict):
        return False
    for key, item in zip(value.keys, value.values):
        if (
            isinstance(key, ast.Constant)
            and key.value == "version"
        ):
            return isinstance(item, ast.Name) and item.id == "PRODUCT_VERSION"
    return False


def _check_changelog(
    root: Path,
    product_version: str,
    errors: list[str],
) -> None:
    path = root / "CHANGELOG.md"
    text = _read_text(path, "CHANGELOG.md", errors)
    if text is None:
        return

    if not UNRELEASED_RE.search(text):
        errors.append("CHANGELOG.md: manca la sezione '## [Unreleased]'")
        return

    unreleased_match = UNRELEASED_RE.search(text)
    assert unreleased_match is not None
    next_heading = CHANGELOG_ANY_HEADING_RE.search(text, unreleased_match.end())
    unreleased_body = text[
        unreleased_match.end() : next_heading.start() if next_heading else len(text)
    ].strip()
    has_unreleased_notes = bool(unreleased_body)

    released: list[tuple[str, int]] = []
    seen: set[str] = set()
    for match in CHANGELOG_HEADING_RE.finditer(text):
        version = match.group(1).strip()
        if version.lower() == "unreleased":
            continue
        if version in seen:
            errors.append(f"CHANGELOG.md: sezione duplicata per {version}")
            continue
        seen.add(version)
        try:
            key = _semver_key(version)
        except CheckError as exc:
            errors.append(f"CHANGELOG.md: {exc}")
            continue
        released.append((version, match.start()))
        if match.group(2) is None:
            errors.append(
                f"CHANGELOG.md: la sezione [{version}] deve avere una data "
                "YYYY-MM-DD"
            )

    # Le sezioni devono essere in ordine di versione decrescente.
    versions = [item[0] for item in released]
    try:
        keys = [_semver_key(v) for v in versions]
    except CheckError:
        keys = []
    for previous, current, prev_key, curr_key in zip(
        versions, versions[1:], keys, keys[1:]
    ):
        if curr_key >= prev_key:
            errors.append(
                "CHANGELOG.md: sezioni fuori ordine o duplicate "
                f"({previous} prima di {current})"
            )

    if not versions:
        errors.append("CHANGELOG.md: nessuna sezione di release trovata")
        return

    latest = versions[0]
    try:
        product_key = _semver_key(product_version)
        latest_key = _semver_key(latest)
    except CheckError:
        return
    if product_key < latest_key:
        errors.append(
            f"versione prodotto {product_version} inferiore all'ultima release "
            f"in CHANGELOG.md ({latest})"
        )
    elif product_key > latest_key and not has_unreleased_notes:
        errors.append(
            "CHANGELOG.md: '## [Unreleased]' è vuoto ma la versione prodotto "
            f"{product_version} è successiva all'ultima release ({latest})"
        )


def check_repository(root: Path, tag: str | None = None) -> tuple[str, list[str]]:
    errors: list[str] = []
    product_version: str | None = None

    version_source = _read_text(root / "backend" / "version.py", "backend/version.py", errors)
    if version_source is not None:
        match = re.search(
            r'^\s*PRODUCT_VERSION\s*=\s*["\']([^"\']+)["\']',
            version_source,
            re.MULTILINE,
        )
        if not match:
            errors.append("backend/version.py: PRODUCT_VERSION non trovato")
        else:
            product_version = match.group(1).strip()
            if not SEMVER_RE.fullmatch(product_version):
                errors.append(
                    f"backend/version.py: PRODUCT_VERSION non è SemVer: {product_version!r}"
                )

    if product_version is None:
        return product_version or "", errors

    # JSON: frontend/package.json
    package_path = root / "frontend" / "package.json"
    package_text = _read_text(package_path, "frontend/package.json", errors)
    if package_text is not None:
        try:
            package_data = json.loads(package_text)
        except json.JSONDecodeError as exc:
            errors.append(f"frontend/package.json: JSON non valido: {exc}")
        else:
            actual = package_data.get("version")
            if actual != product_version:
                errors.append(
                    f"frontend/package.json: version={actual!r}, attesa {product_version!r}"
                )

    # JSON: frontend/package-lock.json (allineato a package.json)
    lock_path = root / "frontend" / "package-lock.json"
    lock_text = _read_text(lock_path, "frontend/package-lock.json", errors)
    if lock_text is not None:
        try:
            lock_data = json.loads(lock_text)
        except json.JSONDecodeError as exc:
            errors.append(f"frontend/package-lock.json: JSON non valido: {exc}")
        else:
            lock_versions = [
                ("version", lock_data.get("version")),
                ("packages[''].version", (lock_data.get("packages") or {}).get("", {}).get("version")),
            ]
            for label, actual in lock_versions:
                if actual != product_version:
                    errors.append(
                        f"frontend/package-lock.json: {label}={actual!r}, "
                        f"attesa {product_version!r}"
                    )

    # JSON: backend/config.example.json
    example_path = root / "backend" / "config.example.json"
    example_text = _read_text(example_path, "backend/config.example.json", errors)
    if example_text is not None:
        try:
            example_data = json.loads(example_text)
        except json.JSONDecodeError as exc:
            errors.append(f"backend/config.example.json: JSON non valido: {exc}")
        else:
            actual = example_data.get("version")
            if actual != product_version:
                errors.append(
                    "backend/config.example.json: version="
                    f"{actual!r}, attesa {product_version!r}"
                )

    # Android: versionName e versionCode
    gradle_path = root / "frontend" / "android" / "app" / "build.gradle"
    gradle_text = _read_text(
        gradle_path, "frontend/android/app/build.gradle", errors
    )
    if gradle_text is not None:
        names = re.findall(r'versionName\s+["\']([^"\']+)["\']', gradle_text)
        codes = re.findall(r"\bversionCode\s+(\d+)\b", gradle_text)
        if len(names) != 1:
            errors.append(
                "frontend/android/app/build.gradle: atteso un solo versionName, "
                f"trovati {len(names)}"
            )
        elif names[0] != product_version:
            errors.append(
                "frontend/android/app/build.gradle: versionName="
                f"{names[0]!r}, attesa {product_version!r}"
            )
        if len(codes) != 1:
            errors.append(
                "frontend/android/app/build.gradle: atteso un solo versionCode, "
                f"trovati {len(codes)}"
            )
        elif int(codes[0]) <= 0:
            errors.append(
                "frontend/android/app/build.gradle: versionCode deve essere > 0"
            )

    # Python: main.py e config.py devono usare PRODUCT_VERSION, non stringhe
    main_text = _read_text(root / "backend" / "main.py", "backend/main.py", errors)
    if main_text is not None:
        if not _imports_product_version(main_text):
            errors.append(
                "backend/main.py: manca 'from version import PRODUCT_VERSION'"
            )
        if not _uses_product_version_in_fastapi(main_text):
            errors.append(
                "backend/main.py: FastAPI(... version=...) deve usare PRODUCT_VERSION"
            )

    config_text = _read_text(root / "backend" / "config.py", "backend/config.py", errors)
    if config_text is not None:
        if not _imports_product_version(config_text):
            errors.append(
                "backend/config.py: manca 'from version import PRODUCT_VERSION'"
            )
        if not _uses_product_version_in_default_config(config_text):
            errors.append(
                'backend/config.py: DEFAULT_CONFIG["version"] deve usare PRODUCT_VERSION'
            )

    _check_changelog(root, product_version, errors)

    if tag is not None:
        normalized = tag.strip()
        if not normalized.startswith("v"):
            errors.append(f"tag {tag!r}: deve iniziare con 'v' (es. v{product_version})")
        elif normalized[1:] != product_version:
            errors.append(
                f"tag {normalized!r}: versione tag {normalized[1:]!r} diversa da "
                f"PRODUCT_VERSION {product_version!r}"
            )

    return product_version, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verifica l'allineamento delle versioni di OmniLocal AI."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Radice del repository (default: directory superiore a scripts/).",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="Tag di release da confrontare con PRODUCT_VERSION (es. v2.8.6).",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve() if args.root else Path(__file__).resolve().parent.parent
    try:
        product_version, errors = check_repository(root, args.tag)
    except CheckError as exc:
        errors = [str(exc)]
        product_version = ""

    if errors:
        print("Version check FALLITO:", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1

    message = f"OK: versione prodotto {product_version} allineata"
    if args.tag:
        message += f" al tag {args.tag}"
    print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
