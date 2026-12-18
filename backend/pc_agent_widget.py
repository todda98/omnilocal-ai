"""
OmniLocal AI - Widget desktop "PC Agent" (stile Skydive).

Piccola finestra sempre in primo piano con:
- stato del controllo computer (step/avanzamento) e pulsante STOP;
- chat integrata con "Omni" (conversazione dedicata "Omni - PC Agent"),
  cosi' si possono dare comandi a catena senza aprire il browser:
  "apri Paint e fai un quadrato", poi "ora apri il browser e cerca...".
- le azioni sensibili richieste da qui vengono approvate automaticamente
  (l'utente ha appena impartito il comando dal widget).

Viene avviata automaticamente dal server (main.py) e all'inizio di ogni task
computer_control; puo' anche essere lanciata a mano con avvia-widget-pc.bat.
Legge scratch/computer_agent/ACTIVE_RUN.json scritto da pc_computer_agent.py.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
SCRATCH_DIR = PROJECT_ROOT / "scratch" / "computer_agent"
RUN_FILE = SCRATCH_DIR / "ACTIVE_RUN.json"
STOP_FILE = SCRATCH_DIR / "STOP"
WIDGET_CHAT_FILE = SCRATCH_DIR / "WIDGET_CHAT.json"
MUTEX_NAME = "Local\\OmniLocal_PCAgent_Widget"
WIDGET_TITLE = "OmniLocal PC Agent"
IS_WINDOWS = os.name == "nt"
BASE_URL = os.environ.get("OMNILOCAL_URL", "http://localhost:8000").rstrip("/")
WIDGET_CHAT_TITLE = "Omni - PC Agent"
MUTATING_TOOLS_AUTO_APPROVE = {
    "computer_control",
    "run_command",
    "delegate_subagent",
    "web_search",
    "fetch_url",
    "browser_inspect",
    "program_factory_create",
    "program_factory_write_files",
}

# --- DPI awareness + mutex -----------------------------------------------------
if IS_WINDOWS:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def _mutex_already_exists() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenMutexW(0x00100000, False, MUTEX_NAME)  # SYNCHRONIZE
        if h:
            k32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def _pid_alive(pid: int) -> bool:
    if not IS_WINDOWS or not pid:
        return False
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong(0)
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    except Exception:
        return False


def _wts_session_connect_state(session_id: int) -> int | None:
    """Stato WTS della sessione: 0=Active (utente interattivo), 1=Connected, 4=Disconnected."""
    if not IS_WINDOWS:
        return None
    try:
        from ctypes import wintypes

        wtsapi = ctypes.windll.wtsapi32
        wtsapi.WTSQuerySessionInformationW.restype = wintypes.BOOL
        wtsapi.WTSQuerySessionInformationW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(wintypes.DWORD),
        ]
        buf = ctypes.c_void_p()
        nbytes = wintypes.DWORD(0)
        ok = wtsapi.WTSQuerySessionInformationW(
            None,
            wintypes.DWORD(int(session_id)),
            8,  # WTSConnectState
            ctypes.byref(buf),
            ctypes.byref(nbytes),
        )
        if not ok or not buf.value:
            return None
        try:
            return int(ctypes.cast(buf.value, ctypes.POINTER(wintypes.DWORD)).contents.value)
        finally:
            wtsapi.WTSFreeMemory.restype = None
            wtsapi.WTSFreeMemory.argtypes = [ctypes.c_void_p]
            wtsapi.WTSFreeMemory(buf)
    except Exception:
        return None


def widget_visible_in_current_session() -> bool:
    """True se una finestra tkinter avviata da questo processo puo' apparire sul desktop utente.

    Conta lo stato WTS della *propria* sessione: in RDP la sessione attiva e' quella
    RDP (es. 1), mentre WTSGetActiveConsoleSessionId puo' indicare la console (es. 2)
    che non e' quella dell'utente. In quel caso il controllo basato sulla sola
    console dava falso negativo e il widget non veniva mai aperto.
    """
    if not IS_WINDOWS:
        return False
    try:
        k32 = ctypes.windll.kernel32
        sid = ctypes.c_ulong(0)
        if not k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
            return True
        sid_val = int(sid.value)
        state = _wts_session_connect_state(sid_val)
        if state is not None:
            return state == 0  # WTSActive = sessione interattiva dell'utente
        k32.WTSGetActiveConsoleSessionId.restype = ctypes.c_ulong
        active = int(k32.WTSGetActiveConsoleSessionId())
        if active == 0xFFFFFFFF:
            return False
        return sid_val == active
    except Exception:
        return True


def _find_widget_window() -> int:
    if not IS_WINDOWS:
        return 0
    try:
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        return int(user32.FindWindowW(None, WIDGET_TITLE) or 0)
    except Exception:
        return 0


def _activate_widget_window(wait_s: float = 0.0) -> bool:
    """Porta in primo piano il widget esistente (utile se e' dietro al browser)."""
    if not IS_WINDOWS:
        return False
    deadline = time.time() + max(0.0, wait_s)
    while True:
        hwnd = _find_widget_window()
        if hwnd:
            try:
                user32 = ctypes.windll.user32
                user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
                user32.ShowWindow.restype = ctypes.c_int
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetWindowPos.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_uint,
                ]
                user32.SetWindowPos.restype = ctypes.c_int
                user32.SetWindowPos(
                    hwnd,
                    ctypes.c_void_p(-1),  # HWND_TOPMOST
                    0,
                    0,
                    0,
                    0,
                    0x0001 | 0x0002 | 0x0040,  # NOSIZE | NOMOVE | SHOWWINDOW
                )
                user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
                user32.SetForegroundWindow(hwnd)
                return True
            except Exception:
                return False
        if time.time() >= deadline:
            return False
        time.sleep(0.1)


