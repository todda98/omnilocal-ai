"""Safety gate locale per le azioni desktop di ``computer_control``.

Implementazione originale ispirata al concetto di "safety gate" a strati:
prima regole hard (deny), poi regole che richiedono conferma esplicita
dell'utente, poi un'euristica di rischio offline (nessun modello esterno).
Il gate non esegue nulla: decide solo ``allow`` / ``confirm`` / ``deny``.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SUPPORTED_ACTIONS = {
    "launch",
    "click",
    "double_click",
    "triple_click",
    "right_click",
    "move",
    "drag",
    "draw",
    "draw_many",
    "paint",
    "type",
    "key",
    "scroll",
    "wait",
    "done",
}

DEFAULT_LAUNCH_ALLOWLIST = {"paint", "notepad", "calc", "explorer"}


@dataclass
class GateDecision:
    decision: str  # allow | confirm | deny
    rule: str
    reason: str

    def to_dict(self) -> Dict[str, str]:
        return asdict(self)


_DENY_KEY_COMBOS: List[Tuple[str, frozenset]] = [
    (frozenset({"win", "r"}), "apre la finestra Esegui di Windows (win+r)"),
]

_CONFIRM_KEY_COMBOS: List[Tuple[str, frozenset]] = [
    (frozenset({"alt", "f4"}), "chiude la finestra attiva"),
    (frozenset({"ctrl", "w"}), "chiude la scheda o il documento attivo"),
    (frozenset({"ctrl", "shift", "w"}), "chiude la finestra attiva"),
    (frozenset({"ctrl", "f4"}), "chiude la scheda o il documento attivo"),
    (frozenset({"shift", "delete"}), "cancella in modo definitivo l'elemento selezionato"),
    (frozenset({"ctrl", "shift", "delete"}), "cancella in modo definitivo l'elemento selezionato"),
    (frozenset({"ctrl", "enter"}), "scorciatoia di invio: potrebbe inviare un messaggio o un modulo"),
    (frozenset({"ctrl", "shift", "enter"}), "scorciatoia di invio: potrebbe inviare un messaggio o un modulo"),
    (frozenset({"alt", "s"}), "scorciatoia di invio: potrebbe inviare un messaggio o un modulo"),
    (frozenset({"win", "l"}), "blocca la sessione di Windows"),
]

_KEY_ALIASES = {
    "control": "ctrl",
    "ctl": "ctrl",
    "esc": "escape",
    "return": "enter",
    "invio": "enter",
    "canc": "delete",
    "cancella": "delete",
    "del": "delete",
    "back": "backspace",
    "spazio": "space",
    "barra spaziatrice": "space",
    "freccia su": "up",
    "freccia giu": "down",
    "freccia giù": "down",
    "freccia sinistra": "left",
    "freccia destra": "right",
    "piu": "plus",
    "più": "plus",
    "meno": "minus",
}

_CREDENTIAL_RE = re.compile(
    r"(?i)\b(password|passcode|passwd|parola\s+d['’]ordine|pin|cvv|cvc|iban|"
    r"seed\s+phrase|recovery\s+phrase|credit\s+card|carta\s+di\s+credito|"
    r"bonifico|wire\s+transfer|codice\s+di\s+sicurezza)\b"
)
_CARD_LIKE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")

_RISKY_TARGET_RE = re.compile(
    r"(?i)\b(delete|remove|erase|elimina|cancella|rimuovi|send|invia|spedisci|"
    r"submit|pay|paga|acquista|buy|purchase|checkout|ordina|conferma|confirm|"
    r"accetta|accept|autorizza|authorize|bonifico|trasferisci|transfer|"
    r"publish|pubblica|condividi|share|logout|log\s+out|sign\s+out|esci|"
    r"disconnetti|disinstalla|uninstall|formatta|format|ripristina|reset)\b"
)


def normalize_keys(raw: Any) -> List[str]:
    """Normalizza tasti o combinazioni (stringa, lista, ``ctrl+s``, ``win up``)."""
    tokens: List[str] = []
    if isinstance(raw, str):
        txt = raw.strip().strip("\"'")
        if not txt:
            return []
        if "+" in txt:
            raw_tokens = [t for t in txt.split("+") if t.strip()]
        else:
            raw_tokens = [t for t in re.split(r"\s+", txt) if t.strip()]
    elif isinstance(raw, (list, tuple)):
        raw_tokens = []
        for item in raw:
            if isinstance(item, str) and "+" in item:
                raw_tokens.extend(t for t in item.split("+") if t.strip())
            else:
                raw_tokens.append(str(item))
    else:
        return []
    for tok in raw_tokens:
        key = str(tok).strip().lower()
        if not key:
            continue
        key = _KEY_ALIASES.get(key, key)
        tokens.append(key)
    return tokens


def _match_combo(keys: Sequence[str], combo: frozenset) -> bool:
    return frozenset(keys) == combo


def risky_target_near(
    action: Dict[str, Any],
    targets: Optional[Iterable[Sequence[Any]]],
    *,
    sx: float = 1.0,
    sy: float = 1.0,
    tolerance: float = 65.0,
) -> Optional[str]:
    """Restituisce il nome del controllo rischioso più vicino al click, se c'è."""
    if not targets:
        return None
    name = str(action.get("action") or "").strip().lower()
    if name not in ("click", "double_click", "triple_click", "right_click"):
        return None
    try:
        ax = float(action.get("x")) * float(sx)
        ay = float(action.get("y")) * float(sy)
    except Exception:
        return None
    best_name: Optional[str] = None
    best_dist = float("inf")
    for item in targets:
        try:
            label = str(item[0] or "").strip()
            tx = float(item[1])
            ty = float(item[2])
        except Exception:
            continue
        if not label or not _RISKY_TARGET_RE.search(label):
            continue
        dist = ((tx - ax) ** 2 + (ty - ay) ** 2) ** 0.5
        if dist <= tolerance and dist < best_dist:
            best_dist = dist
            best_name = label
    return best_name


