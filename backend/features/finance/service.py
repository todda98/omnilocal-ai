"""Logica Finanze: riepiloghi, budget, ricorrenti, portafoglio e import CSV."""
from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from . import repository as repo

# (nome, tipo, colore, parole chiave per l'auto-categorizzazione)
DEFAULT_CATEGORIES = [
    ("Alimentari", "expense", "#10b981",
     "esselunga, coop, conad, carrefour, lidl, eurospin, pam, supermerc, iper, aldi, penny, deco, "
     "mercato, macelleria, pescheria, panetteria, forno, alimentari, grocery"),
    ("Casa", "expense", "#6366f1",
     "affitto, mutuo, condominio, ikea, brico, leroy merlin, mondo convenienza, arredamento, "
     "mobilificio, ferramenta, imbiancatura"),
    ("Trasporti", "expense", "#f59e0b",
     "eni, q8, ip, tamoil, esso, benzina, carburante, diesel, trenitalia, italo, atm, atac, gtt, "
     "taxi, uber, bolt, parcheggio, parking, autostrad, telepass, pedaggio, rimessa, bus"),
    ("Bollette", "expense", "#0ea5e9",
     "enel, eni gas, a2a, acea, hera, iren, illumia, edison, sorgenia, engie, tim, vodafone, "
     "windtre, wind, iliad, fastweb, fibra, adsl, bolletta, utenz"),
    ("Salute", "expense", "#ef4444",
     "farmacia, parafarmacia, medico, dentista, ospedale, asl, clinica, analisi, laboratorio, "
     "ottica, fisioterap"),
    ("Svago", "expense", "#ec4899",
     "ristorante, pizzeria, bar, caffe, osteria, trattoria, mcdonald, burger, glovo, deliveroo, "
     "just eat, cinema, teatro, concerto, ticketone, palestra, gym, hotel, booking, airbnb, "
     "viaggio, steam, playstation, nintendo, xbox"),
    ("Abbonamenti", "expense", "#8b5cf6",
     "netflix, spotify, disney, prime video, dazn, youtube, icloud, google one, dropbox, chatgpt, "
     "openai, abbonamento, subscription, microsoft 365, adobe"),
    ("Altro", "expense", "#71717a", ""),
    ("Stipendio", "income", "#22c55e",
     "stipendio, salary, salario, payroll, cedolino, bonifico stipendio, emolument"),
    ("Rimborsi", "income", "#14b8a6",
     "rimborso, refund, cashback, storno, ress"),
    ("Investimenti", "income", "#3b82f6",
     "dividendo, dividend, cedola, interesse attivo, acquisto etf, acquisto azioni, vendita etf, "
     "vendita azioni, broker, trading, conto deposito"),
]

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y")
DATE_ALIASES = ("date", "data", "data contabile", "data operazione", "valuta", "booking date",
                "transaction date", "started date", "completed date", "data di inizio", "data completamento")
AMOUNT_ALIASES = ("amount", "importo", "euro", "eur", "valore", "amount (eur)", "importo (eur)",
                  "transaction amount", "importo transazione")
DESC_ALIASES = ("description", "descrizione", "causale", "dettagli", "details", "memo", "narrative",
                "operazione", "note")
MERCHANT_ALIASES = ("merchant", "esercente", "beneficiario", "payee", "counterparty", "nome")
DEBIT_ALIASES = ("debit", "dare", "uscite", "addebito", "importo dare", "withdrawal", "money out", "out")
CREDIT_ALIASES = ("credit", "avere", "entrate", "accredito", "importo avere", "deposit", "money in", "in")
STATUS_ALIASES = ("state", "status", "stato")
SKIP_STATES = ("reverted", "failed", "declined", "cancelled", "canceled", "annullato", "rifiutato")


def _now() -> str:
    return repo.now_iso()


def current_period() -> str:
    return date.today().strftime("%Y-%m")


