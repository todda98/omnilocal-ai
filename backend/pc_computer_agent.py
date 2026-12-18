"""
OmniLocal AI - Autonomous computer-use loop (Windows).

Cattura lo schermo in autonomia, chiede al modello visione attivo (Qwen4/Strata
oppure llama.cpp locale) la prossima azione e la esegue con mouse/tastiera reali.

Sicurezza:
  - il tool e' in ALWAYS_APPROVAL_TOOLS: parte solo dopo approvazione esplicita;
  - STOP: crea il file scratch/computer_agent/STOP oppure tieni premuto Ctrl+Alt+Q;
  - nessun comando shell arbitrario: `launch` accetta solo app in allowlist.
"""
import base64
import io
import json
import math
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from PIL import Image, ImageGrab

import pc_action_gate

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
SCRATCH_DIR = PROJECT_ROOT / "scratch" / "computer_agent"
STOP_FILE = SCRATCH_DIR / "STOP"
ACTIVE_RUN_FILE = SCRATCH_DIR / "ACTIVE_RUN.json"

IS_WINDOWS = platform.system() == "Windows"


def _enable_dpi_awareness() -> None:
    """Rende il processo DPI-aware: SetCursorPos/mouse_event e i rect delle
    finestre usano i pixel fisici (es. 1920x1080), coerenti con gli screenshot.
    Senza questo, su schermi con scaling (es. 125%) i click finiscono spostati."""
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_enable_dpi_awareness()

# Input mouse tramite SendInput (movimenti assoluti): indispensabile per il
# nuovo Paint WinUI, che ignora i trascinamenti fatti con SetCursorPos/mouse_event.
_MEF_MOVE = 0x0001
_MEF_LEFTDOWN = 0x0002
_MEF_LEFTUP = 0x0004
_MEF_RIGHTDOWN = 0x0008
_MEF_RIGHTUP = 0x0010
_MEF_MIDDLEDOWN = 0x0020
_MEF_MIDDLEUP = 0x0040
_MEF_WHEEL = 0x0800
_MEF_ABSOLUTE = 0x8000
_HAS_SENDINPUT = False
try:
    import ctypes as _ctypes
    from ctypes import wintypes as _wintypes

    class _MOUSEINPUT(_ctypes.Structure):
        _fields_ = [
            ("dx", _wintypes.LONG),
            ("dy", _wintypes.LONG),
            ("mouseData", _wintypes.DWORD),
            ("dwFlags", _wintypes.DWORD),
            ("time", _wintypes.DWORD),
            ("dwExtraInfo", _ctypes.c_size_t),
        ]

    class _INPUTUNION(_ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT)]

    class _INPUT(_ctypes.Structure):
        _fields_ = [("type", _wintypes.DWORD), ("u", _INPUTUNION)]

    _HAS_SENDINPUT = True
except Exception:
    pass


def _send_mouse(flags: int, x: Optional[int] = None, y: Optional[int] = None, data: int = 0) -> bool:
    """Invia un evento mouse via SendInput. Se x,y sono dati usa il movimento
    assoluto in pixel fisici dello schermo."""
    if not IS_WINDOWS or not _HAS_SENDINPUT:
        return False
    try:
        if x is not None and y is not None:
            sw = int(_ctypes.windll.user32.GetSystemMetrics(0)) or 1
            sh = int(_ctypes.windll.user32.GetSystemMetrics(1)) or 1
            flags |= _MEF_MOVE | _MEF_ABSOLUTE
            ax = int(round(max(0, min(sw - 1, x)) * 65535 / max(1, sw - 1)))
            ay = int(round(max(0, min(sh - 1, y)) * 65535 / max(1, sh - 1)))
        else:
            ax = ay = 0
        inp = _INPUT()
        inp.type = 0  # INPUT_MOUSE
        inp.u.mi = _MOUSEINPUT(ax, ay, data & 0xFFFFFFFF, flags, 0, 0)
        sent = _ctypes.windll.user32.SendInput(1, _ctypes.byref(inp), _ctypes.sizeof(_INPUT))
        return bool(sent)
    except Exception:
        return False


DEFAULT_MAX_STEPS = 30
HARD_MAX_STEPS = 80
DEFAULT_MAX_SECONDS = 240
HARD_MAX_SECONDS = 600
MAX_MODEL_IMAGE_SIDE = 1024
MAX_ACTIONS_PER_BATCH = 12
MAX_TYPE_CHARS = 3000

# Ispirato a OpenSkydive / Skydive: output compatto, attesa che la UI si
# stabilizzi, macro deterministiche senza VLM e guardia anti-loop immediata.
MODEL_MAX_TOKENS = 1024
UI_SETTLE_TIMEOUT_SEC = 0.45
UI_SETTLE_POLL_SEC = 0.07
COMPACT_DSL_ENABLED = True
# Esegue le righe del DSL compatto appena sono complete, mentre il modello sta
# ancora generando (stessa idea dello streaming dei comandi). Se il modello
# risponde in JSON, il comportamento resta quello classico (attesa + batch).
COMPACT_STREAM_EXEC_ENABLED = True

# Un solo loop computer_control alla volta: evita che l'agente ne lanci due in
# parallelo (causa tipica di click ripetuti e loop seemingemente infiniti).
_TASK_LOCK = threading.Lock()
_STOP_EVENT = threading.Event()
_ACTIVE_RUN_LOCK = threading.Lock()
_ACTIVE_RUN: Optional[Dict[str, Any]] = None
_ESC_STATE = {"was_down": False, "last_press": 0.0, "count": 0}
_UIA_CACHE = {"title": None, "hints": []}

LAUNCH_APPS: Dict[str, List[str]] = {
    "paint": ["mspaint.exe"],
    "mspaint": ["mspaint.exe"],
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
}

_VK: Dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "windows": 0x5B,
    "cmd": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "back": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "capslock": 0x14,
    "printscreen": 0x2C,
    "prtsc": 0x2C,
    "minus": 0xBD,
    "plus": 0xBB,
    "comma": 0xBC,
    "period": 0xBE,
}
for _i in range(1, 13):
    _VK[f"f{_i}"] = 0x6F + _i


def _is_stop_requested() -> bool:
    if _STOP_EVENT.is_set():
        return True
    try:
        if STOP_FILE.exists():
            return True
    except Exception:
        pass
    try:
        import win32api
        import win32con

        ctrl = win32api.GetAsyncKeyState(win32con.VK_CONTROL) & 0x8000
        alt = win32api.GetAsyncKeyState(win32con.VK_MENU) & 0x8000
        q = win32api.GetAsyncKeyState(0x51) & 0x8000  # Q
        if ctrl and alt and q:
            return True
        # Doppio Esc ravvicinato (come Skydive): interruzione rapida.
        now = time.time()
        esc_down = bool(win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000)
        if esc_down and not _ESC_STATE["was_down"]:
            if now - float(_ESC_STATE["last_press"] or 0.0) <= 0.9:
                _ESC_STATE["count"] = int(_ESC_STATE["count"]) + 1
            else:
                _ESC_STATE["count"] = 1
            _ESC_STATE["last_press"] = now
            if int(_ESC_STATE["count"]) >= 2:
                _ESC_STATE["count"] = 0
                return True
        _ESC_STATE["was_down"] = esc_down
    except Exception:
        pass
    return False


def request_stop() -> None:
    """Ferma immediatamente il task computer_control attivo (thread-safe).
    Imposta sia un evento in memoria sia il file STOP per compatibilita'."""
    _STOP_EVENT.set()
    try:
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        STOP_FILE.write_text("STOP richiesto dall'utente\n", encoding="utf-8")
    except Exception:
        pass


def is_task_running() -> bool:
    return _TASK_LOCK.locked()


def get_active_run_info() -> Optional[Dict[str, Any]]:
    if not _TASK_LOCK.locked():
        return None
    with _ACTIVE_RUN_LOCK:
        return dict(_ACTIVE_RUN) if _ACTIVE_RUN else None


def _write_active_run_file() -> None:
    """Specchia lo stato attivo su ACTIVE_RUN.json per il widget desktop."""
    try:
        with _ACTIVE_RUN_LOCK:
            info = dict(_ACTIVE_RUN) if _ACTIVE_RUN is not None else None
        if info is None:
            if ACTIVE_RUN_FILE.exists():
                ACTIVE_RUN_FILE.unlink()
            return
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        info["pid"] = os.getpid()
        info["updated_ts"] = time.time()
        tmp = ACTIVE_RUN_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ACTIVE_RUN_FILE)
    except Exception:
        pass


def _set_active_run(info: Optional[Dict[str, Any]]) -> None:
    global _ACTIVE_RUN
    with _ACTIVE_RUN_LOCK:
        _ACTIVE_RUN = dict(info) if info else None
    _write_active_run_file()


def _update_active_run(**fields: Any) -> None:
    with _ACTIVE_RUN_LOCK:
        if _ACTIVE_RUN is not None:
            _ACTIVE_RUN.update(fields)
    _write_active_run_file()


def _clear_stop_file() -> None:
    _STOP_EVENT.clear()
    try:
        if STOP_FILE.exists():
            STOP_FILE.unlink()
    except Exception:
        pass


def capture_screen(save_path: Optional[Path] = None) -> Tuple[Image.Image, Path]:
    """Cattura lo schermo primario (senza input dell'utente) e lo salva su disco."""
    if not IS_WINDOWS:
        raise RuntimeError("Il controllo schermo e' supportato solo su Windows.")
    img = ImageGrab.grab(all_screens=False)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    if save_path is None:
        save_path = SCRATCH_DIR / "screen.png"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(save_path, format="PNG")
    return img, save_path


def _prepare_model_image(img: Image.Image) -> Tuple[str, int, int, int, int]:
    """Ridimensiona per il modello e restituisce (data_url, w_orig, h_orig, w_mod, h_mod)."""
    orig_w, orig_h = img.size
    scale = min(1.0, MAX_MODEL_IMAGE_SIDE / max(orig_w, orig_h))
    mod_w = max(1, int(round(orig_w * scale)))
    mod_h = max(1, int(round(orig_h * scale)))
    resized = img if scale >= 1.0 else img.resize((mod_w, mod_h), Image.LANCZOS)
    buf = io.BytesIO()
    # quality 72 + niente optimize: encoding molto piu' rapido, sufficiente per
    # riconoscere finestre, pulsanti e barre degli strumenti.
    resized.save(buf, format="JPEG", quality=72)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}", orig_w, orig_h, mod_w, mod_h


def _screen_signature(img: Image.Image) -> bytes:
    """Impronta leggera dello schermo per capire se l'ultima azione ha avuto effetto."""
    try:
        thumb = img.convert("L").resize((64, 36), Image.BILINEAR)
        return thumb.tobytes()
    except Exception:
        return b""


def _screen_changed(prev: bytes, cur: bytes) -> bool:
    """Tile-diff L1: rileva anche piccoli cambi locali (checkbox, cursore, dialog)."""
    if not prev or not cur or len(prev) != len(cur):
        return True
    changed = 0
    total = 0
    for a, b in zip(prev, cur):
        diff = abs(a - b)
        total += diff
        if diff > 10:
            changed += 1
    # 64x36 = 2304 pixel: basta ~0.13% di pixel cambiati, oppure un diff medio
    # sensibile, per considerare lo schermo cambiato (rileva anche piccoli
    # cambi di tavolozza/strumento senza scambiare il cursore per un'azione).
    return changed >= 3 or (total / len(prev)) > 2.0


def _decision_action_names(decision: Dict[str, Any]) -> List[str]:
    acts = decision.get("actions") if isinstance(decision.get("actions"), list) else [decision]
    names: List[str] = []
    for act in acts or []:
        if isinstance(act, dict):
            names.append(str(act.get("action") or "").strip().lower())
    return names


def _semantic_action_signature(decision: Dict[str, Any]) -> str:
    """Firma semantica anti-loop: ignora wait/move e differenze di forma
    (key vs keys, maiuscole, durata wait) cosi' click+Ctrl+A+stesso testo
    ripetuti vengono riconosciuti come la stessa azione senza effetto."""
    acts: List[Any] = []
    if isinstance(decision.get("actions"), list):
        acts = [a for a in decision["actions"] if isinstance(a, dict)]
    elif decision.get("action"):
        acts = [decision]
    parts: List[str] = []
    for act in acts:
        name = str(act.get("action") or "").strip().lower()
        if name in ("wait", "move", "screenshot", "capture", "observe"):
            continue
        if name in ("click", "double_click", "triple_click", "right_click"):
            try:
                x = int(round(float(act.get("x", 0)) / 10.0) * 10)
                y = int(round(float(act.get("y", 0)) / 10.0) * 10)
            except Exception:
                x = y = 0
            parts.append(f"{name}@{x},{y}")
        elif name == "type":
            txt = " ".join(str(act.get("text") or "").split()).lower()[:80]
            parts.append(f"type:{txt}")
        elif name == "key":
            raw = act.get("keys") if act.get("keys") is not None else act.get("key")
            if isinstance(raw, str):
                raw = [raw]
            key_tokens: List[str] = []
            for k in (raw or []):
                key_tokens.extend(tok.strip().lower() for tok in str(k).split("+") if tok.strip())
            keys = sorted({"ctrl" if k == "control" else k for k in key_tokens})
            parts.append("key:" + "+".join(keys))
        elif name == "drag":
            try:
                x = int(round(float(act.get("to_x", 0)) / 20.0) * 20)
                y = int(round(float(act.get("to_y", 0)) / 20.0) * 20)
                parts.append(f"drag->{x},{y}")
            except Exception:
                parts.append("drag")
        elif name == "scroll":
            parts.append(f"scroll:{act.get('amount')}")
        elif name == "launch":
            parts.append(f"launch:{str(act.get('app') or '').lower()}")
        else:
            parts.append(name)
    return " > ".join(parts)


def _build_recovery_message(decision: Dict[str, Any], repeats: int) -> str:
    """Messaggio di autocorrezione per il modello quando rileva un loop."""
    acts: List[Any] = []
    if isinstance(decision.get("actions"), list):
        acts = [a for a in decision["actions"] if isinstance(a, dict)]
    elif decision.get("action"):
        acts = [decision]
    clicks: List[str] = []
    types: List[str] = []
    keys: List[str] = []
    for act in acts:
        name = str(act.get("action") or "").strip().lower()
        if name in ("click", "double_click", "triple_click", "right_click"):
            clicks.append(f"({act.get('x')},{act.get('y')})")
        elif name == "type":
            types.append(str(act.get("text") or "")[:40])
        elif name == "key":
            raw = act.get("keys") if act.get("keys") is not None else act.get("key")
            if isinstance(raw, str):
                raw = [raw]
            for k in (raw or []):
                keys.extend(tok.strip().lower() for tok in str(k).split("+") if tok.strip())
    lines = [
        f"AUTOCORREZIONE: questa stessa azione e' gia' stata eseguita {repeats} volte senza l'effetto voluto ed e' stata bloccata.",
    ]
    if "ctrl+a" in keys or "control+a" in keys:
        lines.append(
            "- Hai premuto Ctrl+A: se il focus NON e' in un campo di testo viene selezionato TUTTO il testo della pagina (blu) "
            "e cio' che digiti viene perso. Non ripetere Ctrl+A sulla pagina."
        )
    if types:
        lines.append(
            f"- Il testo '{types[0]}' non e' finito in un campo: il clic precedente non ha attivato un input "
            "(spesso c'e' un menu/popup aperto sopra il campo)."
        )
    if clicks:
        lines.append(f"- Il clic su {', '.join(clicks[:3])} ha colpito la stessa zona, che non e' il campo giusto.")
    lines.append(
        "CAMBIO OBBLIGATORIO, scegli UNA di queste strade: "
        "1) premi Esc per chiudere menu/popup/deselezionare; "
        "2) clicca l'etichetta o il box del campo di input (es. 'Da' / 'Aggiungi origine') e verifica dal nuovo screenshot che compaia il cursore; "
        "3) se il sito non collabora, cambia sito e completa il task con i dati trovati."
    )
    return " ".join(lines)


