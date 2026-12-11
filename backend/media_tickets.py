"""
OmniLocal AI - Ticket HMAC monouso-scadente per i file multimediali (spec Fase 1.4).

I tag <img>/<a> non possono inviare header di autorizzazione: invece di esporre
il token API a lungo termine nella query string (che finisce in log, cronologia
e header Referer), il backend emette ticket HMAC-SHA256 brevi e limitati a un
singolo filename. Verificati costanti nel tempo (hmac.compare_digest).
"""

import base64
import hashlib
import hmac
import secrets
import time
from typing import Any, Dict

from server_core import get_configured_api_token

TICKET_TTL_SEC = 300
TICKET_MAX_TTL_SEC = 3600

# Chiave di processo (fallback quando nessun token API e' configurato):
# i ticket non sopravvivono al riavvio del server, ma il TTL e' comunque breve.
_PROCESS_KEY = secrets.token_bytes(32)


def _hmac_key() -> bytes:
    token = get_configured_api_token()
    if token:
        return hashlib.sha256(f"omnilocal-media-ticket-v1:{token}".encode("utf-8")).digest()
    return _PROCESS_KEY


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def create_media_ticket(filename: str, ttl_sec: int = TICKET_TTL_SEC) -> Dict[str, Any]:
    """Emette un ticket signed per `filename`. Restituisce {ticket, expires_at, filename}."""
    name = (filename or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError("Nome file non valido per il ticket multimediale.")
    ttl = max(1, min(int(ttl_sec or TICKET_TTL_SEC), TICKET_MAX_TTL_SEC))
    exp = int(time.time()) + ttl
    payload = f"{name}:{exp}"
    sig = hmac.new(_hmac_key(), payload.encode("utf-8"), hashlib.sha256).digest()
    ticket = f"{_b64url_encode(payload.encode('utf-8'))}.{_b64url_encode(sig)}"
    return {"ticket": ticket, "expires_at": exp, "filename": name}


def verify_media_ticket(ticket: str, filename: str) -> bool:
    """True solo se la firma HMAC e' valida, il filename coincide e il ticket non e' scaduto."""
    try:
        if not ticket or "." not in ticket:
            return False
        payload_b64, sig_b64 = ticket.split(".", 1)
        payload = _b64url_decode(payload_b64).decode("utf-8")
        file_part, exp_str = payload.rsplit(":", 1)
        exp = int(exp_str)
        if file_part != filename:
            return False
        if exp < int(time.time()):
            return False
        expected = hmac.new(_hmac_key(), payload.encode("utf-8"), hashlib.sha256).digest()
        return hmac.compare_digest(expected, _b64url_decode(sig_b64))
    except Exception:
        return False