"""
OmniLocal AI — Connettore WorldFin (sola lettura + proxy locale).

Collega il terminale quantitativo WorldFin (http://127.0.0.1:8003) a OmniLocal:
  1. Tool per agenti Qwen (`worldfin_overview`, `worldfin_analyze_ticker`).
  2. Proxy HTTP interno `/worldfin/*` per aprire WorldFin dentro App su PC, Tailscale e APK.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

WORLDFIN_BASE_URL = os.environ.get("WORLDFIN_URL", "http://127.0.0.1:8003").rstrip("/")
WORLDFIN_LAKE_DIR = Path(os.environ.get("WORLDFIN_LAKE_DIR", r"C:\Users\Matteo\worldfin\lake"))


async def _wf_get_json(path: str, timeout: float = 8.0) -> Optional[Any]:
    url = f"{WORLDFIN_BASE_URL}{path}"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.get(url)
            if r.status_code == 200:
                return r.json()
    except Exception:
        return None
    return None


def _read_lake_json(filename: str) -> Optional[Any]:
    p = WORLDFIN_LAKE_DIR / filename
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


async def get_worldfin_overview() -> Dict[str, Any]:
    """Restituisce stato servizi WorldFin, portafoglio, watchlist e stato momentum."""
    health = await _wf_get_json("/health", timeout=4.0)
    portfolio = await _wf_get_json("/portfolio", timeout=6.0)
    watchlists = await _wf_get_json("/api/watchlists", timeout=6.0)
    summary = await _wf_get_json("/dashboard/summary", timeout=6.0)
    momentum = _read_lake_json("worldfin_momentum_state.json")

    online = bool(health is not None)
    out: Dict[str, Any] = {
        "ok": True,
        "worldfin_online": online,
        "base_url": WORLDFIN_BASE_URL,
        "health": health,
    }
    if portfolio is not None:
        out["portfolio"] = portfolio
    if watchlists is not None:
        out["watchlists"] = watchlists
    if summary is not None:
        out["dashboard_summary"] = summary
    if isinstance(momentum, dict):
        # Riassunto compatto dello stato momentum senza dump giganti
        out["momentum_summary"] = {
            k: momentum[k]
            for k in list(momentum.keys())[:20]
        }
    if not online and portfolio is None and momentum is None:
        out["ok"] = False
        out["error"] = f"WorldFin non raggiungibile su {WORLDFIN_BASE_URL}."
    return out


async def analyze_worldfin_ticker(
    symbol: str,
    sections: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Interroga WorldFin in sola lettura per un singolo ticker (quote, fairvalue, ratios, solidity, forecast, news, smc)."""
    sym = (symbol or "").strip().upper()
    if not sym:
        return {"ok": False, "error": "Simbolo ticker obbligatorio (es. AAPL, NVDA, BTC-USD)."}

    allowed_sections = {
        "quote": f"/tick/{quote(sym)}/quote",
        "fairvalue": f"/tick/{quote(sym)}/fairvalue",
        "ratios": f"/tick/{quote(sym)}/ratios",
        "solidity": f"/tick/{quote(sym)}/solidity",
        "forecast": f"/tick/{quote(sym)}/forecast",
        "smc": f"/tick/{quote(sym)}/smc",
        "seasonality": f"/tick/{quote(sym)}/seasonality",
        "news": f"/tick/{quote(sym)}/news",
    }
    wanted = [s.strip().lower() for s in (sections or ["quote", "fairvalue", "ratios", "solidity", "forecast"]) if s.strip().lower() in allowed_sections]
    if not wanted:
        wanted = ["quote", "fairvalue", "ratios"]

    results: Dict[str, Any] = {}
    for sec in wanted[:6]:
        data = await _wf_get_json(allowed_sections[sec], timeout=10.0)
        if data is not None:
            results[sec] = data

    if not results:
        return {
            "ok": False,
            "symbol": sym,
            "error": f"Nessun dato restituito da WorldFin per '{sym}' (verifica che WorldFin sia avviato su {WORLDFIN_BASE_URL}).",
        }
    return {"ok": True, "symbol": sym, "data": results}
