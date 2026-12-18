"""
OmniLocal AI - Portable Launcher (HTTP / Tailscale HTTPS)
Avvia uvicorn su porta 8000; con --https (o se presenti certificati in ./certs/)
genera/usa i certificati Tailscale TLS per abilitare WebGPU e Client Hints da mobile.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
    _orig_popen_init = subprocess.Popen.__init__

    def _silent_popen_init(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0)
        if not (flags & getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10)):
            kwargs["creationflags"] = flags | subprocess.CREATE_NO_WINDOW
        return _orig_popen_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _silent_popen_init

from projects_manager import _find_tailscale_exe, detect_tailscale_dns, get_https_cert_paths


def ensure_tailscale_certs() -> dict | None:
    existing = get_https_cert_paths()
    if existing:
        return existing

    dns_name = detect_tailscale_dns()
    if not dns_name:
        return None

    certs_dir = Path(__file__).resolve().parent.parent / "certs"
    certs_dir.mkdir(parents=True, exist_ok=True)
    cert_file = certs_dir / f"{dns_name}.crt"
    key_file = certs_dir / f"{dns_name}.key"
    ts_bin = _find_tailscale_exe()
    try:
        subprocess.run(
            [ts_bin, "cert", "--cert-file", str(cert_file), "--key-file", str(key_file), dns_name],
            check=True,
        )
        if cert_file.is_file() and key_file.is_file():
            return {"certfile": str(cert_file), "keyfile": str(key_file)}
    except Exception as e:
        print(f"[HTTPS] Impossibile ottenere certificato Tailscale ({e}); avvio in HTTP.")
    return None


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _has_api_token() -> bool:
    """Token presente via env OMNILOCAL_API_TOKEN o chiave 'api_token' in config.json?"""
    if os.environ.get("OMNILOCAL_API_TOKEN", "").strip():
        return True
    try:
        from config import load_config
        return bool(str(load_config().get("api_token") or "").strip())
    except Exception:
        return False


def _configure_memory_logging() -> None:
    """Porta il logger della memoria a INFO su stderr (server.err), così lo
    shadow v2 (memory_v2_live / rerank_shadow) viene davvero registrato."""
    import logging

    mem_logger = logging.getLogger("omnilocal.memory")
    if not any(getattr(h, "_omnilocal_memory", False) for h in mem_logger.handlers):
        handler = logging.StreamHandler()
        handler._omnilocal_memory = True
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        mem_logger.addHandler(handler)
    mem_logger.setLevel(logging.INFO)
    mem_logger.propagate = False  # evita righe duplicate dai logger root/uvicorn


def main() -> None:
    _configure_memory_logging()
    parser = argparse.ArgumentParser(description="OmniLocal AI Launcher")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--https", action="store_true", help="Abilita HTTPS via Tailscale cert / ./certs/")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    # Sicurezza: se il server è esposto su LAN/Tailscale (host non-localhost) il token API
    # è obbligatorio, altrimenti le restano aperte a chi raggiunge la porta.
    # Override esplicito: OMNILOCAL_INSECURE_LAN=1 (sconsigliato).
    if args.host not in LOCAL_HOSTS and not _has_api_token():
        if os.environ.get("OMNILOCAL_INSECURE_LAN", "").strip() == "1":
            print(
                "[SICUREZZA] ATTENZIONE: il server è esposto su "
                f"{args.host} SENZA token API (OMNILOCAL_INSECURE_LAN=1). "
                "Chiunque sulla rete può usare chat, modelli e workspace.",
                file=sys.stderr,
            )
        else:
            print(
                "[SICUREZZA] Rifiuto di avviare: host "
                f"'{args.host}' non è localhost e nessun token API è configurato.\n"
                "  Opzioni:\n"
                "    1) imposta un token:  $env:OMNILOCAL_API_TOKEN = 'una-stringa-segreta'\n"
                "       oppure aggiungi \"api_token\": \"...\" in backend/config.json\n"
                "    2) usa --host 127.0.0.1 per restare in locale\n"
                "    3) override consapevole: $env:OMNILOCAL_INSECURE_LAN = '1'",
                file=sys.stderr,
            )
            sys.exit(1)

    certs = ensure_tailscale_certs() if args.https else get_https_cert_paths()
    kwargs = {"host": args.host, "port": args.port, "reload": args.reload}
    if certs:
        kwargs["ssl_certfile"] = certs["certfile"]
        kwargs["ssl_keyfile"] = certs["keyfile"]
        print(f"Avvio OmniLocal AI HTTPS su https://{args.host}:{args.port} ...")
    else:
        print(f"Avvio OmniLocal AI HTTP su http://{args.host}:{args.port} ...")

    import uvicorn
    uvicorn.run("main:app", **kwargs)


if __name__ == "__main__":
    main()
