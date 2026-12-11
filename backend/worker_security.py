"""
OmniLocal AI - Isolated Worker Role Guard & X25519 End-to-End Encryption
Impedisce l'accesso ai file/DB privati dell'host quando OMNILOCAL_ROLE=worker,
valida i job della mesh con allowlist rigorosa e fornisce trasporto cifrato X25519 + AES-256-GCM.
"""

import base64
import hashlib
import json
import os
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_WORKER_ALLOWED_PREFIXES = (
    "/api/status",
    "/api/system/gpu",
    "/api/models/active",
    "/api/media/models",
    "/api/mesh/",
    "/ws/mesh/",
)

_WORKER_BLOCKED_PREFIXES = (
    "/api/projects",
    "/api/conversations",
    "/api/system/config",
    "/api/models/download",
    "/api/media/gallery",
    "/api/media/file",
    "/api/settings",
    "/api/backup",
    "/v1/",
)

_SAFE_MEDIA_ALLOWLIST = {
    "flux.2-klein-9b",
    "z-image-turbo",
    "sdxl-turbo",
    "sdxl",
    "realistic-vision-v5.1",
    "qwen-image-2.1-turbo",
    "qwen-image-2.1",
}


def get_node_role() -> str:
    raw = os.environ.get("OMNILOCAL_ROLE", "node").strip().lower()
    return "worker" if raw == "worker" else "node"


def is_worker_role() -> bool:
    return get_node_role() == "worker"


def get_worker_mode() -> str:
    raw = os.environ.get("OMNILOCAL_WORKER_MODE", "auto").strip().lower()
    return raw if raw in ("llm", "media", "auto") else "auto"


def is_route_allowed_in_worker_mode(path: str) -> bool:
    """In OMNILOCAL_ROLE=worker blocca chat private, DB utente, galleria su disco e codebase explorer."""
    if not is_worker_role():
        return True
    p = (path or "").lower()
    for blk in _WORKER_BLOCKED_PREFIXES:
        if p.startswith(blk):
            return False
    if p.startswith("/api/") or p.startswith("/ws/"):
        return any(p.startswith(ok) for ok in _WORKER_ALLOWED_PREFIXES)
    return True


def get_worker_allowed_models() -> List[str]:
    env_allow = os.environ.get("OMNILOCAL_WORKER_ALLOWED_MODELS", "").strip()
    if env_allow:
        return [x.strip() for x in env_allow.split(",") if x.strip()]
    return sorted(_SAFE_MEDIA_ALLOWLIST)


def validate_worker_job(kind: str, payload: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
    """Valida e sanitizza un job remoto prima di eseguirlo sul worker isolato (zero file host)."""
    if not isinstance(payload, dict):
        return False, "Payload job non valido.", {}

    clean = dict(payload)
    if kind == "llm_chat":
        messages = clean.get("messages")
        if not isinstance(messages, list) or not messages:
            return False, "Campo messages mancante per llm_chat.", {}
        sanitized_msgs = []
        for m in messages[-16:]:
            role = str(m.get("role") or "user")
            if role not in ("system", "user", "assistant"):
                role = "user"
            content = str(m.get("content") or "")[:16000]
            sanitized_msgs.append({"role": role, "content": content})
        clean["messages"] = sanitized_msgs
        clean["max_tokens"] = max(16, min(2048, int(clean.get("max_tokens") or 512)))
        clean["temperature"] = max(0.0, min(1.5, float(clean.get("temperature") if clean.get("temperature") is not None else 0.7)))
        return True, "ok", clean

    if kind == "image_generate":
        prompt = str(clean.get("prompt") or "").strip()[:1000]
        if not prompt:
            return False, "Prompt immagine vuoto.", {}
        model_id = str(clean.get("model_id") or "Z-Image-Turbo").strip()
        # In worker mode blocca percorsi filesystem arbitrari (consente solo ID modello verificati o org/repo)
        if os.path.isabs(model_id) or ".." in model_id or "\\" in model_id:
            return False, f"Percorso locale non consentito in modalita worker: {model_id}", {}
        allowed_set = {m.lower() for m in get_worker_allowed_models()}
        # Spec Fase 1.3: nessun bypass per "org/repo" — solo ID in allowlist
        # (estendibile via OMNILOCAL_WORKER_ALLOWED_MODELS).
        if model_id.lower() not in allowed_set:
            return False, f"Modello '{model_id}' non autorizzato nell'allowlist worker.", {}
        # Blocca caricamento file locali lora/input_image dall'host del contributor
        clean.pop("lora", None)
        clean.pop("input_image", None)
        clean["prompt"] = prompt
        clean["model_id"] = model_id
        clean["width"] = max(256, min(1280, int(clean.get("width") or 1024)))
        clean["height"] = max(256, min(1280, int(clean.get("height") or 1024)))
        clean["steps"] = max(1, min(32, int(clean.get("steps") or 8)))
        clean["guidance"] = max(0.0, min(12.0, float(clean.get("guidance") if clean.get("guidance") is not None else 0.0)))
        clean["seed"] = int(clean.get("seed") if clean.get("seed") is not None else secrets.randbelow(2**31 - 1))
        return True, "ok", clean

    return False, f"Tipo di job sconosciuto: {kind}", {}


# --- X25519 + HKDF-SHA256 + AES-256-GCM Blind Relay Transport ---

def generate_x25519_keypair() -> Tuple[bytes, str]:
    priv = x25519.X25519PrivateKey.generate()
    priv_raw = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return priv_raw, base64.b64encode(pub_raw).decode("ascii")


def _derive_aes_key(priv_raw: bytes, peer_pub_b64: str, context: bytes = b"omnilocal-mesh-e2ee-v1") -> bytes:
    priv = x25519.X25519PrivateKey.from_private_bytes(priv_raw)
    peer_pub = x25519.X25519PublicKey.from_public_bytes(base64.b64decode(peer_pub_b64))
    shared = priv.exchange(peer_pub)
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=context,
    ).derive(shared)


