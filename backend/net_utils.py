"""Utility di rete locali (LAN, Tailscale, certificati HTTPS) per OmniLocal AI Core."""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

_TS_IP_CACHE: Optional[str] = None
_TS_DNS_CACHE: Optional[str] = None


def _detect_gpu_label() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            encoding="utf-8",
            errors="ignore",
            timeout=2,
        ).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    return "GPU Host"


def detect_lan_ip() -> str:
    """Rileva automaticamente l'indirizzo IP locale nella rete LAN."""
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    return lan_ip


def _find_tailscale_exe() -> str:
    for cand in [
        "tailscale",
        r"C:\Program Files\Tailscale\tailscale.exe",
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    ]:
        if cand == "tailscale" or os.path.isfile(cand):
            return cand
    return "tailscale"


def detect_tailscale_ip() -> Optional[str]:
    """Rileva dinamicamente l'eventuale IP Tailscale (range CGNAT 100.64.0.0/10) su questo host."""
    global _TS_IP_CACHE
    ts_bin = _find_tailscale_exe()
    try:
        out = subprocess.check_output(
            [ts_bin, "ip", "-4"], text=True, stderr=subprocess.DEVNULL, timeout=3.0
        ).strip()
        if out:
            first = out.splitlines()[0].strip()
            if first:
                _TS_IP_CACHE = first
                return first
    except Exception:
        pass

    try:
        cgnat = ipaddress.ip_network("100.64.0.0/10")
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip_str = info[4][0]
            try:
                if ipaddress.ip_address(ip_str) in cgnat:
                    _TS_IP_CACHE = ip_str
                    return ip_str
            except Exception:
                pass
    except Exception:
        pass
    return _TS_IP_CACHE


def detect_tailscale_dns() -> Optional[str]:
    """Rileva il dominio MagicDNS Tailscale (necessario per certificati HTTPS e WebGPU mobile)."""
    global _TS_DNS_CACHE
    ts_bin = _find_tailscale_exe()
    try:
        raw = subprocess.check_output(
            [ts_bin, "status", "--json"], text=True, stderr=subprocess.DEVNULL, timeout=3.0
        )
        data = json.loads(raw)
        cert_domains = data.get("CertDomains") or []
        if cert_domains:
            _TS_DNS_CACHE = str(cert_domains[0]).rstrip(".")
            return _TS_DNS_CACHE
        dns_name = (data.get("Self") or {}).get("DNSName") or ""
        if dns_name:
            _TS_DNS_CACHE = str(dns_name).rstrip(".")
            return _TS_DNS_CACHE
    except Exception:
        pass
    return _TS_DNS_CACHE


def get_https_cert_paths() -> Optional[Dict[str, str]]:
    """Verifica se esistono certificati TLS in ./certs/ per servire WebGPU/Client-Hints via HTTPS."""
    certs_dir = Path(__file__).resolve().parent.parent / "certs"
    if not certs_dir.is_dir():
        return None
    crts = sorted(list(certs_dir.glob("*.crt")) + list(certs_dir.glob("*.pem")))
    keys = sorted(certs_dir.glob("*.key"))
    for crt in crts:
        if crt.name.endswith("-key.pem"):
            continue
        stem = crt.stem
        matching_key = certs_dir / f"{stem}.key"
        if matching_key.is_file():
            return {"certfile": str(crt), "keyfile": str(matching_key)}
    if crts and keys:
        return {"certfile": str(crts[0]), "keyfile": str(keys[0])}
    return None


def get_network_device_status() -> Dict[str, Any]:
    """Fornisce le coordinate di rete per connettere N dispositivi (telefoni, tablet, laptop, PC remoti)."""
    hostname = socket.gethostname()
    lan_ip = detect_lan_ip()
    tailscale_ip = detect_tailscale_ip()
    tailscale_dns = detect_tailscale_dns()
    tls_certs = get_https_cert_paths()
    gpu_label = _detect_gpu_label()

    https_host = tailscale_dns or tailscale_ip or lan_ip
    https_url = (
        f"https://{https_host}:8000"
        if tls_certs
        else (f"https://{tailscale_dns}" if tailscale_dns else None)
    )

    devices = [
        {
            "id": "host-workstation",
            "name": f"Workstation GPU ({hostname})",
            "type": "server_gpu",
            "ip": lan_ip,
            "status": "online",
            "is_current_host": True,
        }
    ]
    if tailscale_ip:
        devices.append(
            {
                "id": "tailscale-node",
                "name": "Rete Protetta Tailscale (Accesso Globale)",
                "type": "vpn_node",
                "ip": tailscale_ip,
                "dns_name": tailscale_dns,
                "status": "online",
                "is_current_host": False,
            }
        )
    devices.append(
        {
            "id": "mobile-client",
            "name": "Dispositivi Mobili (Android APK / Web)",
            "type": "mobile_client",
            "status": "ready",
            "hint": (
                f"Apri {https_url or (tailscale_ip + ':8000') if tailscale_ip else ('http://' + lan_ip + ':8000')}"
            )
            + " da qualunque telefono o laptop per accedere al server.",
            "is_current_host": False,
        }
    )

    return {
        "host_name": hostname,
        "server_role": f"OmniLocal Host Node ({gpu_label})",
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "tailscale_dns": tailscale_dns,
        "https_configured": bool(tls_certs),
        "https_url": https_url,
        "lan_url": f"http://{lan_ip}:8000",
        "tailscale_url": f"http://{tailscale_ip}:8000" if tailscale_ip else None,
        "localhost_url": "http://127.0.0.1:8000",
        "tailscale_active": bool(tailscale_ip),
        "connected_devices": devices,
    }