def _grab_screen_image() -> Image.Image:
    img = ImageGrab.grab(all_screens=False)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return img


def _wait_for_ui_settle(prev_sig: bytes) -> Tuple[Image.Image, bytes, float, int]:
    """Attende che la UI sia stabile (2 frame consecutivi simili) e riusa
    l'ultimo frame come prossima osservazione. Ispirato a OpenSkydive."""
    start = time.time()
    last_sig = b""
    stable_img: Optional[Image.Image] = None
    last_img: Optional[Image.Image] = None
    frames = 0
    while True:
        if _is_stop_requested():
            try:
                img = _grab_screen_image()
                return img, _screen_signature(img), time.time() - start, frames
            except Exception:
                return _grab_screen_image(), b"", time.time() - start, frames
        time.sleep(0.05 if frames == 0 else UI_SETTLE_POLL_SEC)
        try:
            img = _grab_screen_image()
        except Exception:
            break
        frames += 1
        last_img = img
        sig = _screen_signature(img)
        # Se il primo frame e' ancora identico a prima dell'azione, aspetta
        # che la UI reagisca (fino al timeout) invece di dichiararla stabile.
        if prev_sig and sig == prev_sig:
            last_sig = sig
            if time.time() - start >= UI_SETTLE_TIMEOUT_SEC:
                return img, sig, time.time() - start, frames
            continue
        if last_sig and sig == last_sig:
            return img, sig, time.time() - start, frames
        last_sig = sig
        stable_img = img
        if time.time() - start >= UI_SETTLE_TIMEOUT_SEC:
            return img, sig, time.time() - start, frames
    fallback = last_img or stable_img
    if fallback is None:
        fallback = _grab_screen_image()
        return fallback, _screen_signature(fallback), time.time() - start, frames
    return fallback, _screen_signature(fallback), time.time() - start, frames


def _foreground_window_title() -> str:
    if not IS_WINDOWS:
        return ""
    try:
        import win32gui

        return str(win32gui.GetWindowText(win32gui.GetForegroundWindow()) or "")[:90]
    except Exception:
        return ""


def _collect_uia_hints(max_elements: int = 35) -> List[Tuple[str, int, int]]:
    """Ancore UI tramite Windows UI Automation, se il pacchetto opzionale
    `uiautomation` e' installato. Fail-open: senza pacchetto restituisce []."""
    if not IS_WINDOWS:
        return []
    try:
        import uiautomation as auto
    except Exception:
        return []
    hints: List[Tuple[str, int, int]] = []
    try:
        root = auto.GetForegroundControl()
        queue: List[Tuple[Any, int]] = [(root, 0)]
        seen = 0
        while queue and len(hints) < max_elements and seen < 120:
            ctrl, depth = queue.pop(0)
            seen += 1
            try:
                name = str(getattr(ctrl, "Name", "") or "").strip()
                rect = ctrl.BoundingRectangle
                if name and rect and rect.width() > 4 and rect.height() > 4:
                    cx = int((rect.left + rect.right) // 2)
                    cy = int((rect.top + rect.bottom) // 2)
                    hints.append((name[:36], cx, cy))
            except Exception:
                pass
            if depth < 4:
                try:
                    for child in list(ctrl.GetChildren())[:18]:
                        queue.append((child, depth + 1))
                except Exception:
                    pass
    except Exception:
        return []
    return hints


def _uia_hints_for_step(title: str) -> List[Tuple[str, int, int]]:
    if not title:
        return []
    if _UIA_CACHE["title"] == title:
        cached = _UIA_CACHE["hints"]
        return list(cached) if isinstance(cached, list) else []
    hints = _collect_uia_hints()
    _UIA_CACHE["title"] = title
    _UIA_CACHE["hints"] = hints
    return hints


def _format_uia_hints(
    hints: List[Tuple[str, int, int]],
    orig_w: int,
    orig_h: int,
    mod_w: int,
    mod_h: int,
) -> str:
    if not hints:
        return ""
    sx = mod_w / max(1, orig_w)
    sy = mod_h / max(1, orig_h)
    parts = []
    for name, cx, cy in hints[:25]:
        mx = int(round(cx * sx))
        my = int(round(cy * sy))
        parts.append(f"{name}@({mx},{my})")
    return " | ".join(parts)


def _looks_like_uia_available() -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec("uiautomation") is not None
    except Exception:
        return False


def _resolve_llm_target() -> Dict[str, Any]:
    import database
    import llm_providers

    settings_dict = database.get_settings()
    # Override per-agente: 'auto' segue il provider attivo, altrimenti forza local/strata/api.
    agent_provider = str(settings_dict.get("computer_agent_provider") or "auto").strip().lower()
    if agent_provider in ("local", "strata", "api"):
        settings_dict = dict(settings_dict)
        settings_dict["llm_provider"] = agent_provider
    try:
        import llama_manager as llama_mgr
    except Exception:
        llama_mgr = None
    try:
        return llm_providers.resolve_active_llm_target(settings_dict, llama_mgr)
    except Exception:
        # Fallback robusto per provider Strata/API senza llama_manager.
        class _DummyManager:
            server_url = "http://127.0.0.1:8080"
            current_model_info: Dict[str, Any] = {}

            @staticmethod
            def check_health() -> bool:
                return False

        return llm_providers.resolve_active_llm_target(settings_dict, _DummyManager())


_SYSTEM_INSTRUCTIONS = (
    "Sei un agente autonomo che controlla un PC Windows con mouse e tastiera reali. "
    "Lo screenshot allegato e' lo schermo REALE catturato ora: non chiedere mai all'utente di fornire screenshot.\n"
    "APERTURA AFFIDABILE: per aprire un file o una cartella usa Win+R (key win+r), attendi 0.4s, "
    "digita il PERCORSO COMPLETO (es. C:\\Users\\Public\\Desktop\\file.txt) e premi Invio: si apre con l'app associata. "
    "E' piu' affidabile dei menu File>Apri e della ricerca in Esplora file.\n"
    "REGOLA D'ORO PER VELOCITA': raggruppa in UN'UNICA risposta tutte le azioni prevedibili "
    "(di solito 2-8 righe compatte, eseguite in sequenza dal sistema): es. launch notepad / wait 1 / key ctrl+n / wait 0.3, "
    "oppure click nel campo / type testo / key enter. Non inviare una sola azione se puoi prevedere anche la successiva: "
    "ogni risposta costa uno screenshot e circa 5 secondi. Massimo 12 righe per batch.\n\n"
    "FORMATO PREFERITO (compatto, una riga per azione, max 12 righe, nessun testo extra):\n"
    "click X Y [left|right|middle]\n"
    "double_click X Y\n"
    "triple_click X Y\n"
    "drag X1 Y1 X2 Y2 [durata]\n"
    "draw X1 Y1 X2 Y2 ... (coppie di punti)\n"
    "type testo da scrivere\n"
    "key ctrl+s\n"
    "scroll AMOUNT [X Y]\n"
    "wait 0.5\n"
    "launch paint\n"
    "done riassunto finale\n"
    "Se servono azioni complesse come draw_many, puoi usare il JSON indicato sotto.\n\n"
    "AZIONI DISPONIBILI IN JSON (rispondi SOLO con UN oggetto JSON, senza testo aggiuntivo e senza markdown):\n"
    '1) {"action":"launch","app":"paint"}  (app ammesse: paint, notepad, calc, explorer)\n'
    '2) {"action":"click","x":100,"y":200,"button":"left"}  (button: left|right|middle)\n'
    '3) {"action":"double_click","x":100,"y":200}\n'
    '3b) {"action":"triple_click","x":100,"y":200}\n'
    '4) {"action":"drag","from_x":100,"from_y":100,"to_x":300,"to_y":200,"duration":0.4}\n'
    '5) {"action":"draw","points":[[100,100],[150,90],[200,120]],"duration":0.5}  '
    "(trascina il mouse tenendo premuto: disegna un tratto continuo con lo strumento attivo)\n"
    '6) {"action":"draw_many","paths":[[[100,100],[150,90]],[[200,200],[260,180]]],"duration":0.4}  '
    "(piu' tratti in un colpo solo; utilissimo per disegnare in Paint)\n"
    '6b) {"action":"paint","ops":[ ... ]}  (PENNELLATE GUIDATE per Paint: tu descrivi le forme, il sistema genera tratti '
    "morbidi con il mouse reale. Ogni op: "
    '{"op":"spiral","cx":480,"cy":250,"rx":80,"ry":50,"turns":2.2,"start":90,"dir":1} spirale/vortice; '
    '{"op":"wave","x1":250,"x2":790,"y":200,"amp":18,"waves":2,"phase":0,"slope":0} onda sinusoidale orizzontale; '
    '{"op":"smooth","points":[[x,y],...]} curva morbida passante per i punti; '
    '{"op":"line","x1":..,"y1":..,"x2":..,"y2":..} segmento; '
    '{"op":"circle","cx":..,"cy":..,"r":25} o "ellipse" con rx/ry = contorno tondo; '
    '{"op":"disc","cx":..,"cy":..,"r":25,"spacing":1.0} cerchio PIENO (riempimento a spirale); '
    '{"op":"rect","x1":..,"y1":..,"x2":..,"y2":..,"fill":true,"spacing":1.0} rettangolo pieno o contorno; '
    '{"op":"poly","points":[[x,y],...],"fill":true,"outline":true,"spacing":1.0} poligono pieno/contorno '
    "(es. tetto, collina, cipresso). Le coordinate sono sempre nello screenshot 1024x576. "
    "Il colore e' quello gia' selezionato in Paint: prima clicca il colore nella tavolozza, poi usa paint; "
    "lo spessore e' quello del pennello attivo (regola la barra DIMENSIONE). Per riempimenti pieni SENZA righe "
    "usa spacing 0.9-1.2 con pennello medio, per contorni/curve sottili pennello sottile. In una sola azione paint puoi mettere fino a 60 ops "
    "(es. molte onde + spirale dello stesso colore). Per un disegno curato preferisci SEMPRE paint invece di draw/draw_many.\n"
    '7) {"action":"type","text":"testo da scrivere"}\n'
    '8) {"action":"key","keys":["ctrl","s"]}  oppure  {"action":"key","key":"enter"}\n'
    '9) {"action":"scroll","amount":-3,"x":500,"y":500}  (positivo = su, negativo = giu)\n'
    '10) {"action":"wait","seconds":0.5}\n'
    '11) {"action":"done","summary":"cosa hai fatto e risultato visibile"}\n\n'
    'BATCH: puoi anche restituire {"actions":[azione1, azione2, ...]} (max 12, senza done) '
    "per eseguire in un colpo solo una sequenza deterministica di azioni (es. click+type, oppure piu' click su strumenti). "
    "Usalo quando sai gia' cosa fare e risparmi tempo; poi riceverai lo screenshot per verificare.\n\n"
    "REGOLE:\n"
    "- Osserva bene lo screenshot prima di agire: clicca solo su elementi visibili e usa coordinate coerenti.\n"
    "- Dopo launch aspetta 1-2 secondi prima di cliccare: il sistema porta in primo piano (e massimizza Paint) "
    "automaticamente. NON usare win+up ne' alt+tab: la finestra lanciata resta in primo piano.\n"
    "- Tutte le coordinate (x,y) vanno nello spazio dell'immagine allegata; il sistema le riscala sullo schermo reale.\n"
    "- Dopo ogni azione/step riceverai un nuovo screenshot reale: verifica il risultato e correggi se serve.\n"
    "- NON ripetere la stessa identica azione se lo schermo non cambia: cambia strategia o usa done.\n"
    "- In Notepad/editor di testo: se ci sono gia' schede o file aperti, premi PRIMA Ctrl+N per creare una scheda NUOVA; "
    "non scrivere mai dentro un file esistente che non era richiesto. Per selezionare il contenuto di un campo usa Ctrl+A, "
    "non triple_click. Nei dialog 'Salva con nome': scrivi il PERCORSO COMPLETO nel campo Nome file "
    "(es. C:\\Users\\Public\\Desktop\\esempio.txt) e premi Enter per confermare; NON cliccare il pulsante Salva. "
    "Se si apre un menu a discesa (es. Codifica), premi Esc per chiuderlo e poi Enter. "
    "Dopo il salvataggio verifica nello screenshot che il titolo non abbia piu' l'asterisco e che il file sia nel percorso richiesto.\n"
    "- Se l'obiettivo e' AGGIUNGERE o MODIFICARE un file esistente, NON usare Ctrl+A e NON riscrivere il file: "
    "apri il file, premi Ctrl+End, premi Invio e digita SOLO le righe nuove; salva con Ctrl+S. "
    "Prima di done controlla che ogni riga nuova compaia UNA sola volta e che le righe originali siano intatte: "
    "se una riga e' duplicata, premi Ctrl+Z una volta, ri-salva e ricontrolla.\n"
    "- In Paint salva SEMPRE in PNG: in 'Salva con nome' scegli 'PNG' nel menu a discesa del tipo file "
    "(non HEIF/AVIF/BMP) e controlla nel titolo o nel nome che resti l'estensione .png. "
    "Se il file salvato non e' un PNG valido, riapri 'Salva con nome', seleziona PNG e salva di nuovo.\n"
    "- In Esplora file per copiare un file: cliccalo UNA volta per selezionarlo, Ctrl+C, Ctrl+V, attendi, poi premi F2 "
    "e scrivi il nuovo nome + Invio. Per creare una cartella: Ctrl+Shift+N, scrivi il nome + Invio. "
    "Se una finestra di dialogo chiede conferma, premi Invio.\n"
    "- Nei browser e nei siti web: PRIMA di scrivere clicca dentro un campo di input e verifica che compaia il cursore; "
    "NON usare Ctrl+A se non sei sicuro che il focus sia nel campo (seleziona tutto il testo della pagina). "
    "Se compare un menu, un popup o un elenco a discesa, premi Esc per chiuderlo prima di cliccare altro. "
    "Se clic + digitazione ripetuti non producono un effetto visibile, NON ripeterli: cambia punto o cambia sito.\n"
    "- Per ricerche informative usa il browser tramite mouse e tastiera: "
    "se un sito e' lento, blocca o rifiuta i dati, passa a un altro sito e riporta i dati con le fonti.\n"
    "- Per disegnare in Paint: apri Paint con launch (viene massimizzato in automatico), scegli strumenti/colori "
    "cliccando sulla barra di Paint, poi usa draw/draw_many con molti punti per forme e figure. "
    "Per scegliere un colore clicca il CENTRO di un cerchio colorato della tavolozza in alto (non lo spazio vuoto tra i cerchi) "
    "e verifica che il colore corrente cambi. In Paint massimizzato i centri esatti della tavolozza sono: "
    "riga superiore y=57 e riga inferiore y=73, colonne x = 530 (nero/bianco), 545 (grigio/grigio chiaro), 560 (bordeaux/marrone), "
    "575 (rosso/rosa), 590 (arancione/oro), 605 (giallo/beige), 620 (verde/lime), 636 (azzurro/azzurro chiaro), 651 (blu/blu grigio), 666 (viola/lavanda). "
    "Clicca esattamente uno di questi centri: un clic fuori dal cerchio viene ignorato. "
    "Con lo strumento Pennelli attivo a sinistra compaiono DUE barre verticali: "
    "quella piu' a sinistra (vicino al bordo) regola la DIMENSIONE del tratto (trascinala in ALTO per tratti spessi, in BASSO per sottili); "
    "l'altra regola l'OPACITA' (tienila in alto, altrimenti i tratti diventano sbiaditi). "
    "Per riempire usa il secchiello e clicca l'area. Per comporre il disegno usa l'azione JSON 'paint' (ops: spiral, wave, "
    "smooth, line, circle, disc, rect, poly): genera tratti puliti e riempimenti senza scarabocchi. "
    "IMPORTANTE: l'azione 'paint' disegna a mano libera, quindi PRIMA devi avere attivo lo strumento Pennelli "
    "(icona pennello nella sezione Strumenti in alto, circa x=270 y=70 nello screenshot 1024x576: clicca una volta e verifica "
    "che compaiano le due barre verticali di dimensione/opacita'). NON selezionare gli strumenti Forme (cerchio/rettangolo/"
    "poligono del riquadro Forme): con quelli attivi Paint trasforma i tratti in mini-forme e il disegno fallisce. "
    "Evita il tratto libero draw/draw_many se non per piccoli ritocchi. Costruisci il disegno a strati "
    "(sfondo, sagome, dettagli, luci) prima di usare done.\n"
    "- Non aprire terminali, non cancellare file, non modificare impostazioni di sistema, non chiudere app "
    "non richieste. Se l'obiettivo richiede un'azione rischiosa, fermati con done e spiega.\n"
    "- Se e' presente MATERIALE DI RIFERIMENTO (immagini, PDF, documenti, audio trascritto, URL o testo), "
    "usalo come fonte primaria per contenuti, colori, disposizione e dettagli: non contraddirlo e non inventare "
    "cio' che non c'e'. Le immagini di riferimento sono allegate prima dello screenshot.\n"
    "- Se l'obiettivo e' gia' visibilmente completato, usa done con un riassunto."
)


def _build_instructions(
    goal: str,
    step: int,
    max_steps: int,
    remaining_seconds: int,
    orig_w: int,
    orig_h: int,
    mod_w: int,
    mod_h: int,
    history: List[Dict[str, Any]],
    last_result: str,
    warning: str = "",
    window_title: str = "",
    uia_txt: str = "",
    reference_note: str = "",
) -> str:
    hist_lines = []
    for item in history[-8:]:
        act = json.dumps(item.get("action") or {}, ensure_ascii=False)
        if len(act) > 200:
            act = act[:197] + "..."
        res = str(item.get("result") or "")[:130]
        hist_lines.append(f"- step {item.get('step')}: azione={act} -> {res}")
    hist_txt = "\n".join(hist_lines) if hist_lines else "(nessuna azione precedente)"
    warn = f"\nATTENZIONE: {warning}\n" if warning else ""
    win_txt = f"Finestra in primo piano: {window_title}\n" if window_title else ""
    ref_txt = f"Materiale di riferimento disponibile: {reference_note} (dettagli nel messaggio di sistema).\n" if reference_note else ""
    uia_section = (
        f"\nELEMENTI UI RILEVATI (nome@centro, coordinate nello spazio "
        f"{mod_w}x{mod_h}): {uia_txt}\n"
        if uia_txt
        else ""
    )
    return (
        f"OBIETTIVO DELL'UTENTE: {goal}\n\n"
        f"Step {step}/{max_steps}. Tempo residuo: {remaining_seconds}s. "
        f"Screenshot ridimensionato per te a {mod_w}x{mod_h} px (schermo reale {orig_w}x{orig_h} px).\n"
        f"IMPORTANTE: fornisci TUTTE le coordinate (x,y) nello spazio dell'immagine allegata ({mod_w}x{mod_h}), "
        f"cioe' x tra 0 e {max(0, mod_w - 1)}, y tra 0 e {max(0, mod_h - 1)}. "
        "NON usare i pixel del canvas mostrati nella barra di stato di Paint (es. 1152x905) "
        "ne' le coordinate dello schermo reale: il sistema riscala automaticamente l'immagine allegata. "
        "Le immagini di riferimento servono solo come guida visiva: non copiarne le coordinate, "
        f"anch'esse vanno tradotte nello spazio {mod_w}x{mod_h} dello screenshot.\n"
        f"{win_txt}"
        f"{ref_txt}"
        f"{warn}\n"
        f"ULTIMO RISULTATO: {last_result}\n"
        f"{uia_section}\n"
        f"CRONOLOGIA RECENTE:\n{hist_txt}\n\n"
        "PIANO RAPIDO: invia ORA un batch COMPATTO di 2-6 azioni prevedibili (una per riga, max 12), "
        "non una sola azione se puoi prevedere anche le successive; verifica lo screenshot solo dopo il batch. "
        "Rispondi SOLO con le azioni (formato compatto preferito oppure JSON, senza testo extra)."
    )


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    idx = cleaned.find("{")
    decoder = json.JSONDecoder()
    while idx != -1:
        try:
            obj, _end = decoder.raw_decode(cleaned[idx:])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        idx = cleaned.find("{", idx + 1)
    return None


def _first_complete_json_object(text: str) -> Optional[Dict[str, Any]]:
    """Restituisce il primo oggetto JSON di primo livello chiuso (per l'early-abort
    dello streaming). A differenza di _extract_json non prende oggetti annidati
    dentro un batch ancora incompleto."""
    if not text:
        return None
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start:i + 1])
                    return obj if isinstance(obj, dict) else None
                except Exception:
                    return None
    return None