def ensure_categories(owner_id: str) -> None:
    existing = repo.list_categories(owner_id)
    if not existing:
        for name, kind, color, keywords in DEFAULT_CATEGORIES:
            repo.insert_category(owner_id, {"name": name, "kind": kind, "color": color, "keywords": keywords})
        return
    # Backfill parole chiave mancanti sulle categorie predefinite gia' esistenti.
    defaults = {name.lower(): keywords for name, _kind, _color, keywords in DEFAULT_CATEGORIES}
    for cat in existing:
        if not (cat.get("keywords") or "").strip():
            kw = defaults.get(str(cat.get("name") or "").strip().lower())
            if kw:
                repo.update_category(owner_id, cat["id"], {"keywords": kw})


def _split_keywords(category: Dict[str, Any]) -> List[str]:
    raw = category.get("keywords") or ""
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = str(raw).split(",")
    return [p.strip().lower() for p in parts if p.strip()]


def categorize_description(text: str, amount: float, categories: List[Dict[str, Any]]) -> Tuple[str, str]:
    """Categorizza con le regole a parole chiave. Ritorna (category_id, fonte)."""
    low = str(text or "").strip().lower()
    if not low:
        return "", ""
    want_kind = "income" if float(amount or 0) > 0 else "expense"
    best_id = ""
    best_len = 0
    for cat in categories:
        if (cat.get("kind") or "expense") != want_kind:
            continue
        for kw in _split_keywords(cat):
            # La parola chiave piu' lunga vince: e' la piu' specifica.
            if kw in low and len(kw) > best_len:
                best_id = str(cat.get("id") or "")
                best_len = len(kw)
    return (best_id, "rule") if best_id else ("", "")


def _month_bounds(period: str) -> Tuple[str, str]:
    try:
        year, month = [int(x) for x in period.split("-")[:2]]
        last = calendar.monthrange(year, month)[1]
        return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last:02d}"
    except Exception:
        today = date.today()
        return today.replace(day=1).isoformat(), today.isoformat()


def _shift_period(period: str, delta_months: int) -> str:
    year, month = [int(x) for x in period.split("-")[:2]]
    total = year * 12 + (month - 1) + delta_months
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def _round(value: float) -> float:
    return round(float(value or 0), 2)


def _balances(accounts: List[Dict[str, Any]], tx_all: List[Dict[str, Any]]) -> Dict[str, float]:
    balances = {a["id"]: float(a.get("initial_balance") or 0) for a in accounts}
    for tx in tx_all:
        if tx["account_id"] in balances:
            balances[tx["account_id"]] += float(tx.get("amount") or 0)
    return {k: _round(v) for k, v in balances.items()}


