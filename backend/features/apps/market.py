"""Quotazioni e storico mensile per l'app Expense Tracker (proxy Yahoo Finance).

Porta in Python gli endpoint originali `/api/quotes` e `/api/history`, che
giravano come edge function su Vercel. Il browser non può chiamare Yahoo
direttamente (niente CORS), quindi passa dal backend di OmniLocal.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote as urlquote

import httpx

YAHOO = "https://query2.finance.yahoo.com"
UA = "Mozilla/5.0 (compatible; ExpenseTracker/1.0)"
MINOR_UNITS: Dict[str, Tuple[str, float]] = {
    "GBp": ("GBP", 0.01),
    "ZAc": ("ZAR", 0.01),
    "ILA": ("ILS", 0.01),
}
TIMEOUT = httpx.Timeout(8.0, connect=5.0)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _yahoo(client: httpx.Client, path: str) -> Optional[Any]:
    try:
        res = client.get(f"{YAHOO}{path}", headers={"User-Agent": UA})
        if res.status_code != 200:
            return None
        return res.json()
    except Exception:
        return None


def _resolve_symbol(client: httpx.Client, query: str) -> Optional[Dict[str, str]]:
    data = _yahoo(
        client,
        f"/v1/finance/search?q={urlquote(query)}&quotesCount=8&newsCount=0",
    )
    candidates = data.get("quotes") if isinstance(data, dict) and isinstance(data.get("quotes"), list) else []
    usable = [q for q in candidates if isinstance(q, dict) and q.get("symbol") and q.get("isYahooFinance") is not False]
    if not usable:
        return None
    best = next((q for q in usable if q.get("quoteType") in ("EQUITY", "ETF")), usable[0])
    return {
        "symbol": str(best.get("symbol")),
        "name": str(best.get("longname") or best.get("shortname") or ""),
        "exchange": str(best.get("exchDisp") or best.get("exchange") or ""),
    }


def _fetch_price(client: httpx.Client, symbol: str) -> Optional[Dict[str, Any]]:
    data = _yahoo(client, f"/v8/finance/chart/{urlquote(symbol)}?range=1d&interval=1d")
    try:
        meta = data["chart"]["result"][0]["meta"]
    except (KeyError, IndexError, TypeError):
        return None
    raw = meta.get("regularMarketPrice")
    if not isinstance(raw, (int, float)):
        raw = meta.get("previousClose")
    if not isinstance(raw, (int, float)) or raw != raw:
        return None
    price = float(raw)
    currency = str(meta.get("currency") or "EUR").strip()
    minor = MINOR_UNITS.get(currency)
    if minor:
        currency, scale = minor
        price *= scale
    return {"price": price, "currency": currency.upper()}


def _eur_rate(client: httpx.Client, currency: str, cache: Dict[str, Optional[float]]) -> Optional[float]:
    if currency == "EUR":
        return 1.0
    if currency in cache:
        return cache[currency]
    data = _yahoo(client, f"/v8/finance/chart/EUR{currency}=X?range=1d&interval=1d")
    try:
        per_eur = data["chart"]["result"][0]["meta"]["regularMarketPrice"]
    except (KeyError, IndexError, TypeError):
        per_eur = None
    rate = 1.0 / float(per_eur) if isinstance(per_eur, (int, float)) and per_eur > 0 else None
    cache[currency] = rate
    return rate


def handle_quotes(asks: List[Dict[str, Any]]) -> Dict[str, Any]:
    asks = [a for a in (asks or []) if isinstance(a, dict)][:50]
    fx_cache: Dict[str, Optional[float]] = {}
    quotes: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        for ask in asks:
            isin = str(ask.get("isin") or "").strip()
            name = str(ask.get("name") or "").strip()
            ticker = str(ask.get("symbol") or "").strip()
            query = isin or ticker or name
            if not query:
                continue
            key = str(ask.get("key") or "").strip() or query
            matched_by = "isin" if isin else ("symbol" if ticker else "name")
            found = {"symbol": ticker, "name": name or ticker, "exchange": ""} if ticker else _resolve_symbol(client, query)
            if not found and isin and name:
                found = _resolve_symbol(client, name)
                matched_by = "name"
            priced = _fetch_price(client, found["symbol"]) if found else None
            rate = _eur_rate(client, priced["currency"], fx_cache) if priced else None
            if not found or not priced or rate is None:
                unresolved.append(key)
                continue
            quotes.append({
                "key": key,
                "isin": isin or found["symbol"],
                "symbol": found["symbol"],
                "name": found["name"] or name,
                "exchange": found["exchange"],
                "price": priced["price"],
                "currency": priced["currency"],
                "priceEur": priced["price"] * rate,
                "matchedBy": matched_by,
            })
    return {"quotes": quotes, "unresolved": unresolved, "fetchedAt": _now_iso()}


def _month_of(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m")


def _monthly_closes(
    client: httpx.Client, symbol: str, from_seconds: int
) -> Optional[Tuple[str, Dict[str, float]]]:
    import time
    now = int(time.time())
    data = _yahoo(
        client,
        f"/v8/finance/chart/{urlquote(symbol)}?period1={from_seconds}&period2={now}&interval=1mo",
    )
    try:
        result = data["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        return None
    stamps = result.get("timestamp") or []
    closes = (((result.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
    if not stamps:
        return None
    currency = str((result.get("meta") or {}).get("currency") or "EUR").strip()
    scale = 1.0
    minor = MINOR_UNITS.get(currency)
    if minor:
        currency, scale = minor
    by_month: Dict[str, float] = {}
    for i, stamp in enumerate(stamps):
        close = closes[i] if i < len(closes) else None
        if isinstance(close, (int, float)) and close == close:
            by_month[_month_of(stamp)] = float(close) * scale
    return currency.upper(), by_month


def _monthly_eur_rates(
    client: httpx.Client,
    currency: str,
    from_seconds: int,
    cache: Dict[str, Optional[Dict[str, float]]],
) -> Optional[Dict[str, float]]:
    if currency == "EUR":
        return None
    if currency in cache:
        return cache[currency]
    series = _monthly_closes(client, f"EUR{currency}=X", from_seconds)
    rates = None
    if series:
        rates = {m: (1.0 / per_eur if per_eur > 0 else 0.0) for m, per_eur in series[1].items()}
    cache[currency] = rates
    return rates


def _value_at(series: Dict[str, float], month: str) -> Optional[float]:
    if month in series:
        return series[month]
    best = None
    for key in series:
        if key <= month and (best is None or key > best):
            best = key
    return series.get(best) if best else None


def handle_history(asks: List[Dict[str, Any]], from_month: str = "") -> Dict[str, Any]:
    import time
    asks = [a for a in (asks or []) if isinstance(a, dict)][:50]
    if len(from_month) == 7 and from_month[4] == "-" and from_month[:4].isdigit():
        try:
            from_seconds = int(datetime.strptime(from_month, "%Y-%m").replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            from_seconds = int(time.time()) - 10 * 365 * 24 * 3600
    else:
        from_seconds = int(time.time()) - 10 * 365 * 24 * 3600

    fx_cache: Dict[str, Optional[Dict[str, float]]] = {}
    series: Dict[str, List[Dict[str, Any]]] = {}
    unresolved: List[str] = []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        for ask in asks:
            isin = str(ask.get("isin") or "").strip()
            ticker = str(ask.get("symbol") or "").strip()
            name = str(ask.get("name") or "").strip()
            key = str(ask.get("key") or "").strip() or isin or ticker or name
            if not key:
                continue
            if ticker:
                symbol = ticker
            else:
                found = _resolve_symbol(client, isin or name)
                symbol = found["symbol"] if found else None
            prices = _monthly_closes(client, symbol, from_seconds) if symbol else None
            if not prices or not prices[1]:
                unresolved.append(key)
                continue
            currency, by_month = prices
            rates = _monthly_eur_rates(client, currency, from_seconds, fx_cache)
            if currency != "EUR" and not rates:
                unresolved.append(key)
                continue
            out = []
            for month, price in sorted(by_month.items()):
                rate = _value_at(rates, month) if rates else 1.0
                if rate is None or rate != rate:
                    continue
                out.append({"month": month, "priceEur": price * rate})
            if not out:
                unresolved.append(key)
            else:
                series[key] = out
    return {"series": series, "unresolved": unresolved, "fetchedAt": _now_iso()}
