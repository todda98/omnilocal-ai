"""
OmniLocal AI - Foundation Open-Core Licensing (Ed25519 Offline Verification).

In modalita' testing/sviluppo (default finche' non viene attivato
OMNILOCAL_LICENSE_MODE=strict) TUTTE le capability e i profili sono sbloccati
gratuitamente, mantenendo pero' gia' attivo lo schema `tier` ("free" | "paid")
e la verifica offline Ed25519 per il rilascio commerciale futuro.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import DATA_DIR

# Chiave pubblica Ed25519 ufficiale OmniLocal Pro (verifica offline delle licenze OMNI1.*)
DEFAULT_PUBLIC_KEY_B64 = "sKFID7KEgl3E11A2iJGgyFBCn6LFZ_4FNB6Fdp6BYKM"
LICENSE_FILE = DATA_DIR / "license.json"
# Build-time constant stamped to True by build_pro_release.ps1 before native/binary packaging.
_PRO_BUILD_STRICT = False


def is_hardened_pro_runtime() -> bool:
    """Return True inside frozen/compiled Pro builds where env bypasses are forbidden."""
    return bool(_PRO_BUILD_STRICT or getattr(sys, "frozen", False))


def get_license_mode() -> str:
    if is_hardened_pro_runtime():
        return "strict"
    mode = os.environ.get("OMNILOCAL_LICENSE_MODE", "dev").strip().lower()
    return "strict" if mode == "strict" else "dev"


def is_dev_unlock_active() -> bool:
    return get_license_mode() != "strict"


def _load_license_record() -> Dict[str, Any]:
    env_key = os.environ.get("OMNILOCAL_LICENSE_KEY", "").strip()
    if env_key:
        return {"key": env_key}
    try:
        if LICENSE_FILE.is_file():
            data = json.loads(LICENSE_FILE.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _b64url_decode(raw: str) -> bytes:
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def verify_offline_license_key(
    token: str,
    *,
    public_key_b64: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Verifica una licenza offline nel formato `OMNI1.<payload_b64>.<sig_b64>`.
    Se manca la libreria `cryptography` o la public key, fail-closed in strict mode.
    """
    raw = (token or "").strip()
    if not raw or not raw.startswith("OMNI1."):
        return {"valid": False, "reason": "Formato licenza non valido", "features": [], "tier": "free"}
    parts = raw.split(".")
    if len(parts) != 3:
        return {"valid": False, "reason": "Struttura token licenza non valida", "features": [], "tier": "free"}

    try:
        payload_bytes = _b64url_decode(parts[1])
        sig_bytes = _b64url_decode(parts[2])
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return {"valid": False, "reason": "Payload licenza corrotto", "features": [], "tier": "free"}

    if is_hardened_pro_runtime():
        # Pin strictly to the official Ed25519 public key in frozen/Pro binaries
        # so OMNILOCAL_LICENSE_PUBKEY env overrides cannot forge licenses.
        pub_b64 = DEFAULT_PUBLIC_KEY_B64
    else:
        pub_b64 = (public_key_b64 or os.environ.get("OMNILOCAL_LICENSE_PUBKEY", "") or DEFAULT_PUBLIC_KEY_B64).strip()
    if not pub_b64:
        return {"valid": False, "reason": "Public key Ed25519 non configurata", "features": [], "tier": "free"}

    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        pub = Ed25519PublicKey.from_public_bytes(_b64url_decode(pub_b64))
        pub.verify(sig_bytes, parts[1].encode("ascii"))
    except Exception:
        return {"valid": False, "reason": "Firma Ed25519 non valida", "features": [], "tier": "free"}

    exp_raw = str(payload.get("expires_at") or "").strip()
    if exp_raw:
        try:
            exp_dt = datetime.fromisoformat(exp_raw.replace("Z", "+00:00"))
            cur_dt = now or datetime.now(timezone.utc)
            if cur_dt.tzinfo is None:
                cur_dt = cur_dt.replace(tzinfo=timezone.utc)
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            if cur_dt > exp_dt:
                return {"valid": False, "reason": "Licenza scaduta", "features": [], "tier": "free"}
        except ValueError:
            return {"valid": False, "reason": "Data scadenza non valida", "features": [], "tier": "free"}

    feats = [str(f).strip().lower() for f in (payload.get("features") or []) if str(f).strip()]
    return {
        "valid": True,
        "reason": "Licenza verificata offline",
        "features": feats,
        "tier": str(payload.get("tier") or "pro"),
        "holder": str(payload.get("holder") or ""),
    }


def is_feature_unlocked(feature_id: str, *, tier: str = "free") -> bool:
    """
    Ritorna True se:
      - tier == 'free'
      - oppure modalita' dev/test attiva (default in questa fase)
      - oppure esiste una licenza offline Ed25519 valida per `feature_id` / '*'.
    """
    clean_tier = (tier or "free").strip().lower()
    if clean_tier == "free" or is_dev_unlock_active():
        return True
    rec = _load_license_record()
    res = verify_offline_license_key(str(rec.get("key") or ""))
    if not res.get("valid"):
        return False
    feats: List[str] = res.get("features") or []
    return "*" in feats or "all" in feats or (feature_id or "").strip().lower() in feats


def get_licensing_status() -> Dict[str, Any]:
    rec = _load_license_record()
    verified = verify_offline_license_key(str(rec.get("key") or "")) if rec.get("key") else None
    return {
        "mode": get_license_mode(),
        "dev_unlock": is_dev_unlock_active(),
        "has_license_key": bool(rec.get("key")),
        "license_valid": bool(verified and verified.get("valid")),
        "features": (verified.get("features") if verified else []),
        "tier": ("dev-all-unlocked" if is_dev_unlock_active() else (verified.get("tier") if verified and verified.get("valid") else "free")),
    }