def encrypt_for_peer(data_obj: Dict[str, Any], recipient_pub_b64: str) -> Dict[str, str]:
    """Cifra un payload JSON per un destinatario X25519 usando chiave effimera (Forward Secrecy)."""
    eph_priv_raw, eph_pub_b64 = generate_x25519_keypair()
    aes_key = _derive_aes_key(eph_priv_raw, recipient_pub_b64)
    nonce = os.urandom(12)
    plaintext = json.dumps(data_obj, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(aes_key).encrypt(nonce, plaintext, None)
    return {
        "epk": eph_pub_b64,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ct": base64.b64encode(ct).decode("ascii"),
    }


def decrypt_from_peer(envelope: Dict[str, str], recipient_priv_raw: bytes) -> Dict[str, Any]:
    """Decifra una busta X25519 + AES-256-GCM ricevuta tramite il relay cieco."""
    aes_key = _derive_aes_key(recipient_priv_raw, envelope["epk"])
    nonce = base64.b64decode(envelope["nonce"])
    ct = base64.b64decode(envelope["ct"])
    plaintext = AESGCM(aes_key).decrypt(nonce, ct, None)
    return json.loads(plaintext.decode("utf-8"))


# --- Identità nodo Ed25519 (spec Fase 1.3) ---
# Chiave identitaria persistente: il node_id deriva dalla chiave pubblica,
# non più dall'hostname (spoofabile). La chiave privata non lascia mai il nodo.

_NODE_IDENTITY_PATH = Path(__file__).resolve().parent / "mesh_node_ed25519.key"


def load_or_create_node_identity(key_path: Optional[Path] = None) -> Dict[str, Any]:
    from cryptography.hazmat.primitives.asymmetric import ed25519

    path = Path(key_path) if key_path else _NODE_IDENTITY_PATH
    if path.exists():
        priv = serialization.load_pem_private_key(path.read_bytes(), password=None)
    else:
        priv = ed25519.Ed25519PrivateKey.generate()
        pem = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        path.write_bytes(pem)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_b64 = base64.b64encode(pub_raw).decode("ascii")
    node_id = "omni-" + hashlib.sha256(pub_raw).hexdigest()[:12]
    return {"private_key": priv, "pub_b64": pub_b64, "node_id": node_id}


def identity_register_message(node_id: str) -> bytes:
    """Messaggio canonico firmato alla registrazione (relay + worker concordano)."""
    return json.dumps({"type": "register", "node_id": node_id}, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_identity_message(priv, message: bytes) -> str:
    return base64.b64encode(priv.sign(message)).decode("ascii")


def verify_identity_signature(pub_b64: str, message: bytes, sig_b64: str) -> bool:
    from cryptography.hazmat.primitives.asymmetric import ed25519

    try:
        pub = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64))
        pub.verify(base64.b64decode(sig_b64), message)
        return True
    except Exception:
        return False