def widget_is_running() -> bool:
    return _mutex_already_exists()


def ensure_widget_running() -> bool:
    """Avvia il widget (senza console) o riattiva quello gia' in esecuzione."""
    if not IS_WINDOWS:
        return False
    if _mutex_already_exists():
        return _activate_widget_window(wait_s=1.0)
    try:
        py = BACKEND_DIR.parent / ".venv" / "Scripts" / "pythonw.exe"
        if not py.exists():
            py = Path(sys.executable)
        creationflags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(
            [str(py), str(BACKEND_DIR / "pc_agent_widget.py")],
            cwd=str(BACKEND_DIR),
            creationflags=creationflags,
            close_fds=True,
        )
    except Exception:
        return False
    return _activate_widget_window(wait_s=3.0)


def _read_run() -> dict | None:
    try:
        if not RUN_FILE.exists():
            return None
        data = json.loads(RUN_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        pid = int(data.get("pid") or 0)
        if pid and pid == os.getpid():
            return data
        if pid and not _pid_alive(pid):
            return None
        age = time.time() - float(data.get("updated_ts") or 0)
        if not pid and age > 12:
            return None
        return data
    except Exception:
        return None


# --- Client HTTP verso il backend OmniLocal ------------------------------------
def _api_token() -> str:
    env_tok = os.environ.get("OMNILOCAL_API_TOKEN", "").strip()
    if env_tok:
        return env_tok
    try:
        cfg = json.loads((BACKEND_DIR / "config.json").read_text(encoding="utf-8"))
        return str(cfg.get("api_token") or "").strip()
    except Exception:
        return ""


def _api_request(method: str, path: str, payload: dict | None = None, timeout: float = 30.0) -> dict:
    url = BASE_URL + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    token = _api_token()
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw) if raw.strip() else {}


def _get_settings_safe() -> dict:
    try:
        return _api_request("GET", "/api/settings", timeout=10) or {}
    except Exception:
        return {}


def _load_widget_state() -> dict:
    try:
        if WIDGET_CHAT_FILE.exists():
            data = json.loads(WIDGET_CHAT_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_widget_state(state: dict) -> None:
    try:
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        tmp = WIDGET_CHAT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, WIDGET_CHAT_FILE)
    except Exception:
        pass


_ENSURE_LOCK = threading.Lock()


