"""
OmniLocal AI - Cifratura portabile locale dei segreti (Fernet AES-128-CBC + HMAC-SHA256).

Cifra password IMAP/SMTP, token OAuth, header MCP e variabili env prima di
salvarli in SQLite. La chiave master vive in `DATA_DIR/.vault.key` (oppure
nell'env `OMNILOCAL_VAULT_KEY`) e non viene mai inclusa nelle risposte API.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict

from cryptography.fernet import Fernet, InvalidToken

from config import DATA_DIR

_KEY_LOCK = threading.Lock()
_VAULT_PREFIX = "enc:v1:"


def get_vault_key_path() -> Path:
    """Restituisce il percorso corrente della chiave master locale."""
    env_dir = os.environ.get("OMNILOCAL_DATA_DIR", "").strip()
    base = Path(env_dir) if env_dir else DATA_DIR
    return base / ".vault.key"


def _load_or_create_fernet() -> Fernet:
    env_key = os.environ.get("OMNILOCAL_VAULT_KEY", "").strip()
    if env_key:
        return Fernet(env_key.encode("ascii"))

    with _KEY_LOCK:
        key_path = get_vault_key_path()
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.is_file():
            raw = key_path.read_bytes().strip()
            if raw:
                return Fernet(raw)
        key = Fernet.generate_key()
        key_path.write_bytes(key)
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
        return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    """Cifra una stringa sensibile; ritorna '' se vuota."""
    raw = (plaintext or "").strip()
    if not raw:
        return ""
    if raw.startswith(_VAULT_PREFIX):
        return raw
    token = _load_or_create_fernet().encrypt(raw.encode("utf-8")).decode("ascii")
    return f"{_VAULT_PREFIX}{token}"


def decrypt_secret(ciphertext: str) -> str:
    """Decifra un segreto salvato nel vault; gestisce anche fallback legacy non prefissato."""
    raw = (ciphertext or "").strip()
    if not raw:
        return ""
    if not raw.startswith(_VAULT_PREFIX):
        return raw
    payload = raw[len(_VAULT_PREFIX):].encode("ascii")
    try:
        return _load_or_create_fernet().decrypt(payload).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def encrypt_json(obj: Any) -> str:
    """Serializza e cifra un dizionario/lista di segreti."""
    if not obj:
        return ""
    return encrypt_secret(json.dumps(obj, ensure_ascii=False))


def decrypt_json(ciphertext: str, default: Any = None) -> Any:
    """Decifra e deserializza un oggetto JSON protetto."""
    fallback = {} if default is None else default
    raw = decrypt_secret(ciphertext)
    if not raw:
        return fallback
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(fallback)) else fallback
    except Exception:
        return fallback


def mask_secret(plaintext_or_enc: str) -> str:
    """Maschera un segreto per l'esposizione sicura in UI/log senza mostrare il valore."""
    val = decrypt_secret(plaintext_or_enc) if (plaintext_or_enc or "").startswith(_VAULT_PREFIX) else (plaintext_or_enc or "")
    if not val:
        return ""
    if len(val) <= 4:
        return "••••"
    return "••••••••" + val[-2:]