def _num_token(token: str) -> Optional[float]:
    try:
        return float(str(token).replace(",", "."))
    except Exception:
        return None


def _parse_compact_line(line: str) -> Optional[Dict[str, Any]]:
    raw = str(line or "").strip().strip("`").strip()
    if not raw or raw.startswith("#"):
        return None
    low = raw.lower()
    if low.startswith(("think:", "pensiero:", "nota:", "note:")):
        return None
    cmd, _sep, rest = raw.partition(" ")
    cmd = cmd.strip().lower().rstrip(":")
    rest = rest.strip()
    if cmd == "click":
        toks = rest.split()
        if len(toks) < 2:
            return None
        x, y = _num_token(toks[0]), _num_token(toks[1])
        if x is None or y is None:
            return None
        button = toks[2].lower() if len(toks) >= 3 and toks[2].lower() in ("left", "right", "middle") else "left"
        return {"action": "click", "x": x, "y": y, "button": button}
    if cmd in ("double_click", "doubleclick", "dblclick"):
        toks = rest.split()
        if len(toks) < 2:
            return None
        x, y = _num_token(toks[0]), _num_token(toks[1])
        if x is None or y is None:
            return None
        return {"action": "double_click", "x": x, "y": y}
    if cmd in ("triple_click", "tripleclick", "tplclick"):
        toks = rest.split()
        if len(toks) < 2:
            return None
        x, y = _num_token(toks[0]), _num_token(toks[1])
        if x is None or y is None:
            return None
        return {"action": "triple_click", "x": x, "y": y}
    if cmd in ("right_click", "rightclick"):
        toks = rest.split()
        if len(toks) < 2:
            return None
        x, y = _num_token(toks[0]), _num_token(toks[1])
        if x is None or y is None:
            return None
        return {"action": "right_click", "x": x, "y": y}
    if cmd in ("move", "hover"):
        toks = rest.split()
        if len(toks) < 2:
            return None
        x, y = _num_token(toks[0]), _num_token(toks[1])
        if x is None or y is None:
            return None
        return {"action": "move", "x": x, "y": y}
    if cmd == "drag":
        toks = rest.split()
        if len(toks) < 4:
            return None
        vals = [_num_token(t) for t in toks[:4]]
        if any(v is None for v in vals):
            return None
        dur = _num_token(toks[4]) if len(toks) >= 5 else None
        out: Dict[str, Any] = {
            "action": "drag",
            "from_x": vals[0],
            "from_y": vals[1],
            "to_x": vals[2],
            "to_y": vals[3],
        }
        if dur is not None:
            out["duration"] = dur
        return out
    if cmd == "draw":
        toks = rest.split()
        nums = [_num_token(t) for t in toks]
        vals = [n for n in nums if n is not None]
        if len(vals) < 4:
            return None
        pairs = [[vals[i], vals[i + 1]] for i in range(0, len(vals) - 1, 2)]
        return {"action": "draw", "points": pairs}
    if cmd in ("type", "write", "scrivi", "digita"):
        text = rest
        if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
            text = text[1:-1]
        if not text:
            return None
        return {"action": "type", "text": text}
    if cmd in ("key", "press", "premi"):
        if not rest:
            return None
        return {"action": "key", "keys": rest}
    if cmd == "scroll":
        toks = rest.split()
        if not toks:
            return None
        amount = _num_token(toks[0])
        if amount is None:
            return None
        out = {"action": "scroll", "amount": int(amount)}
        if len(toks) >= 3:
            x, y = _num_token(toks[1]), _num_token(toks[2])
            if x is not None and y is not None:
                out["x"] = x
                out["y"] = y
        return out
    if cmd == "wait":
        toks = rest.split()
        secs = _num_token(toks[0]) if toks else None
        return {"action": "wait", "seconds": secs if secs is not None else 0.5}
    if cmd in ("launch", "open", "apri", "avvia"):
        app = rest.strip().lower()
        if not app:
            return None
        return {"action": "launch", "app": app}
    if cmd == "done":
        return {"action": "done", "summary": rest or "Obiettivo completato."}
    return None


def _parse_compact_actions(text: str) -> Optional[Dict[str, Any]]:
    if not COMPACT_DSL_ENABLED or not text:
        return None
    actions: List[Dict[str, Any]] = []
    done_summary: Optional[str] = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("```"):
            continue
        act = _parse_compact_line(line)
        if act is None:
            continue
        if str(act.get("action") or "").lower() == "done":
            done_summary = str(act.get("summary") or "Obiettivo completato.")
            continue
        actions.append(act)
    if not actions and not done_summary:
        return None
    if done_summary and not actions:
        return {"action": "done", "summary": done_summary}
    if len(actions) == 1 and not done_summary:
        return actions[0]
    out: Dict[str, Any] = {"actions": actions}
    if done_summary:
        out["_done_summary"] = done_summary
    return out


def _parse_model_decision(text: str) -> Optional[Dict[str, Any]]:
    parsed = _extract_json(text)
    if parsed is not None:
        return parsed
    if COMPACT_DSL_ENABLED:
        return _parse_compact_actions(text)
    return None


def _content_from_response(data: Any) -> str:
    try:
        choices = data.get("choices") or []
        msg = (choices[0].get("message") or {}) if choices else {}
        return str(msg.get("content") or msg.get("reasoning_content") or "").strip()
    except Exception:
        return ""


def _call_model_streaming(
    client: httpx.Client,
    url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    on_compact_line: Optional[Callable[[str], bool]] = None,
) -> Dict[str, Any]:
    if _is_stop_requested():
        return {"_content": "", "_stopped": True}
    with client.stream("POST", url, headers=headers, json=payload) as resp:
        if resp.status_code in (400, 422):
            body = ""
            try:
                body = resp.read().decode("utf-8", errors="ignore")[:300]
            except Exception:
                pass
            return {"_http_status": resp.status_code, "_body": body}
        resp.raise_for_status()
        ctype = str(resp.headers.get("content-type") or "").lower()
        if "text/event-stream" not in ctype:
            raw = resp.read()
            try:
                data = json.loads(raw)
            except Exception:
                return {"_content": raw.decode("utf-8", errors="ignore").strip()}
            return {"_content": _content_from_response(data)}
        chunks: List[str] = []
        reasoning: List[str] = []
        compact_mode: Optional[bool] = None
        processed = 0

        def _process_available(final: bool = False) -> bool:
            nonlocal processed
            if compact_mode is not True or on_compact_line is None:
                return False
            acc_now = "".join(chunks)
            while True:
                nl = acc_now.find("\n", processed)
                if nl == -1:
                    break
                line_txt = acc_now[processed:nl]
                processed = nl + 1
                if on_compact_line(line_txt):
                    return True
            if final and processed < len(acc_now):
                line_txt = acc_now[processed:]
                processed = len(acc_now)
                if line_txt.strip() and on_compact_line(line_txt):
                    return True
            return False

        for line in resp.iter_lines():
            if _is_stop_requested():
                return {"_content": "", "_stopped": True}
            if not line:
                continue
            if isinstance(line, bytes):
                line = line.decode("utf-8", errors="ignore")
            line = line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                obj = json.loads(data_str)
            except Exception:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or choices[0].get("message") or {}
            piece = delta.get("content") or ""
            if piece:
                chunks.append(str(piece))
            rpiece = delta.get("reasoning_content") or ""
            if rpiece:
                reasoning.append(str(rpiece))
            acc = "".join(chunks)
            if compact_mode is None and acc.strip():
                # Se inizia con "{" e' JSON: vale l'early-abort classico.
                compact_mode = acc.lstrip()[0] != "{"
            if compact_mode is True:
                if _process_available(final=False):
                    return {"_content": acc, "_early_stop": True}
            else:
                # Early-abort JSON: appena l'oggetto e' completo chiudiamo lo stream
                # senza aspettare i token finali (spesso inutili).
                if "{" in acc and _first_complete_json_object(acc) is not None:
                    return {"_content": acc}
        acc = "".join(chunks)
        if compact_mode is True and on_compact_line is not None:
            _process_available(final=True)
        return {"_content": acc.strip() or "".join(reasoning).strip()}


_REF_IMAGE_DESC_CACHE: Dict[str, str] = {}


def _load_reference_context(raw_items: Any, run_dir: Path) -> Dict[str, Any]:
    """Carica il modulo di ingestione generico (path, URL, data URL, testo inline)."""
    empty = {"text": "", "images": [], "summary": "", "warnings": [], "count": 0, "entries": []}
    if raw_items is None or raw_items == [] or raw_items == "":
        return empty
    try:
        import computer_references as cr
    except Exception:
        try:
            from backend import computer_references as cr  # type: ignore
        except Exception as exc:
            empty["warnings"] = [f"modulo riferimenti non disponibile: {exc}"]
            return empty
    try:
        return cr.build_reference_context(raw_items, PROJECT_ROOT, run_dir)
    except Exception as exc:
        empty["warnings"] = [f"errore lettura riferimenti: {exc}"]
        return empty