def ensure_widget_conversation() -> tuple[str | None, dict]:
    """Restituisce (conv_id, settings) della chat dedicata al widget."""
    with _ENSURE_LOCK:
        return _ensure_widget_conversation_unlocked()


def _ensure_widget_conversation_unlocked() -> tuple[str | None, dict]:
    settings = _get_settings_safe()
    model = str(settings.get("default_chat_model") or "Qwen3.8-27B-ABLITERATED-GGUF")
    state = _load_widget_state()
    cid = str(state.get("conv_id") or "").strip()
    if cid:
        try:
            conv = _api_request("GET", f"/api/conversations/{cid}", timeout=10)
            if conv and conv.get("id"):
                return cid, settings
        except Exception:
            cid = ""
    # Cerca una conversazione widget gia' esistente (es. stato perso).
    try:
        convs = _api_request("GET", "/api/conversations", timeout=10)
        if isinstance(convs, list):
            for c in convs:
                if isinstance(c, dict) and c.get("title") == WIDGET_CHAT_TITLE:
                    cid = str(c.get("id") or "").strip()
                    if cid:
                        _save_widget_state({"conv_id": cid})
                        return cid, settings
    except Exception:
        pass
    try:
        conv = _api_request("POST", "/api/conversations", {"title": WIDGET_CHAT_TITLE, "model": model}, timeout=15)
        cid = str((conv or {}).get("id") or "").strip() or None
        if cid:
            _save_widget_state({"conv_id": cid})
        return cid, settings
    except Exception:
        return None, settings


def stream_widget_chat(conv_id: str, message: str, settings: dict, pc_control: bool = True):
    """Generatore di eventi SSE JSON dalla chat del widget."""
    model = str(settings.get("default_chat_model") or "Qwen3.8-27B-ABLITERATED-GGUF")
    payload = {
        "message": message,
        "model": model,
        "web_search": str(settings.get("web_search", "on")).lower() == "on",
        "agent_mode": True,
        "agent_access_level": str(settings.get("agent_access_level") or "full"),
        "pc_control": bool(pc_control),
        "reasoning_effort": settings.get("reasoning_effort") or "low",
        "persona": "default",
        "voice_mode": False,
        "language": "it",
        "attachments": [],
    }
    url = BASE_URL + f"/api/conversations/{conv_id}/chat"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "text/event-stream")
    token = _api_token()
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=3600) as resp:
        while True:
            raw = resp.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data: "):
                continue
            payload_s = line[6:].strip()
            if not payload_s or payload_s == "[DONE]":
                continue
            try:
                yield json.loads(payload_s)
            except Exception:
                continue


def approve_call(call_id: str) -> bool:
    try:
        _api_request("POST", f"/api/agent/approve/{call_id}", {"approve": True, "session": False}, timeout=10)
        return True
    except Exception:
        return False


def deny_call(call_id: str) -> bool:
    try:
        _api_request("POST", f"/api/agent/approve/{call_id}", {"approve": False, "session": False}, timeout=10)
        return True
    except Exception:
        return False


def stop_computer_task() -> None:
    try:
        SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
        STOP_FILE.write_text("STOP richiesto dal widget PC Agent\n", encoding="utf-8")
    except Exception:
        pass
    try:
        _api_request("POST", "/api/agent/computer/stop", {}, timeout=10)
    except Exception:
        pass