def overview(owner_id: str = "default", period: str = "", account_id: str = "") -> Dict[str, Any]:
    ensure_categories(owner_id)
    period = period or current_period()
    accounts = repo.list_accounts(owner_id)
    categories = repo.list_categories(owner_id)
    tx_all = repo.list_transactions(owner_id, {"limit": 100000})
    balances = _balances(accounts, tx_all)

    tx_month = [t for t in tx_all if str(t.get("date") or "")[:7] == period]
    if account_id:
        tx_month = [t for t in tx_month if t["account_id"] == account_id]
    tx_month.sort(key=lambda t: (str(t.get("date") or ""), str(t.get("created_at") or "")), reverse=True)

    income = sum(float(t["amount"]) for t in tx_month if float(t["amount"]) > 0)
    expenses = -sum(float(t["amount"]) for t in tx_month if float(t["amount"]) < 0)
    by_cat: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"category_id": "", "name": "Senza categoria", "color": "#a1a1aa", "kind": "expense", "amount": 0.0})
    for tx in tx_month:
        amt = float(tx["amount"])
        if amt < 0:
            cid = tx.get("category_id") or ""
            bucket = by_cat[cid]
            bucket["category_id"] = cid
            bucket["amount"] += -amt
    cat_map = {c["id"]: c for c in categories}
    for cid, bucket in by_cat.items():
        cat = cat_map.get(cid)
        if cat:
            bucket["name"] = cat["name"]
            bucket["color"] = cat.get("color") or "#71717a"
            bucket["kind"] = cat.get("kind") or "expense"
    by_category = sorted(by_cat.values(), key=lambda b: b["amount"], reverse=True)
    for b in by_category:
        b["amount"] = _round(b["amount"])

    spent: Dict[str, float] = defaultdict(float)
    for tx in tx_month:
        amt = float(tx.get("amount") or 0)
        if amt < 0:
            spent[tx.get("category_id") or ""] += -amt
    budgets = []
    for b in repo.list_budgets(owner_id, period):
        limit = float(b.get("amount_limit") or 0)
        if b.get("category_id"):
            used = _round(spent.get(b.get("category_id") or "", 0.0))
        else:
            used = _round(expenses)
        cat = cat_map.get(b.get("category_id") or "")
        budgets.append({
            **b, "category_name": cat["name"] if cat else "Tutte le categorie",
            "category_color": cat.get("color") if cat else "#10b981",
            "spent": used, "remaining": _round(limit - used),
            "pct": round((used / limit * 100), 1) if limit > 0 else 0,
        })
    budgets.sort(key=lambda b: b["pct"], reverse=True)

    # Trend ultimi 6 mesi (incl. periodo scelto).
    trend = []
    for i in range(5, -1, -1):
        p = _shift_period(period, -i)
        txs = [t for t in tx_all if str(t.get("date") or "")[:7] == p]
        if account_id:
            txs = [t for t in txs if t["account_id"] == account_id]
        inc = sum(float(t["amount"]) for t in txs if float(t["amount"]) > 0)
        exp = -sum(float(t["amount"]) for t in txs if float(t["amount"]) < 0)
        trend.append({"period": p, "income": _round(inc), "expenses": _round(exp), "net": _round(inc - exp)})

    holdings = repo.list_holdings(owner_id)
    for h in holdings:
        qty = float(h.get("quantity") or 0)
        avg = float(h.get("avg_price") or 0)
        cur = float(h.get("current_price") or 0)
        h["value"] = _round(qty * cur)
        h["cost"] = _round(qty * avg)
        h["pnl"] = _round(qty * (cur - avg))
        h["pnl_pct"] = round((cur - avg) / avg * 100, 1) if avg > 0 else 0
    total_invested = _round(sum(h["cost"] for h in holdings))
    total_value = _round(sum(h["value"] for h in holdings))

    # Transazioni del mese filtrate per conto per la tabella.
    return {
        "period": period,
        "accounts": [{**a, "balance": balances.get(a["id"], 0.0), "archived": bool(a.get("archived"))} for a in accounts],
        "categories": categories,
        "transactions": tx_month,
        "summary": {
            "income": _round(income), "expenses": _round(expenses), "net": _round(income - expenses),
            "count": len(tx_month), "balance_total": _round(sum(balances.values())),
        },
        "by_category": by_category,
        "budgets": budgets,
        "recurring": repo.list_recurring(owner_id),
        "holdings": holdings,
        "portfolio": {
            "invested": total_invested, "value": total_value,
            "pnl": _round(total_value - total_invested),
            "pnl_pct": round((total_value - total_invested) / total_invested * 100, 1) if total_invested > 0 else 0,
        },
        "trend": trend,
    }


def _parse_date(raw: str) -> Optional[str]:
    text = str(raw or "").strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return match.group(0)
    return None


def _parse_amount(raw: Any) -> Optional[float]:
    text = str(raw or "").strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text or text in ("-", ".", ","):
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return -value if negative else value


def _pick_column(headers: List[str], mapping: Dict[str, str], key: str, aliases: Tuple[str, ...]) -> Optional[str]:
    if key in mapping:
        explicit = str(mapping.get(key) or "").strip()
        if not explicit:
            return None
        for h in headers:
            if h.lower() == explicit.lower():
                return h
        return None
    for alias in aliases:
        for h in headers:
            if h.lower().strip() == alias:
                return h
    return None


