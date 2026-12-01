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


def main() -> None:
    parser = argparse.ArgumentParser(description="OmniLocal AI Launcher")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--https", action="store_true", help="Abilita HTTPS via Tailscale cert / ./certs/")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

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