def _describe_reference_images(reference_images: List[Dict[str, Any]]) -> str:
    """Fallback: descrive le immagini di riferimento col sidecar (con cache) se il
    modello attivo non accetta piu' immagini nello stesso messaggio."""
    if not reference_images:
        return ""
    try:
        import vision_sidecar

        if not vision_sidecar.is_vision_sidecar_available():
            return ""
    except Exception:
        return ""
    parts: List[str] = []
    for idx, rec in enumerate(reference_images, start=1):
        path_txt = str(rec.get("path") or "")
        if not path_txt:
            continue
        p = Path(path_txt)
        if not p.exists():
            continue
        try:
            key = f"{p}|{p.stat().st_mtime_ns}"
        except Exception:
            key = str(p)
        desc = _REF_IMAGE_DESC_CACHE.get(key, "")
        if not desc:
            try:
                question = (
                    "Descrivi in modo concreto questa immagine di riferimento per un agente che deve "
                    "riprodurla o usarla su un PC Windows: soggetti, composizione, colori, posizioni, "
                    "forme, testi visibili. Max 120 parole."
                )
                desc = str(vision_sidecar.describe_image_sync(str(p), question) or "").strip()
            except Exception:
                desc = ""
            if desc:
                _REF_IMAGE_DESC_CACHE[key] = desc
        if desc:
            label = str(rec.get("label") or p.name)
            parts.append(f"[{idx}] {label}: {desc}")
    return "\n".join(parts)


def _build_vision_messages(
    prompt: str,
    image_data_url: str,
    system_prompt: str,
    reference_images: List[Dict[str, Any]],
    include_references: bool,
) -> List[Dict[str, Any]]:
    content: List[Dict[str, Any]] = []
    if include_references and reference_images:
        content.append({
            "type": "text",
            "text": "Immagini di riferimento fornite dall'utente (usale come fonte visiva primaria):",
        })
        for idx, rec in enumerate(reference_images, start=1):
            label = str(rec.get("label") or f"immagine {idx}")
            content.append({"type": "text", "text": f"Riferimento visivo {idx}: {label}"})
            content.append({"type": "image_url", "image_url": {"url": rec["data_url"]}})
        content.append({"type": "text", "text": "Screenshot attuale dello schermo (da cui scegliere la prossima azione):"})
    content.append({"type": "image_url", "image_url": {"url": image_data_url}})
    content.append({"type": "text", "text": prompt})
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": content},
    ]


def _ask_vision_model(
    prompt: str,
    image_data_url: str,
    screenshot_path: Path,
    system_prompt: Optional[str] = None,
    reference_images: Optional[List[Dict[str, Any]]] = None,
    reference_text: str = "",
    action_sink: Optional[Callable[[Dict[str, Any]], bool]] = None,
) -> Dict[str, Any]:
    target = _resolve_llm_target()
    base = str(target.get("v1_url") or "").rstrip("/")
    headers = dict(target.get("headers") or {})
    headers.setdefault("Content-Type", "application/json")
    model_id = str(target.get("model_id") or "")
    if not base:
        return {"_error": "Nessun modello LLM attivo configurato."}

    base_system = system_prompt or _SYSTEM_INSTRUCTIONS
    refs = [
        r for r in (reference_images or [])
        if isinstance(r, dict) and r.get("data_url")
    ]

    # System message + immagini di riferimento STATICI (prefisso identico tra gli step):
    # permette a llama.cpp di riusare la KV cache. Le parti che cambiano (obiettivo,
    # step, cronologia) stanno nel messaggio utente DOPO screenshot e riferimenti.
    payload: Dict[str, Any] = {
        "model": model_id,
        "messages": _build_vision_messages(prompt, image_data_url, base_system, refs, bool(refs)),
        "temperature": 0.15,
        "max_tokens": MODEL_MAX_TOKENS,
        "stream": True,
    }
    if str(target.get("provider") or "") in ("strata", "local"):
        payload["chat_template_kwargs"] = {"enable_thinking": False}

    timeout = httpx.Timeout(connect=10.0, read=75.0, write=20.0, pool=10.0)
    url = f"{base}/chat/completions"
    if _is_stop_requested():
        return {"_stopped": True}

    streamed_actions: List[Dict[str, Any]] = []
    streamed_done_summary = ""

    def _on_compact_line(raw_line: str) -> bool:
        nonlocal streamed_done_summary
        act = _parse_compact_line(raw_line)
        if act is None:
            return False
        if len(streamed_actions) >= MAX_ACTIONS_PER_BATCH:
            return True
        if str(act.get("action") or "").strip().lower() == "done":
            streamed_done_summary = str(
                act.get("summary") or act.get("message") or "Obiettivo completato."
            ).strip()
            return True
        streamed_actions.append(act)
        if action_sink is None:
            return False
        try:
            return bool(action_sink(act))
        except Exception:
            return True

    def _streamed_decision(partial: bool = False) -> Dict[str, Any]:
        out: Dict[str, Any] = {"actions": list(streamed_actions), "_streamed": True}
        if streamed_done_summary:
            out["_done_summary"] = streamed_done_summary
        if partial:
            out["_stream_partial"] = True
        return out

    def _call_once(client: httpx.Client, body: Dict[str, Any]) -> Tuple[int, str, str]:
        """Ritorna (status_errore, content, dettaglio). status=0 se ok, -1 se STOP."""
        if _is_stop_requested():
            return -1, "", ""
        line_cb = (
            _on_compact_line
            if action_sink is not None and COMPACT_STREAM_EXEC_ENABLED
            else None
        )
        res = _call_model_streaming(client, url, headers, body, on_compact_line=line_cb)
        if res.get("_stopped"):
            return -1, "", ""
        if res.get("_http_status") in (400, 422):
            # Alcuni server non supportano lo streaming: ritenta senza stream.
            payload_ns = dict(body)
            payload_ns["stream"] = False
            if _is_stop_requested():
                return -1, "", ""
            resp = client.post(url, headers=headers, json=payload_ns)
            if resp.status_code in (400, 422):
                return int(resp.status_code), "", resp.text[:300]
            resp.raise_for_status()
            return 0, _content_from_response(resp.json()), ""
        return 0, str(res.get("_content") or "").strip(), ""

    stop_watch_done = threading.Event()
    try:
        with httpx.Client(timeout=timeout) as client:
            # Watchdog: se l'utente preme STOP mentre il modello sta ancora
            # generando (o non ha ancora risposto), chiudiamo la connessione
            # HTTP per sbloccare subito la lettura.
            def _watch_stop() -> None:
                while not stop_watch_done.wait(0.25):
                    if _is_stop_requested():
                        try:
                            client.close()
                        except Exception:
                            pass
                        return

            threading.Thread(target=_watch_stop, daemon=True).start()
            status, content, err_body = _call_once(client, payload)
            if streamed_actions or streamed_done_summary:
                return _streamed_decision(partial=(status != 0))
            if status == -1:
                return {"_stopped": True}
            desc_txt = ""
            if status in (400, 422):
                if refs:
                    # Il server non accetta piu' immagini: converti i riferimenti
                    # visivi in descrizioni testuali e ritenta con il solo screenshot.
                    desc_txt = _describe_reference_images(refs)
                    if _is_stop_requested():
                        return {"_stopped": True}
                    fb_system = base_system
                    if desc_txt:
                        fb_system = (
                            base_system
                            + "\n\nDESCRIZIONI DELLE IMMAGINI DI RIFERIMENTO (il server non accetta "
                              "piu' immagini nello stesso messaggio):\n"
                            + desc_txt
                        )
                    payload2 = dict(payload)
                    payload2["messages"] = _build_vision_messages(
                        prompt, image_data_url, fb_system, [], False
                    )
                    status2, content, err_body = _call_once(client, payload2)
                    if streamed_actions or streamed_done_summary:
                        return _streamed_decision(partial=(status2 != 0))
                    if status2 == -1:
                        return {"_stopped": True}
                    if status2 in (400, 422):
                        ctx = (reference_text or "").strip()
                        if desc_txt:
                            ctx = (ctx + "\n\n" + desc_txt).strip()
                        return _ask_vision_sidecar(prompt, screenshot_path, extra_context=ctx)
                else:
                    return _ask_vision_sidecar(prompt, screenshot_path, extra_context=reference_text or "")
        if _is_stop_requested():
            return {"_stopped": True}
        if not content:
            detail = f" ({err_body[:160]})" if err_body else ""
            return {"_error": f"Risposta vuota dal modello.{detail}"}
        parsed = _parse_model_decision(content)
        if parsed is None:
            return {"_error": f"Risposta non JSON/compatta dal modello: {content[:300]}"}
        return parsed
    except httpx.TimeoutException:
        if streamed_actions or streamed_done_summary:
            return _streamed_decision(partial=True)
        if _is_stop_requested():
            return {"_stopped": True}
        return {"_error": "Timeout del modello (>75s): il loop viene interrotto per evitare blocchi."}
    except httpx.HTTPStatusError as exc:
        if streamed_actions or streamed_done_summary:
            return _streamed_decision(partial=True)
        if _is_stop_requested():
            return {"_stopped": True}
        if exc.response.status_code in (400, 422):
            return _ask_vision_sidecar(prompt, screenshot_path, extra_context=reference_text or "")
        return {"_error": f"Errore HTTP dal modello ({exc.response.status_code}): {exc.response.text[:300]}"}
    except Exception as exc:
        if streamed_actions or streamed_done_summary:
            return _streamed_decision(partial=True)
        if _is_stop_requested():
            return {"_stopped": True}
        return {"_error": f"Errore chiamata modello: {exc}"}
    finally:
        stop_watch_done.set()


def _ask_vision_sidecar(
    prompt: str,
    screenshot_path: Path,
    extra_context: str = "",
) -> Dict[str, Any]:
    if _is_stop_requested():
        return {"_stopped": True}
    try:
        import vision_sidecar

        if not vision_sidecar.is_vision_sidecar_available():
            return {"_error": "Il modello attivo non supporta immagini e il sidecar visione non e' disponibile."}
        full_prompt = prompt
        if extra_context:
            full_prompt = extra_context.strip()[:3500] + "\n\n" + prompt
        question = (
            "Guarda questo screenshot di Windows e rispondi SOLO con il JSON della prossima azione "
            "per completare l'obiettivo descritto sotto.\n" + full_prompt
        )
        desc = str(vision_sidecar.describe_image_sync(str(screenshot_path), question) or "").strip()
        if _is_stop_requested():
            return {"_stopped": True}
        parsed = _parse_model_decision(desc)
        if parsed is None:
            return {"_error": f"Sidecar visione: risposta non JSON: {desc[:300]}"}
        return parsed
    except Exception as exc:
        return {"_error": f"Fallback sidecar visione fallito: {exc}"}