def _advance_date(current: str, frequency: str, day_of_month: int) -> str:
    try:
        base = datetime.strptime(current, "%Y-%m-%d").date()
    except Exception:
        base = date.today()
    if frequency == "weekly":
        return (base + timedelta(days=7)).isoformat()
    if frequency == "yearly":
        try:
            return base.replace(year=base.year + 1).isoformat()
        except ValueError:
            return base.replace(year=base.year + 1, day=28).isoformat()
    year = base.year + (1 if base.month == 12 else 0)
    month = 1 if base.month == 12 else base.month + 1
    day = min(max(1, int(day_of_month or base.day)), calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def post_recurring(owner_id: str, rid: str) -> Dict[str, Any]:
    rec = repo.get_recurring(owner_id, rid)
    if not rec:
        raise ValueError("Ricorrente non trovata")
    tx_date = rec.get("next_date") or date.today().isoformat()
    tx = repo.insert_transaction(owner_id, {
        "account_id": rec["account_id"],
        "category_id": rec.get("category_id") or "",
        "amount": -abs(float(rec.get("amount") or 0)),
        "description": rec["name"],
        "merchant": rec["name"],
        "note": "Generata da ricorrente",
        "date": str(tx_date)[:10],
        "recurring_id": rid,
    })
    next_date = _advance_date(str(tx_date)[:10], rec.get("frequency") or "monthly", int(rec.get("day_of_month") or 1))
    updated = repo.update_recurring(owner_id, rid, {"next_date": next_date})
    return {"transaction": tx, "recurring": updated}


def _detect_delimiter(text: str) -> str:
    first_line = text.splitlines()[0] if text else ""
    counts = {d: first_line.count(d) for d in (";", ",", "\t")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def _detect_format(headers: List[str]) -> str:
    low = {h.strip().lower() for h in headers}
    if "started date" in low or {"type", "product", "description", "amount"} <= low:
        return "revolut"
    return "generic"


def _suggest_mapping(headers: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for key, aliases in (("date", DATE_ALIASES), ("amount", AMOUNT_ALIASES), ("description", DESC_ALIASES),
                         ("merchant", MERCHANT_ALIASES), ("debit", DEBIT_ALIASES), ("credit", CREDIT_ALIASES),
                         ("category", ("category", "categoria", "causale categoria")), ("status", STATUS_ALIASES)):
        col = _pick_column(headers, {}, key, aliases)
        if col:
            mapping[key] = col
    if _detect_format(headers) == "revolut":
        # Il file Revolut ha date ISO, Description e Amount con segno.
        for key, wanted in (("date", "Started Date"), ("description", "Description"),
                            ("merchant", "Description"), ("amount", "Amount"), ("status", "State")):
            col = next((h for h in headers if h.strip().lower() == wanted.lower()), "")
            if col:
                mapping[key] = col
        for key in ("debit", "credit"):
            mapping.pop(key, None)
    return mapping


def _statement_columns(headers: List[str], mapping: Dict[str, str]) -> Dict[str, str]:
    mapping = mapping or {}
    cols = {
        "date": _pick_column(headers, mapping, "date", DATE_ALIASES) or "",
        "amount": _pick_column(headers, mapping, "amount", AMOUNT_ALIASES) or "",
        "debit": _pick_column(headers, mapping, "debit", DEBIT_ALIASES) or "",
        "credit": _pick_column(headers, mapping, "credit", CREDIT_ALIASES) or "",
        "description": _pick_column(headers, mapping, "description", DESC_ALIASES) or "",
        "merchant": _pick_column(headers, mapping, "merchant", MERCHANT_ALIASES) or "",
        "category": _pick_column(headers, mapping, "category", ("category", "categoria", "causale categoria")) or "",
        "status": _pick_column(headers, mapping, "status", STATUS_ALIASES) or "",
    }
    if not cols["date"] or not (cols["amount"] or cols["debit"] or cols["credit"]):
        raise ValueError("Non trovo le colonne data e importo. Specifica la mappatura manualmente.")
    return cols


def _parse_statement(csv_text: str, mapping: Optional[Dict[str, str]], invert_amounts: bool) -> Dict[str, Any]:
    """Legge l'estratto conto in righe normalizzate (data, importo, descrizione)."""
    text = (csv_text or "").lstrip("\ufeff").strip()
    if not text:
        raise ValueError("CSV vuoto")
    delimiter = _detect_delimiter(text)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = [h.strip() for h in (reader.fieldnames or []) if h is not None]
    if not headers:
        raise ValueError("Intestazioni CSV non trovate")
    cols = _statement_columns(headers, mapping or {})
    entries: List[Dict[str, Any]] = []
    for index, raw in enumerate(reader):
        row = {((k or "").strip()): (v or "").strip() for k, v in raw.items() if k is not None}
        tx_date = _parse_date(row.get(cols["date"], ""))
        status = row.get(cols["status"], "").strip().lower() if cols["status"] else ""
        desc = row.get(cols["description"], "") if cols["description"] else ""
        merchant = row.get(cols["merchant"], "") if cols["merchant"] else ""
        cat_name = row.get(cols["category"], "") if cols["category"] else ""
        amount: Optional[float]
        if cols["amount"]:
            amount = _parse_amount(row.get(cols["amount"], ""))
        else:
            debit = _parse_amount(row.get(cols["debit"], "")) if cols["debit"] else None
            credit = _parse_amount(row.get(cols["credit"], "")) if cols["credit"] else None
            if debit is None and credit is None:
                amount = None
            else:
                amount = (-abs(debit) if debit is not None else 0.0) + (abs(credit) if credit is not None else 0.0)
        error = ""
        if status in SKIP_STATES:
            error = f"operazione {status}"
        elif tx_date is None or amount is None:
            error = "data o importo non validi"
        if amount is not None and invert_amounts:
            amount = -amount
        entries.append({
            "index": index, "date": tx_date or "", "amount": round(amount, 2) if amount is not None else None,
            "description": desc, "merchant": merchant, "category_name": cat_name, "error": error,
            "text": " ".join(x for x in (desc, merchant) if x).strip(),
        })
    return {"entries": entries, "headers": headers, "delimiter": delimiter, "columns": cols,
            "format": _detect_format(headers), "suggested_mapping": _suggest_mapping(headers)}


def _category_payload(cat: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not cat:
        return {"category_id": "", "category_name": "Da categorizzare", "category_color": "#a1a1aa"}
    return {"category_id": cat["id"], "category_name": cat["name"], "category_color": cat.get("color") or "#71717a"}


def _ai_categorize_merchants(items: List[Dict[str, Any]], categories: List[Dict[str, Any]]) -> Tuple[Dict[str, str], str]:
    """Chiede al LLM locale di assegnare una categoria a ogni descrizione univoca.

    I dati bancari restano sul server: il target viene forzato in locale.
    Ritorna (mappa chiave -> category_id, messaggio di errore/servizio).
    """
    if not items:
        return {}, ""
    try:
        import httpx
        import database
        import llm_providers
        from llama_manager import llama_manager

        settings = database.get_settings()
        target = llm_providers.resolve_active_llm_target(settings, llama_manager)
        privacy = llm_providers.enforce_local_only_target(
            target, settings, llama_manager, require_local_only=True
        )
        if privacy.get("blocked"):
            return {}, privacy.get("notice") or "Provider cloud bloccato: uso solo regole locali."
        target = privacy["target"]
        if target.get("is_local_llama") and not llama_manager.check_health():
            return {}, "Motore LLM locale non avviato: uso solo regole locali."
        if not target.get("configured") or not target.get("v1_url"):
            return {}, "Nessun modello LLM configurato: uso solo regole locali."

        cat_lines = "\n".join(
            f"- {c['id']} | {c['name']} | {c.get('kind') or 'expense'} | {c.get('keywords') or ''}"
            for c in categories
        )
        tx_lines = "\n".join(
            f"{it['key']} | {it['description'][:140]} | {it['amount']:+.2f} EUR" for it in items
        )
        system_prompt = (
            "Sei un contabile personale italiano. Assegni ogni movimento bancario alla categoria piu' adatta "
            "scegliendo SOLO tra gli id elencati. Considera segno e importo: gli importi positivi sono entrate, "
            "i negativi uscite. Se un movimento e' un giroconto tra conti propri o non sei sicuro, lascialo vuoto. "
            "Rispondi SOLO con JSON valido nel formato {\"assignments\": {\"m0\": \"category_id\", ...}}."
        )
        user_prompt = (
            f"CATEGORIE:\n{cat_lines}\n\nMOVIMENTI (chiave | descrizione | importo):\n{tx_lines}\n\n"
            "Restituisci solo il JSON con le assegnazioni; ometti le chiavi incerte."
        )
        payload: Dict[str, Any] = {
            "model": target["model_id"],
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_prompt}],
            "temperature": 0,
            "max_tokens": min(2000, 160 + len(items) * 24),
            "stream": False,
        }
        if target.get("is_local_llama") or target.get("provider") == "strata":
            payload["chat_template_kwargs"] = {"preserve_thinking": False}
        resp = httpx.post(f"{target['v1_url']}/chat/completions", json=payload,
                          headers=target.get("headers") or {}, timeout=75.0)
        if resp.status_code != 200:
            return {}, f"LLM non disponibile (HTTP {resp.status_code}): uso solo regole locali."
        data = resp.json()
        raw = str(data.get("choices", [{}])[0].get("message", {}).get("content") or "")
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return {}, "Risposta LLM non valida: uso solo regole locali."
        parsed = json.loads(raw[start:end + 1])
        assignments = parsed.get("assignments") if isinstance(parsed, dict) else {}
        if not isinstance(assignments, dict):
            return {}, "Formato risposta LLM inatteso: uso solo regole locali."
        by_id = {c["id"]: c["id"] for c in categories}
        by_name = {str(c["name"]).strip().lower(): c["id"] for c in categories}
        wanted = {it["key"] for it in items}
        result: Dict[str, str] = {}
        for key, value in assignments.items():
            if key not in wanted or not isinstance(value, str):
                continue
            val = value.strip()
            cid = by_id.get(val) or by_name.get(val.lower())
            if cid:
                result[key] = cid
        return result, ""
    except Exception as exc:  # rete/modello/JSON: si continua con le regole
        return {}, f"AI non raggiungibile ({type(exc).__name__}): uso solo regole locali."


def analyze_statement(owner_id: str, csv_text: str, mapping: Optional[Dict[str, str]] = None,
                      invert_amounts: bool = False, use_ai: bool = True,
                      max_rows: int = 500) -> Dict[str, Any]:
    """Analizza l'estratto conto: regole a parole chiave + AI locale per i casi incerti.

    Non scrive nulla sul database: restituisce le righe con la categoria proposta.
    """
    ensure_categories(owner_id)
    parsed = _parse_statement(csv_text, mapping, invert_amounts)
    categories = repo.list_categories(owner_id)
    cat_by_name = {str(c["name"]).strip().lower(): c for c in categories}
    cat_by_id = {c["id"]: c for c in categories}

    rows: List[Dict[str, Any]] = []
    pending: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    unique: Dict[str, Dict[str, Any]] = {}
    for entry in parsed["entries"][:max_rows]:
        if entry["error"]:
            rows.append({**entry, **_category_payload(None), "source": "", "confidence": ""})
            continue
        cat: Optional[Dict[str, Any]] = None
        source = ""
        confidence = ""
        if entry["category_name"]:
            cat = cat_by_name.get(entry["category_name"].strip().lower())
            if cat:
                source, confidence = "import", "alta"
        if cat is None:
            cid, src = categorize_description(entry["text"], entry["amount"], categories)
            if cid:
                cat = cat_by_id.get(cid)
                source, confidence = src, "alta"
        row = {**entry, **_category_payload(cat), "source": source, "confidence": confidence}
        rows.append(row)
        if cat is None and use_ai and entry["text"]:
            label = entry["text"].lower()[:160]
            key = f"m{len(unique)}"
            if label not in unique:
                unique[label] = {"key": key, "category": "", "representative": entry["index"]}
                pending.append((entry, unique[label]))
            # Le righe condivideranno la stessa proposta dopo la chiamata AI.
            row["_ai_label"] = label

    ai_error = ""
    ai_used = False
    if use_ai and pending:
        ai_items = [{"key": info["key"], "description": lab, "amount": pending[i][0]["amount"]}
                    for i, (lab, info) in enumerate(unique.items())]
        ai_map, ai_error = _ai_categorize_merchants(ai_items, categories)
        ai_used = bool(ai_map)
        by_label: Dict[str, str] = {}
        for label, info in unique.items():
            cid = ai_map.get(info["key"], "")
            if cid and cid in cat_by_id:
                by_label[label] = cid
        for row in rows:
            label = row.pop("_ai_label", None)
            if label and label in by_label and not row["category_id"]:
                cat = cat_by_id[by_label[label]]
                row.update(_category_payload(cat))
                row["source"], row["confidence"] = "ai", "media"
    else:
        for row in rows:
            row.pop("_ai_label", None)

    total_rows = len(parsed["entries"])
    analyzed = [r for r in rows if not r.get("error")]
    summary = {
        "total_rows": total_rows, "analyzed": len(analyzed),
        "categorized": sum(1 for r in analyzed if r.get("category_id")),
        "uncategorized": sum(1 for r in analyzed if not r.get("category_id")),
        "by_rule": sum(1 for r in analyzed if r.get("source") == "rule"),
        "by_ai": sum(1 for r in analyzed if r.get("source") == "ai"),
        "by_import": sum(1 for r in analyzed if r.get("source") == "import"),
    }
    return {
        "format": parsed["format"], "delimiter": parsed["delimiter"], "headers": parsed["headers"],
        "mapping": parsed["columns"], "suggested_mapping": parsed["suggested_mapping"],
        "rows": rows, "total_rows": total_rows, "truncated": total_rows > max_rows,
        "ai_used": ai_used, "ai_error": ai_error, "summary": summary,
    }


def import_csv(owner_id: str, account_id: str, csv_text: str, mapping: Optional[Dict[str, str]] = None,
               invert_amounts: bool = False, assignments: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    ensure_categories(owner_id)
    mapping = mapping or {}
    assignments = {str(k): str(v) for k, v in (assignments or {}).items() if v}
    if not repo.get_account(owner_id, account_id):
        raise ValueError("Conto non trovato")
    parsed = _parse_statement(csv_text, mapping, invert_amounts)
    categories = repo.list_categories(owner_id)
    cats_by_name = {str(c["name"]).strip().lower(): c for c in categories}
    cats_by_id = {c["id"]: c for c in categories}

    imported = 0
    skipped = 0
    categorized = 0
    errors: List[str] = []
    for entry in parsed["entries"]:
        idx = entry["index"]
        if entry["error"]:
            skipped += 1
            if len(errors) < 8:
                errors.append(f"Riga {idx + 2}: {entry['error']}")
            continue
        tx_date, amount = entry["date"], float(entry["amount"])
        desc, merchant = entry["description"], entry["merchant"]
        cat_id, source, locked = "", "", False
        assigned = assignments.get(str(idx), "")
        if assigned and assigned in cats_by_id:
            cat_id, source, locked = assigned, "manual", True
        elif entry["category_name"]:
            key = entry["category_name"].strip().lower()
            cat = cats_by_name.get(key)
            if not cat:
                cat = repo.insert_category(owner_id, {
                    "name": entry["category_name"].strip(), "kind": "income" if amount > 0 else "expense",
                })
                cats_by_name[key] = cat
                cats_by_id[cat["id"]] = cat
            cat_id, source = cat["id"], "import"
        if not cat_id:
            cid, src = categorize_description(entry["text"], amount, categories)
            if cid:
                cat_id, source = cid, src
        if cat_id:
            categorized += 1
        signature = f"{account_id}|{tx_date}|{amount:.2f}|{desc}|{merchant}"
        digest = hashlib.sha1(signature.encode("utf-8")).hexdigest()
        tx = repo.insert_transaction(owner_id, {
            "account_id": account_id, "category_id": cat_id, "amount": round(amount, 2),
            "description": desc, "merchant": merchant, "date": tx_date,
            "category_locked": locked, "category_source": source,
        }, import_hash=digest)
        if tx is None:
            skipped += 1
        else:
            imported += 1
    return {"imported": imported, "skipped": skipped, "categorized": categorized,
            "uncategorized": imported - categorized, "errors": errors,
            "total_rows": imported + skipped, "format": parsed["format"]}


def parse_csv_preview(csv_text: str, max_rows: int = 5) -> Dict[str, Any]:
    text = (csv_text or "").lstrip("\ufeff").strip()
    if not text:
        return {"headers": [], "rows": [], "delimiter": ",", "suggested_mapping": {}, "format": "generic"}
    delimiter = _detect_delimiter(text)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    all_rows = list(reader)
    headers = [h.strip() for h in (all_rows[0] if all_rows else [])]
    rows = all_rows[1:max_rows + 1]
    return {
        "headers": headers, "rows": rows, "delimiter": delimiter,
        "suggested_mapping": _suggest_mapping(headers), "format": _detect_format(headers),
    }