def _looks_like_credentials(text: str) -> bool:
    if _CREDENTIAL_RE.search(text):
        return True
    if _CARD_LIKE_RE.search(text):
        return True
    return False


def evaluate_action(
    action: Any,
    *,
    window_title: str = "",
    targets: Optional[Iterable[Sequence[Any]]] = None,
    sx: float = 1.0,
    sy: float = 1.0,
    launch_allowlist: Optional[Iterable[str]] = None,
) -> GateDecision:
    """Valuta una singola azione prima dell'esecuzione."""
    if not isinstance(action, dict):
        return GateDecision("deny", "invalid_action", "azione non valida (non è un oggetto)")
    name = str(action.get("action") or "").strip().lower()
    if not name:
        return GateDecision("deny", "missing_action", "azione senza campo 'action'")
    if name not in SUPPORTED_ACTIONS:
        return GateDecision("deny", "unknown_action", f"azione non supportata: {name}")

    if name == "launch":
        allow = {str(a).strip().lower() for a in (launch_allowlist or DEFAULT_LAUNCH_ALLOWLIST)}
        app = str(action.get("app") or "").strip().lower()
        if app not in allow:
            return GateDecision(
                "deny",
                "launch_not_allowed",
                f"app non in allowlist: {app or '(vuota)'}",
            )
        return GateDecision("allow", "launch_allowlisted", f"avvio app consentita: {app}")

    if name == "key":
        raw = action.get("keys") if action.get("keys") is not None else action.get("key")
        keys = normalize_keys(raw)
        if not keys:
            return GateDecision("deny", "empty_key", "combinazione di tasti vuota")
        for combo, why in _DENY_KEY_COMBOS:
            if _match_combo(keys, combo):
                return GateDecision("deny", "blocked_key_combo", f"combinazione bloccata: {why}")
        for combo, why in _CONFIRM_KEY_COMBOS:
            if _match_combo(keys, combo):
                return GateDecision("confirm", "risky_key_combo", f"conferma richiesta: {why}")
        return GateDecision("allow", "key_ok", "tasti consentiti")

    if name == "type":
        text = str(action.get("text") or "")
        if "\n" in text or "\r" in text:
            return GateDecision(
                "confirm",
                "type_with_newline",
                "il testo contiene un invio: potrebbe inviare un messaggio o confermare un modulo",
            )
        if _looks_like_credentials(text):
            return GateDecision(
                "confirm",
                "type_credentials",
                "il testo sembra contenere credenziali o dati di pagamento",
            )
        return GateDecision("allow", "type_ok", "digitazione consentita")

    if name in ("click", "double_click", "triple_click", "right_click"):
        risky = risky_target_near(action, targets, sx=sx, sy=sy)
        if risky:
            return GateDecision(
                "confirm",
                "risky_target",
                f"il click sembra cadere su un controllo rischioso: '{risky}'",
            )
        return GateDecision("allow", "click_ok", "click consentito")

    # move/scroll/drag/draw/draw_many/paint/wait/done: nessuna regola di rischio
    # specifica (non possono inviare, pagare o cancellare da soli).
    return GateDecision("allow", "safe_action", "azione consentita")