def _catmull_rom(points: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """Curva morbida passante per i punti dati (Catmull-Rom uniforme)."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) < 3:
        return pts
    ext = [pts[0]] + pts + [pts[-1]]
    out: List[Tuple[float, float]] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        seg = max(2.0, ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5)
        n = max(2, min(40, int(seg / 6) + 1))
        for j in range(n):
            t = j / n
            t2, t3 = t * t, t * t * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def _ellipse_points(cx: float, cy: float, rx: float, ry: float, start: float = 0.0, sweep: float = 360.0) -> List[Tuple[float, float]]:
    rx, ry = max(0.5, float(rx)), max(0.5, float(ry))
    per = 2 * math.pi * max(rx, ry) * (abs(sweep) / 360.0)
    n = max(16, min(360, int(per / 4) + 1))
    out: List[Tuple[float, float]] = []
    for i in range(n + 1):
        ang = math.radians(start + sweep * (i / n))
        out.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    return out


def _spiral_points(cx: float, cy: float, rx: float, ry: float, turns: float = 2.0, start: float = 90.0, direction: float = 1.0, inner: float = 0.08) -> List[Tuple[float, float]]:
    turns = max(0.25, min(10.0, float(turns)))
    rx, ry = max(0.5, float(rx)), max(0.5, float(ry))
    n = max(16, min(400, int(turns * 36) + 1))
    out: List[Tuple[float, float]] = []
    for i in range(n + 1):
        t = i / n
        ang = math.radians(float(start) + float(direction) * 360.0 * turns * t)
        f = max(0.0, min(1.0, float(inner))) + (1.0 - max(0.0, min(1.0, float(inner)))) * t
        out.append((cx + rx * f * math.cos(ang), cy + ry * f * math.sin(ang)))
    return out


def _wave_points(x1: float, x2: float, y: float, amp: float = 20.0, waves: float = 2.0, phase: float = 0.0, slope: float = 0.0) -> List[Tuple[float, float]]:
    length = abs(float(x2) - float(x1))
    n = max(8, min(300, int(length / 5) + 1))
    mid = (float(x1) + float(x2)) / 2.0
    out: List[Tuple[float, float]] = []
    for i in range(n + 1):
        t = i / n
        x = float(x1) + (float(x2) - float(x1)) * t
        yy = float(y) + float(slope) * (x - mid) + float(amp) * math.sin(2 * math.pi * float(waves) * t + float(phase))
        out.append((x, yy))
    return out


def _disc_fill_points(cx: float, cy: float, rx: float, ry: Optional[float] = None, spacing: float = 2.5) -> List[Tuple[float, float]]:
    """Riempie un disco/ellisse con una spirale fitta (pennellata continua)."""
    rx = max(0.5, float(rx))
    ry = rx if ry is None else max(0.5, float(ry))
    spacing = max(0.8, min(12.0, float(spacing)))
    turns = max(0.6, min(160.0, max(rx, ry) / spacing))
    n = max(16, min(1400, int(turns * 26) + 1))
    out: List[Tuple[float, float]] = []
    for i in range(n + 1):
        t = i / n
        ang = 2 * math.pi * turns * t
        out.append((cx + rx * t * math.cos(ang), cy + ry * t * math.sin(ang)))
    return out


def _polygon_fill_paths(points: List[Tuple[float, float]], spacing: float = 2.5) -> List[List[Tuple[float, float]]]:
    """Riempie un poligono con righe orizzontali (una sola pennellata a zig-zag)."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) < 3:
        return []
    spacing = max(0.8, min(15.0, float(spacing)))
    ys = [p[1] for p in pts]
    y = min(ys) + spacing * 0.5
    scanlines: List[Tuple[float, List[Tuple[float, float]]]] = []
    n = len(pts)
    while y <= max(ys):
        xs: List[float] = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        pairs = [(xs[k], xs[k + 1]) for k in range(0, len(xs) - 1, 2)]
        if pairs:
            scanlines.append((y, pairs))
        y += spacing
    path: List[Tuple[float, float]] = []
    forward = True
    for yy, pairs in scanlines:
        if forward:
            for xa, xb in pairs:
                path.append((xa, yy))
                path.append((xb, yy))
        else:
            for xa, xb in reversed(pairs):
                path.append((xb, yy))
                path.append((xa, yy))
        forward = not forward
    return [path] if len(path) >= 2 else []


class ComputerController:
    """Primitive mouse/tastiera via pywin32. Con dry_run=True registra solo le azioni."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.log: List[str] = []
        self.keep_foreground: Optional[str] = None
        if IS_WINDOWS:
            import win32api
            import win32con
            import win32clipboard

            self.win32api = win32api
            self.win32con = win32con
            self.win32clipboard = win32clipboard

    def _screen_size(self) -> Tuple[int, int]:
        if not IS_WINDOWS:
            return (1920, 1080)
        return (self.win32api.GetSystemMetrics(0), self.win32api.GetSystemMetrics(1))

    def _point(self, x: Any, y: Any, sx: float = 1.0, sy: float = 1.0) -> Tuple[int, int]:
        w, h = self._screen_size()
        try:
            px = int(round(float(x) * sx))
            py = int(round(float(y) * sy))
        except Exception as exc:
            raise ValueError(f"coordinate non valide: {x}, {y}") from exc
        px = max(0, min(w - 1, px))
        py = max(0, min(h - 1, py))
        return px, py

    def _sleep(self, seconds: float) -> None:
        if not self.dry_run:
            time.sleep(max(0.0, seconds))

    def _move_abs(self, x: int, y: int) -> None:
        x = int(round(x))
        y = int(round(y))
        if not _send_mouse(_MEF_MOVE, x, y):
            self.win32api.SetCursorPos((x, y))

    def _button_flags(self, button: str) -> Tuple[int, int]:
        btn = (button or "left").lower()
        pair = {
            "left": (_MEF_LEFTDOWN, _MEF_LEFTUP),
            "right": (_MEF_RIGHTDOWN, _MEF_RIGHTUP),
            "middle": (_MEF_MIDDLEDOWN, _MEF_MIDDLEUP),
        }.get(btn)
        if not pair:
            raise ValueError(f"bottone mouse non valido: {button}")
        return pair

    def move(self, x: int, y: int) -> None:
        if self.dry_run:
            self.log.append(f"move({x},{y})")
            return
        self._move_abs(x, y)

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        if self.dry_run:
            self.log.append(f"click({x},{y},{button}x{clicks})")
            return
        self.move(x, y)
        self._sleep(0.04)
        down, up = self._button_flags(button)
        for i in range(max(1, min(3, clicks))):
            if _send_mouse(down):
                self._sleep(0.025)
                _send_mouse(up)
            else:
                legacy_down, legacy_up = {
                    "left": (self.win32con.MOUSEEVENTF_LEFTDOWN, self.win32con.MOUSEEVENTF_LEFTUP),
                    "right": (self.win32con.MOUSEEVENTF_RIGHTDOWN, self.win32con.MOUSEEVENTF_RIGHTUP),
                    "middle": (self.win32con.MOUSEEVENTF_MIDDLEDOWN, self.win32con.MOUSEEVENTF_MIDDLEUP),
                }.get((button or "left").lower())
                self.win32api.mouse_event(legacy_down, 0, 0, 0, 0)
                self._sleep(0.025)
                self.win32api.mouse_event(legacy_up, 0, 0, 0, 0)
            if i < clicks - 1:
                self._sleep(0.07)

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration: float = 0.4, button: str = "left") -> None:
        if self.dry_run:
            self.log.append(f"drag({x1},{y1}->{x2},{y2},{duration})")
            return
        down, up = self._button_flags(button)
        duration = max(0.05, min(15.0, float(duration or 0.4)))
        steps = max(8, min(400, int(duration * 80)))
        self.move(x1, y1)
        self._sleep(0.05)
        _send_mouse(down)
        aborted = False
        try:
            for i in range(1, steps + 1):
                if _is_stop_requested():
                    aborted = True
                    break
                t = i / steps
                self._move_abs(int(round(x1 + (x2 - x1) * t)), int(round(y1 + (y2 - y1) * t)))
                time.sleep(duration / steps)
        finally:
            _send_mouse(up)
        if aborted:
            raise RuntimeError("STOP richiesto dall'utente durante il trascinamento")

    def draw_path(self, points: List[Tuple[int, int]], duration: float = 0.5,
                  step_px: float = 4.0, min_sleep: float = 0.008) -> None:
        if len(points) < 2:
            raise ValueError("draw richiede almeno 2 punti")
        if self.dry_run:
            self.log.append(f"draw_path({points[0]}->{points[-1]}, n={len(points)})")
            return
        step_px = max(1.0, float(step_px))
        min_sleep = max(0.0005, float(min_sleep))
        # Lunghezza totale per calcolare un tempo di percorrenza fluido.
        seg_len = 0.0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            seg_len += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        duration = max(0.08, min(20.0, float(duration or 0.5)))
        px_per_sec = max(120.0, seg_len / duration)
        self.move(points[0][0], points[0][1])
        self._sleep(0.04)
        _send_mouse(_MEF_LEFTDOWN)
        aborted = False
        try:
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                dist = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
                n = max(1, min(240, int(dist / step_px) + 1))
                for i in range(1, n + 1):
                    if _is_stop_requested():
                        aborted = True
                        break
                    t = i / n
                    self._move_abs(int(round(x1 + (x2 - x1) * t)), int(round(y1 + (y2 - y1) * t)))
                    time.sleep(max(min_sleep, (dist / n) / px_per_sec))
                if aborted:
                    break
        finally:
            _send_mouse(_MEF_LEFTUP)
            # Paint (WinUI) fonde due tratti se il nuovo click arriva prima che
            # abbia elaborato il rilascio: attesa breve dopo ogni tratto.
            time.sleep(0.12)
        if aborted:
            raise RuntimeError("STOP richiesto dall'utente durante il disegno")

    def paint_ops(self, ops: Any, sx: float = 1.0, sy: float = 1.0) -> str:
        """Pennellate guidate: il modello descrive forme (spirale, onda, cerchio,
        riempimento) e il controller genera tratti morbidi eseguiti col mouse reale."""
        if not isinstance(ops, list):
            raise ValueError("paint: 'ops' deve essere una lista di operazioni")
        model_paths: List[List[Tuple[float, float]]] = []
        labels: List[str] = []
        for raw in ops[:60]:
            if not isinstance(raw, dict):
                continue
            op = str(raw.get("op") or raw.get("type") or "").strip().lower()

            def num(key: str, default: float = 0.0) -> float:
                try:
                    val = raw.get(key, default)
                    return float(default if val is None else val)
                except Exception:
                    return float(default)

            def pts_of(key: str = "points") -> List[Tuple[float, float]]:
                arr = raw.get(key) or []
                out: List[Tuple[float, float]] = []
                if isinstance(arr, list):
                    for p in arr[:200]:
                        if isinstance(p, (list, tuple)) and len(p) >= 2:
                            try:
                                out.append((float(p[0]), float(p[1])))
                            except Exception:
                                continue
                return out

            paths: List[List[Tuple[float, float]]] = []
            if op in ("smooth", "curve", "path"):
                pts = pts_of()
                if len(pts) >= 2:
                    paths.append(_catmull_rom(pts) if len(pts) >= 3 else pts)
            elif op == "line":
                paths.append([(num("x1"), num("y1")), (num("x2"), num("y2"))])
            elif op == "spiral":
                paths.append(_spiral_points(num("cx"), num("cy"), num("rx", num("r", 60)), num("ry", num("r", 60)),
                                            turns=num("turns", 2.0), start=num("start", 90.0),
                                            direction=(-1.0 if num("dir", 1.0) < 0 else 1.0), inner=num("inner", 0.08)))
            elif op == "wave":
                paths.append(_wave_points(num("x1"), num("x2"), num("y"), amp=num("amp", 20.0), waves=num("waves", 2.0),
                                          phase=num("phase", 0.0), slope=num("slope", 0.0)))
            elif op in ("circle", "ellipse", "ring"):
                r = num("r", 40.0)
                loop = _ellipse_points(num("cx"), num("cy"), num("rx", r), num("ry", r), start=num("start", 0.0), sweep=num("sweep", 360.0))
                paths.append(loop)
            elif op == "disc":
                sp = max(0.8, min(1.4, num("spacing", 1.0)))
                paths.append(_disc_fill_points(num("cx"), num("cy"), num("rx", num("r", 40.0)), ry=(num("ry", num("r", 40.0))),
                                               spacing=sp))
            elif op in ("rect", "box"):
                x1, y1, x2, y2 = num("x1"), num("y1"), num("x2"), num("y2")
                corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                if raw.get("fill"):
                    sp = max(0.8, min(1.4, num("spacing", 1.0)))
                    paths.extend(_polygon_fill_paths(corners, spacing=sp))
                    if raw.get("outline"):
                        paths.append(corners + [corners[0]])
                else:
                    paths.append(corners + [corners[0]])
            elif op in ("poly", "polygon", "shape"):
                pts = pts_of()
                if len(pts) >= 3:
                    if raw.get("fill", True):
                        sp = max(0.8, min(1.4, num("spacing", 1.0)))
                        paths.extend(_polygon_fill_paths(pts, spacing=sp))
                    if raw.get("outline", not raw.get("fill", True)):
                        paths.append(pts + [pts[0]])
            else:
                raise ValueError(f"paint: operazione sconosciuta '{op}' (usa smooth, line, spiral, wave, circle, disc, rect, poly)")
            for p in paths:
                if len(p) >= 2:
                    model_paths.append(p)
                    labels.append(op)
        if not model_paths:
            raise ValueError("paint: nessuna operazione valida in 'ops'")
        if len(model_paths) > 160:
            model_paths = model_paths[:160]
            labels = labels[:160]
        done = 0
        for pts in model_paths:
            if _is_stop_requested():
                raise RuntimeError("STOP richiesto dall'utente")
            real = [self._point(x, y, sx, sy) for x, y in pts]
            self.draw_path(real, 0.5, step_px=10.0, min_sleep=0.002)
            done += 1
            self._sleep(0.2)
        counts: Dict[str, int] = {}
        for lb in labels:
            counts[lb] = counts.get(lb, 0) + 1
        self._sleep(0.35)
        detail = ", ".join(f"{k}x{v}" for k, v in counts.items())
        return f"paint: {done} tracce ({detail})"

    def _vk_for(self, name: str) -> int:
        key = str(name or "").strip().lower()
        if not key:
            raise ValueError("tasto vuoto")
        if key in _VK:
            return _VK[key]
        if len(key) == 1:
            ch = key.upper()
            if "A" <= ch <= "Z" or "0" <= ch <= "9":
                return ord(ch)
        if key.startswith("num") and len(key) == 4 and key[3].isdigit():
            return 0x60 + int(key[3])
        raise ValueError(f"tasto non supportato: {name}")

    def press_keys(self, keys: Any) -> None:
        if isinstance(keys, str):
            raw = keys.replace(" ", "+")
            keys_list = [k for k in raw.split("+") if k] if ("+" in raw and raw.lower() not in _VK) else [raw]
        elif isinstance(keys, (list, tuple)):
            keys_list = list(keys)
        else:
            raise ValueError("keys deve essere una lista o una stringa")
        if not keys_list:
            raise ValueError("nessun tasto specificato")
        vks = [self._vk_for(k) for k in keys_list]
        if self.dry_run:
            self.log.append(f"keys({keys_list})")
            return
        keyup = self.win32con.KEYEVENTF_KEYUP
        for vk in vks:
            self.win32api.keybd_event(vk, 0, 0, 0)
            self._sleep(0.025)
        for vk in reversed(vks):
            self.win32api.keybd_event(vk, 0, keyup, 0)
            self._sleep(0.02)

    def _get_clipboard(self) -> Optional[str]:
        try:
            self.win32clipboard.OpenClipboard()
            try:
                if self.win32clipboard.IsClipboardFormatAvailable(self.win32con.CF_UNICODETEXT):
                    return self.win32clipboard.GetClipboardData(self.win32con.CF_UNICODETEXT)
            finally:
                self.win32clipboard.CloseClipboard()
        except Exception:
            return None
        return None

    def _set_clipboard(self, text: str) -> bool:
        try:
            self.win32clipboard.OpenClipboard()
            try:
                self.win32clipboard.EmptyClipboard()
                self.win32clipboard.SetClipboardText(text, self.win32con.CF_UNICODETEXT)
            finally:
                self.win32clipboard.CloseClipboard()
            return True
        except Exception:
            return False

    def type_text(self, text: str) -> None:
        text = str(text or "")
        if len(text) > MAX_TYPE_CHARS:
            raise ValueError(f"testo troppo lungo ({len(text)} > {MAX_TYPE_CHARS})")
        if self.dry_run:
            self.log.append(f"type({text!r})")
            return
        old = self._get_clipboard()
        if not self._set_clipboard(text):
            raise RuntimeError("impossibile accedere agli appunti per scrivere il testo")
        try:
            self._sleep(0.05)
            self.press_keys(["ctrl", "v"])
            # Lascia il tempo all'app (Notepad, dialoghi, browser) di leggere gli
            # appunti: ripristinare troppo presto faceva incollare il vecchio
            # contenuto al posto del testo appena copiato.
            self._sleep(1.0)
        finally:
            current = self._get_clipboard()
            if old is not None and current is not None and current.replace("\r\n", "\n") == text.replace("\r\n", "\n"):
                self._set_clipboard(old)

    def scroll(self, amount: int, x: Optional[int] = None, y: Optional[int] = None) -> None:
        amount = max(-30, min(30, int(amount)))
        if self.dry_run:
            self.log.append(f"scroll({amount},x={x},y={y})")
            return
        if x is not None and y is not None:
            self.move(x, y)
            self._sleep(0.04)
        notches = abs(amount)
        delta = 120 * (1 if amount > 0 else -1)
        for _ in range(notches):
            if _is_stop_requested():
                raise RuntimeError("STOP richiesto dall'utente durante lo scroll")
            if not _send_mouse(_MEF_WHEEL, data=delta):
                self.win32api.mouse_event(self.win32con.MOUSEEVENTF_WHEEL, 0, 0, delta, 0)
            self._sleep(0.03)

    def launch(self, app: str) -> str:
        key = str(app or "").strip().lower()
        if key not in LAUNCH_APPS:
            raise ValueError(f"app non ammessa: {app} (ammesse: {', '.join(sorted(LAUNCH_APPS))})")
        cmd = LAUNCH_APPS[key]
        if self.dry_run:
            self.log.append(f"launch({key})")
            return f"[dry-run] avvierei {cmd[0]}"
        exe = shutil.which(cmd[0]) or cmd[0]
        maximize = (key == "paint")
        if self._focus_existing_app_window(cmd[0], maximize=maximize):
            self.keep_foreground = cmd[0]
            time.sleep(0.35)
            return f"{cmd[0]} era gia' aperto: portata in primo piano la finestra esistente"
        try:
            subprocess.Popen([exe], close_fds=True)
        except Exception as exc:
            raise RuntimeError(f"impossibile avviare {cmd[0]}: {exc}") from exc
        deadline = time.time() + 3.5
        focused = False
        while time.time() < deadline:
            if _is_stop_requested():
                break
            time.sleep(0.25)
            if self._focus_existing_app_window(cmd[0], maximize=maximize):
                focused = True
                break
        if not focused:
            time.sleep(0.6)
        self.keep_foreground = cmd[0]
        return f"Avviato {cmd[0]}"

    def _focus_existing_app_window(self, exe_name: str, maximize: bool = False) -> bool:
        """Evita di aprire finestre duplicate (es. 3 Paint) portando in primo
        piano una finestra gia' aperta della stessa app. Se maximize=True la
        massimizza direttamente via Win32 (piu' affidabile di win+up)."""
        if self.dry_run or not IS_WINDOWS:
            return False
        target = os.path.basename(str(exe_name or "")).lower()
        hints = {
            "mspaint.exe": ("paint",),
            "notepad.exe": ("notepad", "blocco note"),
            "calc.exe": ("calcolatrice", "calculator"),
            "explorer.exe": ("esplora file", "esplora risorse", "explorer"),
        }.get(target, ())
        try:
            import win32gui
            import win32process
            import win32api
        except Exception:
            return False
        candidates: List[int] = []
        titled: List[int] = []

        def _cb(hwnd: int, _extra: Any) -> None:
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return
                title = str(win32gui.GetWindowText(hwnd) or "").strip()
                if not title:
                    return
                _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
                handle = win32api.OpenProcess(0x1000, False, pid)
                try:
                    path = str(win32process.GetModuleFileNameEx(handle, 0) or "")
                finally:
                    win32api.CloseHandle(handle)
                if os.path.basename(path).lower() != target:
                    return
                candidates.append(hwnd)
                low = title.lower()
                if not hints or any(h in low for h in hints):
                    titled.append(hwnd)
            except Exception:
                return

        try:
            win32gui.EnumWindows(_cb, None)
        except Exception:
            return False
        pool = titled or candidates
        if not pool:
            return False
        hwnd = pool[0]
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, 9)
            if maximize:
                win32gui.ShowWindow(hwnd, 3)
            fg = win32gui.GetForegroundWindow()
            if fg != hwnd:
                cur_tid = win32api.GetCurrentThreadId()
                fg_tid = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
                tgt_tid = win32process.GetWindowThreadProcessId(hwnd)[0]
                attached_fg = False
                attached_tgt = False
                try:
                    if fg_tid and fg_tid != cur_tid:
                        attached_fg = bool(win32process.AttachThreadInput(cur_tid, fg_tid, True))
                    if tgt_tid and tgt_tid != cur_tid:
                        attached_tgt = bool(win32process.AttachThreadInput(cur_tid, tgt_tid, True))
                    win32gui.BringWindowToTop(hwnd)
                    win32gui.SetForegroundWindow(hwnd)
                finally:
                    if attached_tgt:
                        win32process.AttachThreadInput(cur_tid, tgt_tid, False)
                    if attached_fg:
                        win32process.AttachThreadInput(cur_tid, fg_tid, False)
            else:
                win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return True

    def _ensure_keep_foreground(self) -> None:
        """Mantiene in primo piano l'app appena lanciata (es. Paint) anche se
        un'altra finestra prova a rubare il focus durante il disegno."""
        if self.dry_run or not IS_WINDOWS or not self.keep_foreground:
            return
        try:
            import win32gui
            import win32process
            import win32api
            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return
            _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
            handle = win32api.OpenProcess(0x1000, False, pid)
            try:
                path = str(win32process.GetModuleFileNameEx(handle, 0) or "")
            finally:
                win32api.CloseHandle(handle)
            if os.path.basename(path).lower() == os.path.basename(self.keep_foreground).lower():
                return
            self._focus_existing_app_window(
                self.keep_foreground,
                maximize=(os.path.basename(self.keep_foreground).lower() == "mspaint.exe"),
            )
            time.sleep(0.12)
        except Exception:
            return

    def execute(
        self,
        action: Dict[str, Any],
        sx: float = 1.0,
        sy: float = 1.0,
        bounds: Optional[Tuple[int, int]] = None,
    ) -> str:
        if _is_stop_requested():
            raise RuntimeError("STOP richiesto dall'utente")
        name = str(action.get("action") or "").strip().lower()
        if name in ("screenshot", "capture", "observe"):
            return "screenshot non richiesto: l'immagine aggiornata e' gia' allegata ad ogni step (azione ignorata)"
        if name not in ("launch", "wait", "done"):
            self._ensure_keep_foreground()
        if name in ("click", "right_click"):
            x, y = self._point(action.get("x"), action.get("y"), sx, sy)
            button = "right" if name == "right_click" else str(action.get("button") or "left")
            self.click(x, y, button)
            return f"click {button} in ({x},{y})"
        if name == "double_click":
            x, y = self._point(action.get("x"), action.get("y"), sx, sy)
            self.click(x, y, "left", clicks=2)
            return f"double_click in ({x},{y})"
        if name == "triple_click":
            x, y = self._point(action.get("x"), action.get("y"), sx, sy)
            self.click(x, y, "left", clicks=3)
            return f"triple_click in ({x},{y})"
        if name == "move":
            x, y = self._point(action.get("x"), action.get("y"), sx, sy)
            self.move(x, y)
            return f"move in ({x},{y})"
        if name == "drag":
            x1, y1 = self._point(action.get("from_x"), action.get("from_y"), sx, sy)
            x2, y2 = self._point(action.get("to_x"), action.get("to_y"), sx, sy)
            self.drag(x1, y1, x2, y2, float(action.get("duration") or 0.4))
            return f"drag ({x1},{y1}) -> ({x2},{y2})"
        if name in ("draw", "draw_many"):
            def _check_bounds(raw_pts: List[Any], label: str) -> None:
                if not bounds:
                    return
                mw, mh = int(bounds[0]), int(bounds[1])
                for p in raw_pts:
                    try:
                        px, py = float(p[0]), float(p[1])
                    except Exception:
                        continue
                    if px < -2 or py < -2 or px > mw + 2 or py > mh + 2:
                        raise ValueError(
                            f"{label}: punto [{px:g},{py:g}] fuori dallo screenshot allegato ({mw}x{mh}). "
                            f"Usa coordinate nell'immagine allegata (max x={mw - 1}, y={mh - 1}), "
                            "NON i pixel del canvas di Paint ne' dello schermo reale."
                        )

            if name == "draw":
                points = action.get("points")
                if not isinstance(points, list):
                    raise ValueError("draw: 'points' deve essere una lista di [x,y]")
                if len(points) > 400:
                    points = points[:400]
                raw_pts = [p for p in points if isinstance(p, (list, tuple)) and len(p) >= 2]
                _check_bounds(raw_pts, "draw")
                pts = [self._point(p[0], p[1], sx, sy) for p in raw_pts]
                self.draw_path(pts, float(action.get("duration") or 0.5))
                return f"draw {len(pts)} punti"
            paths = action.get("paths")
            if not isinstance(paths, list):
                raise ValueError("draw_many: 'paths' deve essere una lista di liste di punti")
            prepared: List[List[Tuple[int, int]]] = []
            for path in paths[:80]:
                if not isinstance(path, list) or len(path) < 2:
                    continue
                raw_pts = [p for p in path[:300] if isinstance(p, (list, tuple)) and len(p) >= 2]
                _check_bounds(raw_pts, "draw_many")
                pts = [self._point(p[0], p[1], sx, sy) for p in raw_pts]
                if len(pts) >= 2:
                    prepared.append(pts)
            total = 0
            done_paths = 0
            dur = float(action.get("duration") or 0.4)
            for pts in prepared:
                if _is_stop_requested():
                    raise RuntimeError("STOP richiesto dall'utente")
                self.draw_path(pts, dur)
                total += len(pts)
                done_paths += 1
                self._sleep(0.2)
            return f"draw_many: {done_paths} tratti, {total} punti"
        if name == "paint":
            ops = action.get("ops")
            if not isinstance(ops, list):
                raise ValueError("paint: 'ops' deve essere una lista di operazioni")
            if bounds:
                mw, mh = int(bounds[0]), int(bounds[1])
                for op in ops[:60]:
                    if not isinstance(op, dict):
                        continue
                    for key in ("x", "x1", "x2", "cx"):
                        if op.get(key) is not None:
                            try:
                                v = float(op[key])
                            except Exception:
                                continue
                            if v < -2 or v > mw + 2:
                                raise ValueError(f"paint: {key}={v:g} fuori dallo screenshot ({mw}x{mh})")
                    for key in ("y", "y1", "y2", "cy"):
                        if op.get(key) is not None:
                            try:
                                v = float(op[key])
                            except Exception:
                                continue
                            if v < -2 or v > mh + 2:
                                raise ValueError(f"paint: {key}={v:g} fuori dallo screenshot ({mw}x{mh})")
                    for p in (op.get("points") or [])[:200]:
                        if isinstance(p, (list, tuple)) and len(p) >= 2:
                            try:
                                px, py = float(p[0]), float(p[1])
                            except Exception:
                                continue
                            if px < -2 or py < -2 or px > mw + 2 or py > mh + 2:
                                raise ValueError(f"paint: punto [{px:g},{py:g}] fuori dallo screenshot ({mw}x{mh})")
            return self.paint_ops(ops, sx, sy)
        if name == "type":
            text = str(action.get("text") or "")
            self.type_text(text)
            return f"type: {len(text)} caratteri"
        if name == "key":
            keys = action.get("keys") if action.get("keys") is not None else action.get("key")
            if keys is None:
                raise ValueError("key: specifica 'keys' o 'key'")
            self.press_keys(keys)
            return f"key: {keys}"
        if name == "scroll":
            x = y = None
            if action.get("x") is not None and action.get("y") is not None:
                x, y = self._point(action.get("x"), action.get("y"), sx, sy)
            self.scroll(int(action.get("amount") or 0), x, y)
            return f"scroll {action.get('amount')}"
        if name == "wait":
            secs = max(0.05, min(10.0, float(action.get("seconds") or 0.5)))
            self._sleep(secs)
            return f"wait {secs}s"
        if name == "launch":
            return self.launch(str(action.get("app") or ""))
        raise ValueError(f"azione non supportata: {name or '(vuota)'}")


_L0_APP_ALIASES: Dict[str, str] = {
    "paint": "paint",
    "mspaint": "paint",
    "ms paint": "paint",
    "notepad": "notepad",
    "blocco note": "notepad",
    "notepad++": "notepad",
    "calcolatrice": "calc",
    "calculator": "calc",
    "calc": "calc",
    "explorer": "explorer",
    "esplora file": "explorer",
    "esplora risorse": "explorer",
}

_L0_OPEN_AND_TYPE_RE = re.compile(
    r"^(?:apri|apre|avvia|open|start|launch)\s+(.+?)\s+(?:e|and)\s+"
    r"(?:scrivi|digita|type|write|inserisci)\s*:?\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_L0_TYPE_IN_RE = re.compile(
    r"^(?:scrivi|digita|type|write)\s+(.+?)\s+(?:in|su|dentro|into)\s+(.+?)\s*\.?$",
    re.IGNORECASE | re.DOTALL,
)
_L0_OPEN_RE = re.compile(
    r"^(?:apri|apre|avvia|open|start|launch)\s+(.+?)\s*\.?$",
    re.IGNORECASE | re.DOTALL,
)
_L0_MAX_RE = re.compile(r"^(?:massimizza|maximize)\b.*$", re.IGNORECASE)
_L0_KEY_RE = re.compile(
    r"^(?:premi|press)\s+(?:i\s+tasti?\s+|keys?\s+)?([a-zA-Z0-9+ ]+?)\s*\.?$",
    re.IGNORECASE,
)
_L0_SCROLL_RE = re.compile(
    r"^(?:scorri|scrolla|scroll|vai)\s+(giu|giù|in\s+basso|down|su|in\s+alto|up)"
    r"(?:\s+di\s+(\d+))?\s*\.?$",
    re.IGNORECASE,
)
_L0_CLICK_RE = re.compile(
    r"^(?:clicca|click|fai\s+clic)\s+(\d{1,5})\s*[,; ]\s*(\d{1,5})\s*\.?$",
    re.IGNORECASE,
)
_L0_SIMPLE_KEYS: List[Tuple[str, List[str], str]] = [
    (r"^(?:copia|copia\s+(?:tutto|il\s+testo))(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "c"], "copia"),
    (r"^(?:incolla|incolla\s+(?:tutto|il\s+testo))(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "v"], "incolla"),
    (r"^(?:taglia|taglia\s+il\s+testo)(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "x"], "taglia"),
    (r"^(?:seleziona\s+tutto|seleziona\s+tutta\s+la\s+pagina)(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "a"], "seleziona tutto"),
    (r"^(?:salva|salva\s+il\s+file|salva\s+documento)(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "s"], "salva"),
    (r"^(?:annulla|torna\s+indietro|undo)(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "z"], "annulla"),
    (r"^(?:rifai|ripeti|redo)(?:\s+per\s+favore)?\s*\.?$", ["ctrl", "y"], "rifai"),
    (r"^(?:ingrandisci|zoom\s+avanti|zoom\s+in|aumenta\s+zoom)\s*\.?$", ["ctrl", "plus"], "zoom avanti"),
    (r"^(?:riduci|rimpicciolisci|zoom\s+indietro|zoom\s+out|diminuisci\s+zoom)\s*\.?$", ["ctrl", "minus"], "zoom indietro"),
    (r"^(?:nuova\s+scheda|nuovo\s+tab|apri\s+nuova\s+scheda)\s*\.?$", ["ctrl", "t"], "nuova scheda"),
    (r"^(?:prossima\s+scheda|scheda\s+successiva|tab\s+successivo|prossimo\s+tab)\s*\.?$", ["ctrl", "tab"], "scheda successiva"),
    (r"^(?:scheda\s+precedente|tab\s+precedente|scheda\s+prima)\s*\.?$", ["ctrl", "shift", "tab"], "scheda precedente"),
    (r"^(?:chiudi\s+scheda|chiudi\s+tab)\s*\.?$", ["ctrl", "w"], "chiudi scheda"),
    (r"^(?:chiudi\s+finestra|chiudi\s+la\s+finestra|chiudi\s+app)\s*\.?$", ["alt", "f4"], "chiudi finestra"),
    (r"^(?:vai\s+all['’]inizio|inizio\s+pagina|inizio\s+documento)\s*\.?$", ["ctrl", "home"], "vai all'inizio"),
    (r"^(?:vai\s+alla\s+fine|fine\s+pagina|fine\s+documento)\s*\.?$", ["ctrl", "end"], "vai alla fine"),
]


def _l0_resolve_app(raw: str) -> Optional[str]:
    key = str(raw or "").strip().strip("\"'").lower()
    key = re.sub(r"^(?:l'|il\s+|lo\s+|la\s+|the\s+|app\s+|programma\s+)", "", key).strip()
    return _L0_APP_ALIASES.get(key)


def _l0_parse_keys(raw: str) -> Optional[str]:
    txt = str(raw or "").strip().lower()
    if not txt:
        return None
    aliases = {
        "invio": "enter",
        "spazio": "space",
        "canc": "delete",
        "cancella": "delete",
        "backspace": "backspace",
        "barra spaziatrice": "space",
        "freccia su": "up",
        "freccia giu": "down",
        "freccia giù": "down",
        "freccia sinistra": "left",
        "freccia destra": "right",
    }
    if txt in aliases:
        return aliases[txt]
    if "+" in txt:
        parts = [p.strip() for p in txt.split("+") if p.strip()]
        parts = [aliases.get(p, p) for p in parts]
        return "+".join(parts)
    toks = txt.split()
    if len(toks) > 1:
        toks = [aliases.get(t, t) for t in toks]
        return "+".join(toks)
    return aliases.get(txt, txt)


def _l0_plan(goal: str) -> Optional[Dict[str, Any]]:
    """Pianifica una macro L0 deterministica senza eseguire nulla.
    Restituisce None se l'obiettivo non e' una macro sicura/riconosciuta."""
    g = str(goal or "").strip()
    if not g:
        return None
    actions: List[Dict[str, Any]] = []
    summary = ""
    text = ""
    app: Optional[str] = None

    m = _L0_OPEN_AND_TYPE_RE.match(g)
    if m:
        app = _l0_resolve_app(m.group(1))
        text = str(m.group(2) or "").strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
            text = text[1:-1]
    if app is None:
        m2 = _L0_TYPE_IN_RE.match(g)
        if m2:
            text = str(m2.group(1) or "").strip()
            app = _l0_resolve_app(m2.group(2))
    if app is None:
        m3 = _L0_OPEN_RE.match(g)
        if m3:
            app = _l0_resolve_app(m3.group(1))

    if app is not None:
        actions.append({"action": "launch", "app": app})
        if text:
            actions.append({"action": "wait", "seconds": 0.4})
            actions.append({"action": "key", "keys": ["win", "up"]})
            actions.append({"action": "wait", "seconds": 0.35})
            actions.append({"action": "type", "text": text})
            summary = f"L0: aperto {app} e scritto {len(text)} caratteri."
        else:
            summary = f"L0: aperto {app}."
        return {"actions": actions, "summary": summary}

    if _L0_MAX_RE.match(g):
        actions.append({"action": "key", "keys": ["win", "up"]})
        return {"actions": actions, "summary": "L0: finestra massimizzata."}

    mk = _L0_KEY_RE.match(g)
    if mk:
        keys = _l0_parse_keys(mk.group(1))
        if keys:
            return {
                "actions": [{"action": "key", "keys": keys}],
                "summary": f"L0: premuto {keys}.",
            }

    ms = _L0_SCROLL_RE.match(g)
    if ms:
        direction = ms.group(1).lower()
        down = direction in ("giu", "giù", "in basso", "down")
        count = 6
        if ms.group(2):
            try:
                count = max(1, min(20, int(ms.group(2))))
            except Exception:
                count = 6
        amount = -count if down else count
        label = "giù" if down else "su"
        return {
            "actions": [{"action": "scroll", "amount": amount}],
            "summary": f"L0: scroll {label} di {count} scatti.",
        }

    mc = _L0_CLICK_RE.match(g)
    if mc:
        return {
            "actions": [{"action": "click", "x": int(mc.group(1)), "y": int(mc.group(2))}],
            "summary": f"L0: cliccato ({mc.group(1)}, {mc.group(2)}).",
        }

    for pattern, keys, label in _L0_SIMPLE_KEYS:
        if re.match(pattern, g, re.IGNORECASE):
            return {
                "actions": [{"action": "key", "keys": list(keys)}],
                "summary": f"L0: {label} ({'+'.join(keys)}).",
            }
    return None


def _try_l0_macro(
    goal: str,
    controller: "ComputerController",
    execute_action: Optional[Callable[[Dict[str, Any], int], str]] = None,
) -> Optional[Dict[str, Any]]:
    """L0 deterministico: comandi semplici senza screenshot ne' VLM.
    Se ``execute_action`` e' fornito, ogni azione passa dal safety gate."""
    plan = _l0_plan(goal)
    if plan is None:
        return None
    actions = list(plan.get("actions") or [])
    summary = str(plan.get("summary") or "")
    parts: List[str] = []
    try:
        for idx, act in enumerate(actions):
            if execute_action is not None:
                r = execute_action(act, idx)
            else:
                r = controller.execute(act, sx=1.0, sy=1.0)
            parts.append(f"{idx + 1}) {r}")
            if idx < len(actions) - 1 and not controller.dry_run:
                time.sleep(0.08)
        joined = " | ".join(parts)
        blocked = any(
            ("BLOCCATO dal safety gate" in str(p)) or ("NON ESEGUITO:" in str(p))
            for p in parts
        )
        if blocked:
            return {
                "actions": actions,
                "result": joined,
                "summary": "",
                "error": True,
            }
        return {"actions": actions, "result": joined, "summary": summary}
    except Exception as exc:
        return {
            "actions": actions,
            "result": f"ERRORE macro L0: {exc}",
            "summary": "",
            "error": True,
        }


def run_computer_task(
    goal: str,
    max_steps: int = DEFAULT_MAX_STEPS,
    max_seconds: int = DEFAULT_MAX_SECONDS,
    dry_run: bool = False,
    references: Any = None,
    on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
    confirm_action: Optional[Callable[[Dict[str, Any], str], bool]] = None,
) -> str:
    """Loop autonomo osservazione -> decisione -> azione -> verifica."""
    goal = str(goal or "").strip()
    if not goal:
        return "ERROR: manca l'obiettivo da eseguire sul computer."
    if not IS_WINDOWS:
        return "ERROR: il controllo autonomo di schermo/mouse/tastiera e' disponibile solo su Windows."
    try:
        max_steps = int(max_steps)
    except Exception:
        max_steps = DEFAULT_MAX_STEPS
    max_steps = max(1, min(HARD_MAX_STEPS, max_steps))
    try:
        max_seconds = int(max_seconds)
    except Exception:
        max_seconds = DEFAULT_MAX_SECONDS
    max_seconds = max(10, min(HARD_MAX_SECONDS, max_seconds))

    _clear_stop_file()
    try:
        from pc_agent_widget import ensure_widget_running
        ensure_widget_running()
    except Exception:
        pass
    run_id = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    run_dir = SCRATCH_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    _set_active_run({
        "run_id": run_id,
        "goal": goal[:200],
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "step": 0,
        "max_steps": max_steps,
        "max_seconds": max_seconds,
        "run_dir": str(run_dir),
        "progress": "avvio...",
    })

    def _emit_progress(message: str, **extra: Any) -> None:
        _update_active_run(progress=message, **{k: v for k, v in extra.items() if k in ("step", "max_steps")})
        if on_progress is None:
            return
        try:
            on_progress({
                "type": "tool_progress",
                "name": "computer_control",
                "tool": "computer_control",
                "message": message,
                **extra,
            })
        except Exception:
            pass

    _emit_progress(f"computer_control avviato: {goal[:100]}")

    # Materiale di riferimento generico: immagini, PDF, documenti, audio, URL,
    # data URL o testo inline. Fail-open: eventuali problemi diventano note.
    reference_ctx = _load_reference_context(references, run_dir)
    reference_text = str(reference_ctx.get("text") or "").strip()
    reference_images = list(reference_ctx.get("images") or [])
    reference_summary = str(reference_ctx.get("summary") or "").strip()
    reference_warnings = list(reference_ctx.get("warnings") or [])
    system_prompt = _SYSTEM_INSTRUCTIONS
    if reference_text:
        system_prompt = _SYSTEM_INSTRUCTIONS + "\n\n" + reference_text

    controller = ComputerController(dry_run=dry_run)
    history: List[Dict[str, Any]] = []
    last_result = "Nessuna azione eseguita."
    final_summary = ""
    stopped_reason = ""
    start_t = time.time()
    final_path: Optional[Path] = None

    # Metriche di latenza (ispirate a OpenSkydive: routing e budget misurati).
    metrics = {
        "capture_sec": 0.0,
        "model_sec": 0.0,
        "model_calls": 0,
        "exec_sec": 0.0,
        "settle_sec": 0.0,
        "streamed_actions": 0,
    }

    # Anti-loop: impronta dello schermo + cronologia delle azioni recenti.
    prev_screen_sig: bytes = b""
    no_change_streak = 0
    prev_action_sig = ""
    blocked_same_streak = 0
    consecutive_same = 0
    recent_action_sigs: List[str] = []
    recent_sem_sigs: List[str] = []
    blocked_sem_blocks: Dict[str, int] = {}
    recovery_warning: str = ""
    advisor_calls = 0
    invalid_json_streak = 0
    pre_captured: Optional[Tuple[Any, bytes]] = None
    uia_available = _looks_like_uia_available()
    gate_log_path = run_dir / "safety.jsonl"
    launch_allow = set(_L0_APP_ALIASES.values()) | set(pc_action_gate.DEFAULT_LAUNCH_ALLOWLIST)

    def _execute_action_safe(
        act: Any,
        *,
        step_no: int,
        sx: float = 1.0,
        sy: float = 1.0,
        bounds: Optional[Tuple[int, int]] = None,
        uia_targets: Optional[List[Any]] = None,
        window_title: str = "",
    ) -> Tuple[str, bool]:
        """Valuta l'azione col safety gate e, se consentita, la esegue.
        Ritorna (esito, stop_after): stop_after=True se il batch/stream va fermato."""
        if _is_stop_requested():
            return "STOP utente", True
        try:
            gate_res = pc_action_gate.evaluate_action(
                act,
                window_title=window_title,
                targets=uia_targets,
                sx=sx,
                sy=sy,
                launch_allowlist=launch_allow,
            )
        except Exception as exc:
            gate_res = pc_action_gate.GateDecision(
                "deny", "gate_error", f"errore interno del safety gate: {exc}"
            )
        decision = gate_res.decision
        approved: Optional[bool] = None
        stop_after = decision in ("confirm", "deny")
        result_txt = ""
        if decision == "deny":
            result_txt = f"BLOCCATO dal safety gate ({gate_res.rule}): {gate_res.reason}"
        elif decision == "confirm":
            if dry_run:
                # dry_run non esegue nulla: niente richiesta di conferma reale.
                try:
                    result_txt = controller.execute(act, sx=sx, sy=sy, bounds=bounds)
                except Exception as exc:
                    result_txt = f"ERRORE esecuzione azione: {exc}"
            else:
                _emit_progress(
                    f"computer_control step {step_no}: conferma richiesta - {gate_res.reason}",
                    step=step_no,
                )
                approved = False
                if confirm_action is not None:
                    try:
                        approved = bool(confirm_action(act, gate_res.reason))
                    except Exception as exc:
                        approved = False
                        gate_res = pc_action_gate.GateDecision(
                            "confirm",
                            gate_res.rule,
                            f"{gate_res.reason} (canale conferma errore: {exc})",
                        )
                if approved:
                    try:
                        result_txt = controller.execute(act, sx=sx, sy=sy, bounds=bounds)
                    except Exception as exc:
                        result_txt = f"ERRORE esecuzione azione: {exc}"
                else:
                    result_txt = (
                        f"NON ESEGUITO: conferma utente negata o assente ({gate_res.reason})"
                    )
        else:
            try:
                result_txt = controller.execute(act, sx=sx, sy=sy, bounds=bounds)
            except Exception as exc:
                result_txt = f"ERRORE esecuzione azione: {exc}"
        try:
            with open(gate_log_path, "a", encoding="utf-8") as _gf:
                _gf.write(
                    json.dumps(
                        {
                            "step": step_no,
                            "action": act,
                            "decision": decision,
                            "rule": gate_res.rule,
                            "reason": gate_res.reason,
                            "approved": approved,
                            "dry_run": bool(dry_run),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        except Exception:
            pass
        return result_txt, stop_after

    # L0: macro deterministiche senza screenshot/VLM (saltate se ci sono riferimenti:
    # il testo/immagine deve essere letto dal modello, non digitato alla lettera).
    l0 = (
        None
        if reference_ctx.get("count")
        else _try_l0_macro(
            goal,
            controller,
            execute_action=lambda act, _idx: _execute_action_safe(
                act, step_no=0, window_title=_foreground_window_title()
            )[0],
        )
    )
    effective_max_steps = max_steps
    if l0 is not None:
        history.append({
            "step": 1,
            "action": {"l0_macro": l0.get("actions") or []},
            "result": str(l0.get("result") or ""),
        })
        last_result = str(l0.get("result") or "")
        if l0.get("error"):
            stopped_reason = "macro L0 fallita"
        else:
            final_summary = str(l0.get("summary") or "Obiettivo completato.")
        effective_max_steps = 0
        metrics["exec_sec"] += time.time() - start_t

    for step in range(1, effective_max_steps + 1):
        if _is_stop_requested():
            stopped_reason = "STOP richiesto dall'utente"
            break
        elapsed = time.time() - start_t
        remaining = int(max_seconds - elapsed)
        if remaining <= 0:
            stopped_reason = "tempo massimo esaurito"
            break

        _emit_progress(
            f"computer_control step {step}/{effective_max_steps}: osservo lo schermo...",
            step=step,
            max_steps=effective_max_steps,
        )
        t_cap = time.time()
        try:
            if pre_captured is not None:
                img, cur_screen_sig = pre_captured
                pre_captured = None
            else:
                img = ImageGrab.grab(all_screens=False)
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                cur_screen_sig = _screen_signature(img)
            shot_path = run_dir / f"step_{step:02d}.png"
            img.save(shot_path, format="PNG", compress_level=1)
            image_data_url, orig_w, orig_h, mod_w, mod_h = _prepare_model_image(img)
        except Exception as exc:
            return f"ERROR: cattura schermo fallita: {exc}"
        metrics["capture_sec"] += time.time() - t_cap
        sx = orig_w / float(mod_w or 1)
        sy = orig_h / float(mod_h or 1)

        screen_changed = True if not prev_screen_sig else _screen_changed(prev_screen_sig, cur_screen_sig)
        prev_screen_sig = cur_screen_sig
        no_change_streak = 0 if screen_changed else no_change_streak + 1
        if no_change_streak >= 12:
            stopped_reason = "loop rilevato: schermo invariato per 12 step consecutivi"
            break

        warning = recovery_warning
        recovery_warning = ""
        if no_change_streak >= 2:
            extra = (
                "lo schermo NON e' cambiato rispetto allo step precedente. "
                "Non ripetere la stessa azione: cambia strategia (es. clicca altrove, verifica la finestra attiva) "
                "oppure usa done se hai finito."
            )
            warning = f"{warning} {extra}".strip() if warning else extra

        window_title = _foreground_window_title()
        uia_txt = ""
        uia_hints: List[Any] = []
        if uia_available:
            try:
                hints = _uia_hints_for_step(window_title)
                uia_hints = list(hints or [])
                uia_txt = _format_uia_hints(uia_hints, orig_w, orig_h, mod_w, mod_h)
            except Exception:
                uia_txt = ""

        prompt = _build_instructions(
            goal=goal,
            step=step,
            max_steps=effective_max_steps,
            remaining_seconds=remaining,
            orig_w=orig_w,
            orig_h=orig_h,
            mod_w=mod_w,
            mod_h=mod_h,
            history=history,
            last_result=last_result,
            warning=warning,
            window_title=window_title,
            uia_txt=uia_txt,
            reference_note=reference_summary,
        )
        # Streaming dei comandi: ogni riga DSL completa viene eseguita subito,
        # passando comunque dal safety gate. Le righe JSON restano in attesa
        # della risposta completa come prima.
        stream_exec_results: List[Dict[str, Any]] = []
        stream_exec_parts: List[str] = []
        stream_exec_sec_box = [0.0]
        stream_stop_requested = False

        def _action_sink(act: Dict[str, Any]) -> bool:
            nonlocal stream_stop_requested
            if _is_stop_requested():
                stream_stop_requested = True
                return True
            if len(stream_exec_results) >= MAX_ACTIONS_PER_BATCH:
                return True
            t_sink = time.time()
            res_txt, stop_after = _execute_action_safe(
                act,
                step_no=step,
                sx=sx,
                sy=sy,
                bounds=(mod_w, mod_h),
                uia_targets=uia_hints,
                window_title=window_title,
            )
            stream_exec_sec_box[0] += time.time() - t_sink
            stream_exec_results.append({"action": act, "result": res_txt})
            stream_exec_parts.append(f"{len(stream_exec_results)}) {res_txt}")
            _emit_progress(
                f"computer_control step {step}/{effective_max_steps}: azione in streaming - {str(res_txt)[:100]}",
                step=step,
                max_steps=effective_max_steps,
            )
            if not dry_run and not stop_after:
                time.sleep(0.12)
            return stop_after

        t_model = time.time()
        decision = _ask_vision_model(
            prompt,
            image_data_url,
            shot_path,
            system_prompt=system_prompt,
            reference_images=reference_images,
            reference_text=reference_text,
            action_sink=_action_sink if COMPACT_STREAM_EXEC_ENABLED else None,
        )
        metrics["model_sec"] += time.time() - t_model
        metrics["model_calls"] += 1
        streamed_decision = bool(decision.get("_streamed"))
        if streamed_decision:
            # Il tempo di esecuzione delle azioni in streaming e' finito dentro
            # la chiamata al modello: lo spostiamo nella metrica corretta.
            _se = stream_exec_sec_box[0]
            metrics["model_sec"] = max(0.0, metrics["model_sec"] - _se)
            metrics["exec_sec"] += _se
            metrics["streamed_actions"] = int(metrics.get("streamed_actions") or 0) + len(stream_exec_results)

        if decision.get("_stopped") or _is_stop_requested():
            if stream_exec_results:
                last_result = " | ".join(stream_exec_parts)
                history.append({
                    "step": step,
                    "action": {"actions": [r["action"] for r in stream_exec_results], "streamed": True},
                    "result": last_result,
                })
            stopped_reason = "STOP richiesto dall'utente"
            break

        if decision.get("_error"):
            err_txt = str(decision.get("_error") or "")
            if "non JSON" in err_txt or "senza campo" in err_txt or "non valida" in err_txt:
                invalid_json_streak += 1
                last_result = (
                    f"ERRORE: {err_txt}. Rispondi SOLO con un'azione nel formato compatto "
                    "oppure con un oggetto JSON valido."
                )
                history.append({"step": step, "action": {"raw_error": err_txt}, "result": last_result})
                if invalid_json_streak >= 3:
                    stopped_reason = "loop rilevato: 3 risposte non valide consecutive dal modello"
                    break
                continue
            stopped_reason = f"errore modello: {err_txt}"
            break
        invalid_json_streak = 0

        action_name = str(decision.get("action") or "").strip().lower()
        if action_name == "done":
            final_summary = str(decision.get("summary") or decision.get("message") or "Obiettivo completato.").strip()
            final_path = shot_path
            history.append({"step": step, "action": decision, "result": "done"})
            break

        batch = decision.get("actions")
        has_streamed_exec = streamed_decision and bool(
            stream_exec_results or decision.get("_done_summary")
        )
        if not action_name and not (isinstance(batch, list) and batch) and not has_streamed_exec:
            last_result = f"ERRORE: azione mancante o non valida: {json.dumps(decision, ensure_ascii=False)[:220]}"
            invalid_json_streak += 1
            history.append({"step": step, "action": decision, "result": last_result})
            if invalid_json_streak >= 3:
                stopped_reason = "loop rilevato: 3 risposte non valide consecutive dal modello"
                break
            continue

        decision_preview = json.dumps(decision, ensure_ascii=False)
        if len(decision_preview) > 140:
            decision_preview = decision_preview[:137] + "..."
        _emit_progress(
            f"computer_control step {step}/{effective_max_steps}: azione {decision_preview}",
            step=step,
            max_steps=effective_max_steps,
        )
        decision_sig = json.dumps(decision, ensure_ascii=False, sort_keys=True)
        is_repeat = bool(prev_action_sig) and decision_sig == prev_action_sig

        # Loop guard immediato: azione identica ripetuta mentre lo schermo non cambia.
        if is_repeat and no_change_streak >= 1:
            blocked_same_streak += 1
            last_result = (
                "BLOCCO LOOP: la stessa azione non ha cambiato lo schermo. "
                "Non ripeterla: scegli un'azione diversa (es. clicca un altro punto, cambia finestra) "
                "oppure usa done se hai finito."
            )
            history.append({"step": step, "action": {"blocked_repeat": decision}, "result": last_result})
            if blocked_same_streak >= 2:
                stopped_reason = "loop rilevato: azione senza effetto ripetuta dopo il blocco"
                break
            continue
        blocked_same_streak = 0

        # Autocorrezione: rileva la stessa azione "semantica" ripetuta anche se
        # cambia solo la forma (key vs keys, wait di durata diversa, ecc.).
        sem_sig = _semantic_action_signature(decision)
        names_now = _decision_action_names(decision)
        has_type_now = "type" in names_now
        sem_repeats = recent_sem_sigs.count(sem_sig) if sem_sig else 0
        if sem_sig and sem_repeats >= 1 and (has_type_now or sem_repeats >= 2):
            blocks = blocked_sem_blocks.get(sem_sig, 0) + 1
            blocked_sem_blocks[sem_sig] = blocks
            recovery_warning = _build_recovery_message(decision, sem_repeats + 1)
            unstick_note = ""
            if blocks == 1 and has_type_now:
                # Sblocco deterministico: Esc chiude menu/popup e toglie la
                # selezione dell'intera pagina, poi il modello riparte pulito.
                try:
                    controller.execute({"action": "key", "key": "escape"})
                    time.sleep(0.45)
                    pre_captured = None
                    unstick_note = " [Sistema: ho premuto Esc per chiudere menu/popup e deselezionare.]"
                except Exception:
                    unstick_note = ""
            # Consulente API: dopo i tentativi automatici, chiede a un modello
            # API una diagnosi e un piano diverso. Non esegue azioni: il piano
            # torna al modello locale che riparte pulito.
            advisor_note = ""
            advisor_rescued = False
            if blocks >= 2 and advisor_calls < 2:
                advisor_calls += 1
                try:
                    import computer_advisor
                    adv = computer_advisor.advise_computer_agent(
                        goal,
                        history,
                        window_title=_foreground_window_title(),
                        last_result=last_result,
                        step=step,
                        max_steps=effective_max_steps,
                    )
                    if adv.get("ok"):
                        advice_txt = str(adv.get("advice") or "").strip()
                        advisor_note = " [CONSIGLIO AGENTE API] " + advice_txt
                        history.append({
                            "step": step,
                            "action": {"advisor_consulta": adv.get("model") or "api"},
                            "result": advice_txt[:600],
                        })
                        if blocks >= 3:
                            # Ultima spiaggia: il consulente ha fornito un
                            # piano nuovo, azzero il contatore di questo loop
                            # e lascio ripartire il modello locale.
                            blocked_sem_blocks[sem_sig] = 1
                            recent_sem_sigs = [s for s in recent_sem_sigs if s != sem_sig]
                            advisor_rescued = True
                            advisor_note += " [Sistema: riparto con il piano del consulente.]"
                    else:
                        advisor_note = f" [Consulente API non disponibile: {str(adv.get('error') or 'errore')[:160]}]"
                except Exception as exc:
                    advisor_note = f" [Consulente API errore: {type(exc).__name__}: {str(exc)[:140]}]"
            last_result = recovery_warning + unstick_note + advisor_note
            history.append({
                "step": step,
                "action": {"auto_correction_block": decision, "reason": "azione ripetuta senza effetto"},
                "result": last_result,
            })
            if blocks >= 3 and not advisor_rescued:
                stopped_reason = "loop bloccato: azione ripetuta 3 volte nonostante le autocorrezioni"
                break
            continue
        if sem_sig:
            recent_sem_sigs.append(sem_sig)
            recent_sem_sigs = recent_sem_sigs[-12:]

        consecutive_same = consecutive_same + 1 if is_repeat else 1
        prev_action_sig = decision_sig
        recent_action_sigs.append(decision_sig)
        recent_action_sigs = recent_action_sigs[-12:]
        if consecutive_same >= 4:
            stopped_reason = "loop rilevato: stessa azione ripetuta 4 volte"
            break
        if recent_action_sigs.count(decision_sig) >= 4:
            stopped_reason = "loop rilevato: azione ripetuta 4 volte nella cronologia recente"
            break
        # Cicli brevi tipo A-B-A-B-A-B oppure A-B-C-A-B-C: stessa sequenza
        # ripetuta 3 volte di fila, anche se lo schermo cambia (es. dialoghi
        # o animazioni che alterano i pixel e aggirano il controllo "schermo invariato").
        loop_cycle = 0
        for period in (2, 3, 4):
            if len(recent_action_sigs) >= period * 3:
                tail = recent_action_sigs[-period * 3:]
                if tail[:period] * 3 == tail:
                    loop_cycle = period
                    break
        if loop_cycle:
            stopped_reason = f"loop rilevato: sequenza di {loop_cycle} azioni ripetuta 3 volte"
            break

        t_exec = time.time()
        done_inside = False
        if streamed_decision:
            result_txt = (
                " | ".join(stream_exec_parts)
                if stream_exec_parts
                else "nessuna azione eseguita"
            )
            action_record = {
                "actions": [r["action"] for r in stream_exec_results],
                "streamed": True,
            }
            if decision.get("_done_summary"):
                done_inside = True
                final_summary = str(
                    decision.get("_done_summary") or "Obiettivo completato."
                ).strip()
        elif isinstance(batch, list) and batch:
            parts: List[str] = []
            for idx, act in enumerate(batch, start=1):
                if _is_stop_requested():
                    parts.append("STOP utente")
                    break
                if not isinstance(act, dict):
                    parts.append(f"{idx}) azione non valida")
                    continue
                if str(act.get("action") or "").strip().lower() == "done":
                    done_inside = True
                    final_summary = str(act.get("summary") or "Obiettivo completato.").strip()
                    break
                res_txt, stop_after = _execute_action_safe(
                    act,
                    step_no=step,
                    sx=sx,
                    sy=sy,
                    bounds=(mod_w, mod_h),
                    uia_targets=uia_hints,
                    window_title=window_title,
                )
                parts.append(f"{idx}) {res_txt}")
                if stop_after:
                    break
                if idx < len(batch) and not dry_run:
                    time.sleep(0.12)
            result_txt = " | ".join(parts) or "nessuna azione eseguita"
            action_record: Dict[str, Any] = {"actions": batch}
            if decision.get("_done_summary"):
                done_inside = True
                final_summary = str(decision.get("_done_summary") or "Obiettivo completato.").strip()
        else:
            res_txt, _stop_after = _execute_action_safe(
                decision,
                step_no=step,
                sx=sx,
                sy=sy,
                bounds=(mod_w, mod_h),
                uia_targets=uia_hints,
                window_title=window_title,
            )
            result_txt = res_txt
            action_record = decision
        if not streamed_decision:
            metrics["exec_sec"] += time.time() - t_exec

        last_result = result_txt
        _emit_progress(
            f"computer_control step {step}/{effective_max_steps}: eseguito - {str(result_txt)[:130]}",
            step=step,
            max_steps=effective_max_steps,
        )
        history.append({"step": step, "action": action_record, "result": result_txt})
        try:
            with open(run_dir / "actions.jsonl", "a", encoding="utf-8") as _f:
                _f.write(json.dumps({"step": step, "action": action_record, "result": str(result_txt)[:400]}, ensure_ascii=False) + "\n")
        except Exception:
            pass
        if done_inside:
            if not final_summary:
                final_summary = "Obiettivo completato."
            final_path = shot_path
            break

        # L1: attesa adattiva che la UI si stabilizzi; il frame stabile diventa
        # lo screenshot dello step successivo (una cattura in meno).
        if not dry_run and not _is_stop_requested():
            t_settle = time.time()
            try:
                settled_img, settled_sig, _st, _frames = _wait_for_ui_settle(prev_screen_sig)
                pre_captured = (settled_img, settled_sig)
            except Exception:
                pass
            metrics["settle_sec"] += time.time() - t_settle
    else:
        if l0 is None:
            stopped_reason = "raggiunto il numero massimo di step"

    if _is_stop_requested() and not stopped_reason:
        stopped_reason = "STOP richiesto dall'utente"

    if final_path is None:
        try:
            final_img = ImageGrab.grab(all_screens=False)
            if final_img.mode not in ("RGB", "L"):
                final_img = final_img.convert("RGB")
            final_path = run_dir / "final.png"
            final_path.save(final_path, format="PNG", compress_level=1)
        except Exception:
            final_path = None

    duration = time.time() - start_t
    done_ok = bool(final_summary)
    if not done_ok and not stopped_reason:
        stopped_reason = "obiettivo non completato"
    if not done_ok and stopped_reason and not final_summary:
        final_summary = f"Non completato: {stopped_reason}."

    _emit_progress(
        f"computer_control terminato: {'completato' if done_ok else (stopped_reason or 'non completato')} "
        f"({len(history)} step, {duration:.0f}s)"
    )
    status = "OK" if done_ok else "STOPPED"
    lines = [
        f"Status: {status}",
        f"Obiettivo: {goal}",
        f"Riepilogo: {final_summary}",
        f"Step eseguiti: {len(history)} (tempo {duration:.1f}s)",
    ]
    if metrics["model_calls"]:
        avg_model = metrics["model_sec"] / max(1, metrics["model_calls"])
        lines.append(
            f"Prestazioni: modello {metrics['model_sec']:.1f}s ({metrics['model_calls']} chiamate, "
            f"media {avg_model:.1f}s), cattura {metrics['capture_sec']:.1f}s, "
            f"azioni {metrics['exec_sec']:.1f}s, attesa UI {metrics['settle_sec']:.1f}s"
        )
    else:
        lines.append("Prestazioni: macro L0 senza modello.")
    if reference_summary:
        lines.append(f"Riferimenti usati: {reference_summary}")
    if reference_warnings:
        lines.append("Note riferimenti: " + "; ".join(str(w) for w in reference_warnings[:6]))
    if stopped_reason:
        lines.append(f"Motivo arresto: {stopped_reason}")
    if last_result and last_result != "Nessuna azione eseguita.":
        lines.append(f"Ultimo esito: {str(last_result)[:300]}")
    if final_path is not None and final_path.exists():
        try:
            rel_shot = final_path.relative_to(PROJECT_ROOT).as_posix()
            lines.append(f"URL screenshot finale: /api/workspace/raw/{rel_shot}")
            lines.append(
                "Per mostrare il risultato all'utente nella risposta finale, includi esattamente: "
                f"![Screenshot finale](/api/workspace/raw/{rel_shot})"
            )
        except Exception:
            pass
    lines.append("Azioni:")
    for item in history[-20:]:
        act = json.dumps(item.get("action") or {}, ensure_ascii=False)
        if len(act) > 220:
            act = act[:217] + "..."
        lines.append(f"- {item.get('step')}: {act} -> {str(item.get('result') or '')[:160]}")
    if dry_run and controller.log:
        lines.append("Esecuzioni simulate: " + "; ".join(controller.log[:20]))
    lines.append(
        "Metriche loop: " + json.dumps({k: round(v, 2) if isinstance(v, float) else v for k, v in metrics.items()}, ensure_ascii=False)
    )
    return "\n".join(lines)

def handle_computer_control(
    args: Dict[str, Any],
    on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
    confirm_action: Optional[Callable[[Dict[str, Any], str], bool]] = None,
) -> str:
    args = args or {}
    goal = str(args.get("goal") or args.get("task") or "").strip()
    max_steps = args.get("max_steps", DEFAULT_MAX_STEPS)
    max_seconds = args.get("max_seconds", DEFAULT_MAX_SECONDS)
    dry_run = bool(args.get("dry_run", False))
    references = (
        args.get("references")
        or args.get("reference")
        or args.get("reference_files")
        or args.get("attachments")
    )
    if not _TASK_LOCK.acquire(blocking=False):
        return (
            "ERROR: c'e' gia' un task computer_control in esecuzione. "
            "Attendi che finisca oppure fermalo con STOP prima di lanciarne un altro."
        )
    try:
        return run_computer_task(
            goal,
            max_steps=max_steps,
            max_seconds=max_seconds,
            dry_run=dry_run,
            references=references,
            on_progress=on_progress,
            confirm_action=confirm_action,
        )
    finally:
        _set_active_run(None)
        _TASK_LOCK.release()


def capture_screen_info() -> str:
    """Utility di verifica: cattura lo schermo e restituisce dimensioni e path."""
    img, path = capture_screen()
    return f"Screenshot {img.size[0]}x{img.size[1]} salvato in {path}"