# --- UI ------------------------------------------------------------------------
def main() -> None:
    if not IS_WINDOWS:
        return
    import tkinter as tk

    k32 = ctypes.windll.kernel32
    mutex = k32.CreateMutexW(None, False, MUTEX_NAME)
    if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return

    BG = "#F3F1EA"
    CARD = "#FFFFFF"
    DEEP = "#FBFAF7"
    TXT = "#18181B"
    MUTED = "#71717A"
    GREEN = "#059669"
    RED = "#DC2626"
    BLUE = "#2563EB"
    GRAY = "#A1A1AA"
    AMBER = "#D97706"
    BORDER = "#E4E0D7"
    SOFT = "#F3F1EA"

    root = tk.Tk()
    root.title(WIDGET_TITLE)
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=BG)
    W, H = 430, 540
    try:
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
    except Exception:
        sw, sh = 1920, 1080
    root.geometry(f"{W}x{H}+{max(0, sw - W - 18)}+{max(0, sh - H - 58)}")

    outer = tk.Frame(root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    outer.pack(fill="both", expand=True, padx=1, pady=1)

    header = tk.Frame(outer, bg=CARD)
    header.pack(fill="x", padx=14, pady=(10, 8))
    dot = tk.Label(header, text="●", fg=GRAY, bg=CARD, font=("Segoe UI", 11))
    dot.pack(side="left")
    title = tk.Label(header, text="OmniLocal PC Agent", fg=TXT, bg=CARD, font=("Segoe UI Semibold", 10))
    title.pack(side="left", padx=(5, 0))
    close_lbl = tk.Label(header, text="✕", fg=MUTED, bg=CARD, font=("Segoe UI", 10), cursor="hand2")
    close_lbl.pack(side="right")
    pc_btn = tk.Label(
        header, text="Controllo ON", fg="#047857", bg="#ECFDF5",
        font=("Segoe UI Semibold", 8), padx=8, pady=3, cursor="hand2",
    )
    pc_btn.pack(side="right", padx=(0, 10))

    tk.Frame(outer, bg=BORDER, height=1).pack(fill="x")

    status_lbl = tk.Label(outer, text="Pronto", fg=TXT, bg=CARD, font=("Segoe UI Semibold", 9), anchor="w")
    status_lbl.pack(fill="x", padx=14, pady=(9, 0))
    detail_lbl = tk.Label(outer, text="Nessun task in corso", fg=MUTED, bg=CARD, font=("Segoe UI", 8), anchor="w")
    detail_lbl.pack(fill="x", padx=14, pady=(0, 7))

    # --- Chat transcript -----------------------------------------------------
    chat_wrap = tk.Frame(outer, bg=BORDER)
    chat_wrap.pack(fill="both", expand=True, padx=14, pady=(0, 8))
    chat_box = tk.Text(
        chat_wrap, bg=DEEP, fg=TXT, insertbackground=TXT, relief="flat", bd=0,
        wrap="word", font=("Segoe UI", 9), padx=10, pady=8, height=14,
        highlightthickness=0, selectbackground="#DBEAFE", selectforeground=TXT,
    )
    chat_box.pack(fill="both", expand=True, padx=1, pady=1)
    chat_box.tag_configure("user", foreground="#2563EB", font=("Segoe UI Semibold", 9))
    chat_box.tag_configure("omni", foreground=TXT, font=("Segoe UI", 9))
    chat_box.tag_configure("muted", foreground="#71717A", font=("Segoe UI", 8))
    chat_box.tag_configure("err", foreground="#DC2626", font=("Segoe UI", 9))
    chat_box.tag_configure("md_bold", foreground=TXT, font=("Segoe UI Semibold", 9))
    chat_box.tag_configure("md_code", foreground="#B45309", font=("Consolas", 9))
    chat_box.configure(state="disabled")

    # --- Input ---------------------------------------------------------------
    input_row = tk.Frame(outer, bg=CARD)
    input_row.pack(fill="x", padx=14, pady=(0, 7))
    entry_wrap = tk.Frame(input_row, bg=CARD)
    entry_wrap.pack(side="left", fill="x", expand=True)
    entry = tk.Entry(
        entry_wrap, bg=DEEP, fg=TXT, insertbackground=TXT, relief="flat", bd=0,
        font=("Segoe UI", 10), highlightthickness=1, highlightbackground=BORDER,
        highlightcolor="#A1A1AA",
    )
    entry.pack(fill="x", expand=True, padx=1, pady=1, ipady=5)

    def _btn(parent, text, color, cmd, fg="white", **kw):
        b = tk.Label(parent, text=text, fg=fg, bg=color, font=("Segoe UI Semibold", 9),
                     padx=12, pady=5, cursor="hand2", **kw)
        b.bind("<Button-1>", lambda _e: cmd())
        return b

    btns = tk.Frame(outer, bg=CARD)
    btns.pack(fill="x", padx=14, pady=(0, 12))

    # --- Stato applicativo ---------------------------------------------------
    S = {
        "conv_id": None,
        "busy": False,
        "stop_clicked": False,
        "active": False,
        "history_started": False,
        "history_ready": False,
        "pc_control": True,
    }
    send_btn_holder: dict = {}

    md_state = {"active": False, "buf": ""}
    md_token_re = re.compile(r"\*\*(.+?)\*\*|`([^`\n]+)`", re.S)

    def _insert_md(text: str, base_tag: str) -> None:
        text = re.sub(r"(?m)^[ \t]{0,3}#{1,6}[ \t]*", "", str(text))
        pos = 0
        for m in md_token_re.finditer(text):
            if m.start() > pos:
                chat_box.insert("end", text[pos:m.start()], (base_tag,))
            if m.group(1) is not None:
                chat_box.insert("end", m.group(1), (base_tag, "md_bold"))
            else:
                chat_box.insert("end", m.group(2), (base_tag, "md_code"))
            pos = m.end()
        if pos < len(text):
            chat_box.insert("end", text[pos:], (base_tag,))

    def _chat_append(text: str, tag: str = "omni") -> None:
        try:
            chat_box.configure(state="normal")
            if tag == "omni":
                _insert_md(text, tag)
            else:
                chat_box.insert("end", text, (tag,))
            chat_box.see("end")
            chat_box.configure(state="disabled")
        except Exception:
            pass

    def _md_delta(delta: str) -> None:
        try:
            chat_box.configure(state="normal")
            if not md_state["active"]:
                chat_box.mark_set("md_start", "end-1c")
                chat_box.mark_gravity("md_start", "left")
                md_state["active"] = True
                md_state["buf"] = ""
            md_state["buf"] += delta
            chat_box.delete("md_start", "end")
            _insert_md(md_state["buf"], "omni")
            chat_box.see("end")
            chat_box.configure(state="disabled")
        except Exception:
            pass

    def _md_finalize() -> None:
        try:
            if md_state["active"]:
                chat_box.configure(state="normal")
                chat_box.delete("md_start", "end")
                _insert_md(md_state["buf"], "omni")
                chat_box.see("end")
                chat_box.mark_unset("md_start")
                chat_box.configure(state="disabled")
        except Exception:
            pass
        md_state["active"] = False
        md_state["buf"] = ""

    def _refresh_pc_toggle() -> None:
        try:
            if S["pc_control"]:
                pc_btn.configure(text="Controllo ON", fg="#047857", bg="#ECFDF5")
            else:
                pc_btn.configure(text="Controllo OFF", fg="#71717A", bg="#F3F1EA")
        except Exception:
            pass

    def _toggle_pc_control(_e=None) -> None:
        S["pc_control"] = not bool(S["pc_control"])
        _refresh_pc_toggle()

    def _set_status(text: str, color: str = TXT) -> None:
        try:
            status_lbl.configure(text=text, fg=color)
        except Exception:
            pass

    def _set_detail(text: str) -> None:
        if len(text) > 72:
            text = text[:69] + "..."
        try:
            detail_lbl.configure(text=text)
        except Exception:
            pass

    def _confirm_computer_action(call_id: str, ev: dict) -> None:
        """Chiede conferma nel widget per un'azione rischiosa di computer_control."""
        done = threading.Event()
        state = {"ok": False}
        dlg = None
        args = ev.get("arguments") or {}
        azione = args.get("azione")
        motivo = str(args.get("motivo") or "azione rischiosa")
        try:
            preview = json.dumps(azione, ensure_ascii=False)
        except Exception:
            preview = str(azione)
        if len(preview) > 180:
            preview = preview[:177] + "..."

        def _finish(ok: bool) -> None:
            if done.is_set():
                return
            state["ok"] = bool(ok)
            try:
                if dlg is not None:
                    dlg.destroy()
            except Exception:
                pass
            done.set()

        def _show() -> None:
            nonlocal dlg
            try:
                dlg = tk.Toplevel(root)
                dlg.title("Conferma azione PC")
                dlg.configure(bg=CARD)
                dlg.overrideredirect(True)
                dlg.attributes("-topmost", True)
                dlg.transient(root)
                wrap = tk.Frame(dlg, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
                wrap.pack(fill="both", expand=True)
                tk.Label(wrap, text="Conferma azione rischiosa", fg=TXT, bg=CARD,
                         font=("Segoe UI Semibold", 10), anchor="w").pack(fill="x", padx=14, pady=(12, 4))
                tk.Label(wrap, text=motivo, fg=TXT, bg=CARD, font=("Segoe UI", 9),
                         wraplength=360, justify="left", anchor="w").pack(fill="x", padx=14, pady=(0, 4))
                tk.Label(wrap, text=preview, fg=MUTED, bg=DEEP, font=("Consolas", 8),
                         wraplength=360, justify="left", anchor="w", padx=8, pady=6).pack(fill="x", padx=14, pady=(0, 8))
                row = tk.Frame(wrap, bg=CARD)
                row.pack(fill="x", padx=14, pady=(0, 12))
                deny_b = tk.Label(row, text="Blocca", fg=MUTED, bg=SOFT,
                                  font=("Segoe UI Semibold", 9), padx=12, pady=5, cursor="hand2")
                deny_b.pack(side="left")
                ok_b = tk.Label(row, text="Consenti", fg="white", bg=BLUE,
                                font=("Segoe UI Semibold", 9), padx=12, pady=5, cursor="hand2")
                ok_b.pack(side="right")
                ok_b.bind("<Button-1>", lambda _e: _finish(True))
                deny_b.bind("<Button-1>", lambda _e: _finish(False))
                dlg.bind("<Escape>", lambda _e: _finish(False))
                dlg.update_idletasks()
                dw = max(390, dlg.winfo_reqwidth())
                dh = dlg.winfo_reqheight()
                x = root.winfo_rootx() + max(0, (W - dw) // 2)
                y = root.winfo_rooty() + max(0, (540 - dh) // 2)
                dlg.geometry(f"{dw}x{dh}+{x}+{y}")
                dlg.grab_set()
                dlg.focus_force()
                _set_detail("In attesa di conferma...")
            except Exception:
                _finish(False)

        _set_detail("Conferma azione rischiosa...")
        root.after(0, _show)
        if not done.wait(timeout=120):
            try:
                root.after(0, lambda: _finish(False))
            except Exception:
                pass
            done.wait(timeout=2)
        if state["ok"]:
            if approve_call(call_id):
                root.after(0, lambda: _chat_append("  [azione rischiosa confermata dall'utente]\n", "muted"))
            else:
                root.after(0, lambda: _chat_append("  [conferma non registrata: azione bloccata]\n", "err"))
        else:
            deny_call(call_id)
            root.after(0, lambda: _chat_append("  [azione rischiosa bloccata]\n", "err"))

    def _refresh_input_state() -> None:
        locked = bool(S["busy"] or not S["history_ready"])
        try:
            sb = send_btn_holder.get("btn")
            if sb is not None:
                sb.configure(bg="#1d4ed8" if S["busy"] else BLUE, text="..." if S["busy"] else "Invia")
            entry.configure(state="disabled" if locked else "normal")
        except Exception:
            pass

    def _set_busy(busy: bool) -> None:
        S["busy"] = busy
        _refresh_input_state()

    # --- Caricamento storia recente -----------------------------------------
    def _load_history_worker() -> None:
        try:
            cid, settings = ensure_widget_conversation()
            S["conv_id"] = cid
            if not cid:
                return
            conv = _api_request("GET", f"/api/conversations/{cid}", timeout=15)
            msgs = conv.get("messages") if isinstance(conv, dict) else None
            if isinstance(msgs, list):
                usable = [m for m in msgs if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                          and str(m.get("content") or "").strip()]
                for m in usable[-6:]:
                    role = m.get("role")
                    content = str(m.get("content") or "").strip()
                    content = content.replace("\r", "")
                    if len(content) > 320:
                        content = content[:317] + "..."
                    def _show(role=role, content=content):
                        if role == "user":
                            _chat_append("Tu\n", "user")
                        else:
                            _chat_append("Omni\n", "user")
                        _chat_append(content + "\n\n", "omni")
                    root.after(0, _show)
        except Exception:
            pass
        finally:
            S["history_ready"] = True
            root.after(0, _refresh_input_state)

    # --- Invio messaggio -----------------------------------------------------
    def _auto_approve(call_id: str, tool: str) -> bool:
        if tool not in MUTATING_TOOLS_AUTO_APPROVE:
            return False
        if approve_call(call_id):
            root.after(0, lambda: _chat_append(f"  [azione automatica: {tool}]\n", "muted"))
            return True
        return False

    def _stream_worker(cid: str, settings: dict, message: str) -> None:
        got_text = False
        try:
            for ev in stream_widget_chat(cid, message, settings, bool(S.get("pc_control", True))):
                etype = ev.get("type")
                if etype == "content":
                    delta = str(ev.get("delta") or "")
                    if delta:
                        got_text = True
                        root.after(0, lambda d=delta: _md_delta(d))
                elif etype == "status":
                    msg = str(ev.get("message") or "")
                    if msg:
                        root.after(0, lambda m=msg: _set_detail(m))
                elif etype == "tool_progress":
                    msg = str(ev.get("message") or "")
                    if not msg:
                        name = ev.get("name") or "tool"
                        kb = (max(float(ev.get("total_chars") or 0), 0) / 1024.0)
                        msg = f"Generazione {name}" + (f" ({kb:.1f} KB)" if kb else "")
                    if msg:
                        root.after(0, lambda m=msg: _set_detail(m))
                elif etype == "tool_call":
                    tool_name = str(ev.get("name") or "tool")
                    root.after(0, _md_finalize)
                    root.after(0, lambda t=tool_name: _chat_append(f"  [tool: {t}]\n", "muted"))
                elif etype == "tool_approval_required":
                    call_id = str(ev.get("call_id") or "")
                    tool_name = str(ev.get("tool") or ev.get("name") or "tool")
                    root.after(0, _md_finalize)
                    if call_id and tool_name == "computer_action":
                        # Azione rischiosa di computer_control: il widget non
                        # auto-approva mai, chiede conferma esplicita all'utente.
                        _confirm_computer_action(call_id, ev)
                    elif call_id and not _auto_approve(call_id, tool_name):
                        root.after(0, lambda t=tool_name, c=call_id: _chat_append(
                            f"  [serve approvazione per {t} ({c})]\n", "err"))
                elif etype == "tool_result":
                    if ev.get("ok") is False:
                        preview = str(ev.get("result") or "")[:120]
                        root.after(0, _md_finalize)
                        root.after(0, lambda p=preview: _chat_append(f"  [errore tool] {p}\n", "err"))
                elif etype == "error":
                    err = str(ev.get("error") or "Errore")
                    root.after(0, _md_finalize)
                    root.after(0, lambda e=err: _chat_append(f"\n⚠ {e}\n", "err"))
                elif etype == "done":
                    full = str(ev.get("content") or "")
                    root.after(0, _md_finalize)
                    if full and not got_text:
                        root.after(0, lambda f=full: _chat_append(f, "omni"))
                    break
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            root.after(0, lambda e=err: _chat_append(f"\n⚠ {e}\n", "err"))
        finally:
            def _finish():
                _md_finalize()
                _chat_append("\n\n", "omni")
                _set_busy(False)
                if not S["active"] and not S["stop_clicked"]:
                    _set_status("Pronto", TXT)
                S["stop_clicked"] = False
                try:
                    entry.focus_set()
                except Exception:
                    pass
            root.after(0, _finish)

    def _send_current() -> None:
        if S["busy"] or not S["history_ready"]:
            return
        try:
            text = entry.get().strip()
        except Exception:
            return
        if not text:
            return
        try:
            entry.delete(0, "end")
        except Exception:
            pass
        _chat_append("Tu\n", "user")
        _chat_append(text + "\n", "omni")
        _chat_append("Omni\n", "user")
        _set_busy(True)
        _set_status("Sto rispondendo...", TXT)
        S["stop_clicked"] = False

        def worker():
            try:
                cid = S.get("conv_id")
                settings = None
                if not cid:
                    cid, settings = ensure_widget_conversation()
                    S["conv_id"] = cid
                if not cid:
                    raise RuntimeError("backend non raggiungibile o conversazione non creata")
                if settings is None:
                    settings = _get_settings_safe()
                _stream_worker(cid, settings, text)
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"
                root.after(0, lambda e=err: _chat_append(f"\n⚠ {e}\n", "err"))
                root.after(0, lambda: _chat_append("\n", "omni"))
                root.after(0, lambda: _set_busy(False))
                root.after(0, lambda: _set_status("Pronto", TXT))

        threading.Thread(target=worker, daemon=True).start()

    send_btn = _btn(input_row, "Invia", BLUE, _send_current)
    send_btn.pack(side="left", padx=(6, 0))
    send_btn_holder["btn"] = send_btn

    entry.bind("<Return>", lambda _e: _send_current())

    def _stop():
        S["stop_clicked"] = True
        _set_status("STOP richiesto...", RED)
        _set_detail("Interruzione del task in corso...")
        threading.Thread(target=stop_computer_task, daemon=True).start()

    def _open_chat():
        def worker():
            cid = S.get("conv_id")
            if not cid:
                cid, _settings = ensure_widget_conversation()
                S["conv_id"] = cid
            url = f"{BASE_URL}/?detached=1&conv={cid}" if cid else f"{BASE_URL}/"
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    stop_btn = _btn(btns, "STOP", RED, _stop)
    stop_btn.pack(side="left")
    chat_btn = _btn(btns, "Apri chat", SOFT, _open_chat, fg=TXT)
    chat_btn.pack(side="left", padx=(8, 0))
    pc_btn.bind("<Button-1>", _toggle_pc_control)
    _refresh_pc_toggle()

    # Drag finestra
    drag = {"x": 0, "y": 0}

    def _start_drag(e):
        drag["x"], drag["y"] = e.x, e.y

    def _on_drag(e):
        root.geometry(f"+{root.winfo_x() + e.x - drag['x']}+{root.winfo_y() + e.y - drag['y']}")

    for w in (header, title, dot):
        w.bind("<Button-1>", _start_drag)
        w.bind("<B1-Motion>", _on_drag)

    # --- Poll stato task computer_control ------------------------------------
    def _poll():
        info = _read_run()
        if info:
            S["active"] = True
            step = info.get("step")
            max_steps = info.get("max_steps")
            st = "In azione"
            if step is not None and max_steps:
                st += f" · step {step}/{max_steps}"
            if S["stop_clicked"]:
                st = "STOP richiesto..."
            if not S["busy"]:
                _set_status(st, TXT)
            dot.configure(fg=GREEN if not S["stop_clicked"] else AMBER)
            goal = str(info.get("goal") or "").strip()
            prog = str(info.get("progress") or "").strip()
            _set_detail(prog or goal or "Task in corso")
        else:
            S["active"] = False
            if not S["busy"]:
                dot.configure(fg=GRAY)
                _set_status("Pronto", TXT)
                _set_detail("Nessun task in corso")
                S["stop_clicked"] = False
        root.after(300, _poll)

    def _on_close():
        try:
            root.destroy()
        except Exception:
            pass

    close_lbl.bind("<Button-1>", lambda _e: _on_close())

    _refresh_input_state()
    if not S["history_started"]:
        S["history_started"] = True
        threading.Thread(target=_load_history_worker, daemon=True).start()

    # Hook di test (solo se richiesto via variabile d'ambiente)
    test_msg = os.environ.get("OMNILOCAL_WIDGET_TEST_MSG", "").strip()
    if test_msg:
        def _inject():
            try:
                entry.insert(0, test_msg)
                _send_current()
            except Exception:
                pass
        root.after(1800, _inject)

    entry.focus_set()
    root.after(150, _poll)
    root.mainloop()


if __name__ == "__main__":
    main()
