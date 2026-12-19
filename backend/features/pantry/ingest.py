"""Estrazione articoli dispensa da comando vocale/testo o da foto (modello visione).

NON scrive mai sul database: restituisce solo bozze da confermare nella UI.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from database import get_settings
from llama_manager import llama_manager
import llm_providers

CATEGORIES = [
    "Freschi", "Dispensa", "Frutta e verdura", "Carne e pesce", "Latticini",
    "Surgelati", "Bevande", "Snack", "Pulizia casa", "Igiene persona", "Altro",
]
UNITS = ["pz", "g", "kg", "ml", "L", "cl", "conf", "bustine", "bottiglie", "vasetti"]

_SYSTEM = (
    "Sei un assistente che registra la dispensa di casa. Ricevi la descrizione di prodotti "
    "(da foto di dispensa/frigo, da uno scontrino o da un comando vocale) e devi elencare gli "
    "articoli acquistati o presenti.\n"
    "Rispondi SOLO con un oggetto JSON valido, senza commenti né markdown, in questa forma:\n"
    '{"items":[{"name":"Latte intero","quantity":1,"unit":"L","category":"Latticini","expires_on":"2026-12-20"}]}\n'
    "Regole:\n"
    "- name: nome generico in italiano, breve (max 60 caratteri), senza marche se possibile.\n"
    "- quantity: numero (default 1). Se la confezione indica un peso/volume (es. 500 g, 1,5 L) usa unit e quantity coerenti.\n"
    "- unit: uno tra pz, g, kg, ml, L, conf, bustine, bottiglie, vasetti.\n"
    f"- category: una tra {', '.join(CATEGORIES)}. Se incerto usa \"Altro\".\n"
    "- expires_on: SOLO se una scadenza è chiaramente leggibile, formato YYYY-MM-DD; altrimenti stringa vuota \"\".\n"
    "- Da uno scontrino elenca solo i prodotti acquistati (ignora totali, sconti, IVA, metodi di pagamento).\n"
    "- Se non riconosci alcun prodotto alimentare o di casa, restituisci {\"items\":[]}.\n"
    "- Non inventare prodotti non visibili/specificati."
)

_TEXT_SYSTEM = (
    "Sei un assistente che registra la dispensa di casa. L'utente ti parla (detto da voce) e tu "
    "estrai SOLO gli articoli da aggiungere in dispensa, con quantità se dette.\n"
    "Rispondi SOLO con JSON valido: "
    '{"items":[{"name":"Pasta","quantity":2,"unit":"conf","category":"Dispensa","expires_on":""}]}\n'
    "Se l'utente non sta aggiungendo nulla (domande, rimozioni, saluti) restituisci {\"items\":[]}.\n"
    f"- unit: uno tra {', '.join(UNITS)}.\n"
    f"- category: una tra {', '.join(CATEGORIES)}.\n"
    "- expires_on: YYYY-MM-DD solo se detta esplicitamente, altrimenti \"\"."
)


def _extract_json(text: str) -> Any:
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*```$", "", t)
    for candidate in (t,):
        try:
            return json.loads(candidate)
        except Exception:
            pass
    m = re.search(r"\{.*\}", t, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    m = re.search(r"\[.*\]", t, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return None


def _parse_date(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    s = s.replace("/", "-").replace(".", "-")
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    m = re.match(r"^(\d{1,2})-(\d{1,2})-(\d{4})$", s)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    return ""


def _normalize_unit(raw: Any) -> str:
    s = str(raw or "").strip().lower().replace("litri", "l").replace("litro", "l")
    s = s.replace("chili", "kg").replace("grammi", "g").replace("millilitri", "ml")
    if s in ("l", "lt", "litro", "litri"):
        return "L"
    if s in ("g", "gr", "grammi", "grammo"):
        return "g"
    if s in ("kg", "kilogrammi", "kilogrammo"):
        return "kg"
    if s in ("ml",):
        return "ml"
    if s in ("cl",):
        return "cl"
    if s in ("conf", "confezione", "confezioni", "pacco", "pacchi", "scatola", "scatole", "box"):
        return "conf"
    if s in ("pz", "pezzo", "pezzi", "unita", "unità", "un", "x"):
        return "pz"
    if s in ("busta", "buste", "bustina", "bustine", "sacchetto", "sacchetti"):
        return "bustine"
    if s in ("bottiglia", "bottiglie"):
        return "bottiglie"
    if s in ("vasetto", "vasetti", "barattolo", "barattoli"):
        return "vasetti"
    if s in UNITS:
        return s
    return "pz"


def _normalize_category(raw: Any) -> str:
    s = str(raw or "").strip()
    low = s.lower()
    if low == "latticini":
        return "Latticini"
    if low in ("frigo", "frigorifero", "freschi"):
        return "Freschi"
    if low in ("dispensa", "secca", "pasta", "riso", "pane", "cereali", "pane e cereali"):
        return "Dispensa"
    if low in ("freezer", "surgelati"):
        return "Surgelati"
    if low in ("frutta", "verdura", "frutta e verdura", "ortaggi", "verdure"):
        return "Frutta e verdura"
    if low in ("carne", "pesce", "carne e pesce"):
        return "Carne e pesce"
    if low in ("bevande", "acqua", "bibite"):
        return "Bevande"
    if low in ("snack", "sfizi"):
        return "Snack"
    if low in ("igiene", "igiene persona", "bagno", "cura persona"):
        return "Igiene persona"
    if low in ("casa", "pulizia", "pulizia casa", "detergenti"):
        return "Pulizia casa"
    for c in CATEGORIES:
        if c.lower() == low:
            return c
    return "Altro"


def _normalize_items(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, dict):
        raw_list = raw.get("items")
        if not isinstance(raw_list, list):
            raw_list = []
    elif isinstance(raw, list):
        raw_list = raw
    else:
        raw_list = []
    out: List[Dict[str, Any]] = []
    seen = set()
    for it in raw_list[:40]:
        if not isinstance(it, dict):
            continue
        name = re.sub(r"\s+", " ", str(it.get("name") or "")).strip()[:120]
        if not name:
            continue
        qty_raw = it.get("quantity")
        try:
            qty = float(str(qty_raw).replace(",", ".")) if qty_raw not in (None, "") else 1.0
        except (TypeError, ValueError):
            qty = 1.0
        if qty <= 0:
            qty = 1.0
        unit = _normalize_unit(it.get("unit"))
        category = _normalize_category(it.get("category"))
        expires_on = _parse_date(it.get("expires_on"))
        key = (name.lower(), unit, expires_on)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "name": name,
            "quantity": round(qty, 3),
            "unit": unit,
            "category": category,
            "expires_on": expires_on,
        })
    return out


def _call_llm(target: Dict[str, Any], messages: List[Dict[str, Any]], max_tokens: int = 1500, timeout: float = 120.0) -> str:
    url = f"{str(target.get('v1_url') or '').rstrip('/')}/chat/completions"
    if not target.get("v1_url"):
        raise RuntimeError("Nessun modello LLM configurato per l'analisi.")
    payload = {
        "model": target.get("model_id"),
        "messages": messages,
        "stream": False,
        "temperature": 0.2,
        "max_tokens": max_tokens,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.post(url, json=payload, headers=target.get("headers") or {})
    except httpx.HTTPError as exc:
        raise RuntimeError(
            "Motore LLM non raggiungibile per l'analisi della dispensa. "
            "Avvia il modello locale o verifica il provider in Impostazioni."
        ) from exc
    if r.status_code != 200:
        raise RuntimeError(f"LLM HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("Risposta LLM vuota")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
    return str(content or "")


def _active_target() -> Dict[str, Any]:
    settings = get_settings()
    return llm_providers.resolve_active_llm_target(settings, llama_manager)


def extract_items_from_text(text: str) -> List[Dict[str, Any]]:
    """Estrae articoli da un comando vocale/testo (detto dall'utente)."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Testo vuoto")
    target = _active_target()
    messages = [
        {"role": "system", "content": _TEXT_SYSTEM},
        {"role": "user", "content": f'Comando dell\'utente: "{text}"'},
    ]
    raw = _call_llm(target, messages, max_tokens=800, timeout=90.0)
    parsed = _extract_json(raw)
    if parsed is None:
        raise ValueError("Il modello non ha restituito un elenco di articoli valido.")
    return _normalize_items(parsed)


def _describe_with_fallback(image_data_url: str, prompt: str) -> str:
    """Fallback senza visione nativa: sidecar Qwen3-VL oppure OCR."""
    import pc_agent
    from server_core import _save_data_url_upload
    import vision_sidecar

    rel_path = _save_data_url_upload(image_data_url, "pantry_scan.jpg")
    if rel_path:
        try:
            if vision_sidecar.is_vision_sidecar_available():
                desc = vision_sidecar.describe_image_sync(rel_path, prompt)
                if desc:
                    return desc
        except Exception:
            pass
        try:
            ocr = pc_agent.extract_image_ocr_sync(rel_path)
            if ocr:
                return ocr
        except Exception:
            pass
    raise RuntimeError(
        "Il modello attivo non supporta le immagini e il modello visivo di fallback non è disponibile."
    )


def extract_items_from_photo(image_data_url: str, hint: str = "") -> List[Dict[str, Any]]:
    """Estrae articoli da una foto (data URL base64). Non scrive nulla sul DB."""
    if not re.match(r"^data:image/[a-zA-Z0-9.+-]+;base64,", (image_data_url or "").strip()):
        raise ValueError("Immagine non valida (serve un data URL base64).")
    target = _active_target()
    user_text = "Elenca gli articoli visibili in questa foto per la dispensa di casa."
    if hint:
        user_text += f"\nNota dell'utente: {hint.strip()[:300]}"
    raw = ""
    if target.get("supports_vision"):
        try:
            raw = _call_llm(target, [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ]},
            ])
        except Exception:
            raw = ""
    if not raw:
        # fallback: descrizione/OCR con sidecar e poi estrazione testo
        desc = _describe_with_fallback(image_data_url, user_text + "\nDescrivi e elenca i prodotti con quantità leggibili.")
        parsed = _extract_json(desc)
        if parsed is not None:
            return _normalize_items(parsed)
        return extract_items_from_text(desc[:6000])
    parsed = _extract_json(raw)
    if parsed is None:
        raise ValueError("Il modello non ha restituito un elenco di articoli valido.")
    return _normalize_items(parsed)


def annotate_existing(items: List[Dict[str, Any]], owner_id: str) -> List[Dict[str, Any]]:
    """Aggiunge info di corrispondenza con articoli già in dispensa (per l'anteprima UI)."""
    from . import repository as repo
    out = []
    for it in items:
        existing = repo.find_item_by_name(it["name"], owner_id)
        row = dict(it)
        row["existing"] = bool(existing)
        row["existing_quantity"] = float(existing.get("quantity") or 0) if existing else 0.0
        row["existing_unit"] = str(existing.get("unit") or "") if existing else ""
        out.append(row)
    return out
