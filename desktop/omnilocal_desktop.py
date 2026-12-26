"""
OmniLocal AI — App Desktop Nativa per Windows (Edge WebView2 + System Tray + Alt+Spazio).

Caratteristiche:
- Finestra nativa Edge WebView2 (leggera, zero Chromium duplicato, usa WebView2 di Windows 10/11).
- Avvio automatico nascosto del backend FastAPI se non gia' attivo (nessuna finestra CMD nera).
- Iniezione automatica sicura del token API locale se presente in backend/config.json.
- System Tray nativa (minimizza alla chiusura, menu rapido, Avvio con Windows, STOP Agente PC).
- Scorciatoia globale Windows `Alt+Spazio` per mostrare/nascondere OmniLocal da qualunque app.
- Single-instance mutex Win32: un secondo avvio riporta in primo piano la finestra esistente.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("omnilocal.desktop")

APP_NAME = "OmniLocal AI"
DEFAULT_PORT = 8000
MUTEX_NAME = "Global\\OmniLocalDesktopSingleInstanceMutex_v1"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_REG_VALUE = "OmniLocalDesktop"

# Versione desktop: il build script genera `version.txt` e lo incorpora nell'exe.
# In sviluppo o senza file version.txt si usa questo fallback.
DESKTOP_VERSION = "0.0.0-dev"
VERSION_FILE_NAME = "version.txt"
WEBVIEW2_CLIENT_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_DOWNLOAD_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


# --- 1. Discovery cartella progetto & configurazione -------------------------

def resolve_project_root(start_dir: Optional[Path] = None) -> Optional[Path]:
    """Individua la root di `omnilocal.ai` (contenente `backend/main.py`)."""
    candidates = []
    env_root = os.environ.get("OMNILOCAL_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root))

    base = start_dir
    if base is None:
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path(__file__).resolve().parent

    # File opzionale accanto all'.exe se l'utente sposta l'.exe sul Desktop
    pointer_file = base / "omnilocal_root.txt"
    if pointer_file.is_file():
        try:
            txt = pointer_file.read_text(encoding="utf-8").strip()
            if txt:
                candidates.append(Path(txt))
        except Exception:
            pass

    candidates.extend([
        base,
        base.parent,
        base.parent.parent,
        base / "omnilocal.ai",
        Path.cwd(),
        Path.cwd() / "omnilocal.ai",
    ])

    seen = set()
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except Exception:
            continue
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        if (resolved / "backend" / "main.py").is_file():
            return resolved
    return None


def load_backend_config(project_root: Path) -> Dict[str, Any]:
    """Legge porta, host e api_token opzionale da `backend/config.json` (o `OMNILOCAL_DATA_DIR`)."""
    env_data = os.environ.get("OMNILOCAL_DATA_DIR", "").strip()
    cfg_candidates = []
    if env_data:
        cfg_candidates.append(Path(env_data) / "config.json")
    cfg_candidates.append(project_root / "backend" / "config.json")

    for cf in cfg_candidates:
        if cf.is_file():
            try:
                data = json.loads(cf.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


def resolve_server_endpoint(project_root: Path) -> Tuple[str, int, str]:
    """Restituisce `(base_url, port, api_token)` per collegarsi al backend locale."""
    cfg = load_backend_config(project_root)
    port = int(os.environ.get("OMNILOCAL_PORT") or cfg.get("server_port") or DEFAULT_PORT)
    api_token = str(os.environ.get("OMNILOCAL_API_TOKEN") or cfg.get("api_token") or "").strip()
    return f"http://127.0.0.1:{port}", port, api_token


def resolve_backend_python(project_root: Path) -> Optional[Path]:
    """Trova il Python del backend (`.venv` locale, python embeddable o sistema)."""
    candidates = [
        project_root / ".venv" / "Scripts" / "pythonw.exe",
        project_root / ".venv" / "Scripts" / "python.exe",
        project_root / "backend" / ".venv" / "Scripts" / "pythonw.exe",
        project_root / "backend" / ".venv" / "Scripts" / "python.exe",
        project_root / "python" / "pythonw.exe",
        project_root / "python" / "python.exe",
    ]
    for p in candidates:
        if p.is_file():
            return p
    if not getattr(sys, "frozen", False):
        return Path(sys.executable)
    import shutil
    found = shutil.which("pythonw") or shutil.which("python")
    return Path(found) if found else None


def build_backend_launch(
    project_root: Path,
    port: int,
    api_token: str = "",
) -> Optional[Tuple[List[str], Dict[str, str]]]:
    """Costruisce comando e ambiente per il backend locale, sicuro by default.

    Senza token API il backend resta su loopback; l'override insicuro non viene
    mai impostato automaticamente dal desktop.
    """
    py = resolve_backend_python(project_root)
    if not py:
        return None
    cfg = load_backend_config(project_root)
    env_token = str(os.environ.get("OMNILOCAL_API_TOKEN") or "").strip()
    cfg_token = str(cfg.get("api_token") or "").strip()
    has_token = bool(env_token or cfg_token or str(api_token or "").strip())
    configured_host = str(cfg.get("server_host") or "").strip()
    if has_token:
        host = configured_host or "0.0.0.0"
    else:
        host = "127.0.0.1"
    run_server = project_root / "backend" / "run_server.py"
    if run_server.is_file():
        cmd = [str(py), str(run_server), "--host", host, "--port", str(port)]
    else:
        cmd = [str(py), "-m", "uvicorn", "main:app", "--host", host, "--port", str(port)]
    env = dict(os.environ)
    env.pop("OMNILOCAL_INSECURE_LAN", None)
    env["PYTHONUNBUFFERED"] = "1"
    return cmd, env


def is_server_alive(base_url: str, timeout: float = 1.2) -> bool:
    try:
        req = urllib.request.Request(f"{base_url.rstrip('/')}/api/status", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def stop_pc_agent_remote(base_url: str, api_token: str = "") -> bool:
    """Invia segnale di STOP all'eventuale agente computer-use in corso."""
    try:
        headers = {"Content-Type": "application/json"}
        if api_token:
            headers["X-OmniLocal-Token"] = api_token
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/agent/tasks/computer_control",
            method="DELETE",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            return resp.status < 400
    except Exception:
        return False


# --- 2. Autostart Windows (HKCU Run registry) --------------------------------

def is_windows_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_REG_VALUE)
            return bool(str(val or "").strip())
    except Exception:
        return False


def set_windows_autostart(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" "{Path(__file__).resolve()}"'
                if getattr(sys, "frozen", False):
                    exe = f'"{exe}"'
                winreg.SetValueEx(key, RUN_REG_VALUE, 0, winreg.REG_SZ, f"{exe} --minimized")
            else:
                try:
                    winreg.DeleteValue(key, RUN_REG_VALUE)
                except FileNotFoundError:
                    pass
        return True
    except Exception as exc:
        logger.warning("Impossibile aggiornare avvio automatico Windows: %s", exc)
        return False


# --- 3. Persistenza geometria finestra ---------------------------------------

def _desktop_prefs_path() -> Path:
    appdata = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "OmniLocalDesktop"
    appdata.mkdir(parents=True, exist_ok=True)
    return appdata / "window_state.json"


def load_window_prefs() -> Dict[str, Any]:
    pf = _desktop_prefs_path()
    if pf.is_file():
        try:
            d = json.loads(pf.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"width": 1340, "height": 860}


def save_window_prefs(width: int, height: int) -> None:
    try:
        _desktop_prefs_path().write_text(
            json.dumps({"width": max(860, int(width)), "height": max(600, int(height))}, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


# --- 4. Splash screen HTML pulita (coerente col design OmniLocal) ------------

def build_splash_html(message: str = "Avvio motore OmniLocal AI...") -> str:
    return f"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8" />
<title>{APP_NAME}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center;
    background: #FBFBF8; color: #172F2D; font-family: "Segoe UI", system-ui, sans-serif;
    user-select: none;
  }}
  .card {{
    display: flex; flex-direction: column; align-items: center; gap: 14px;
    padding: 36px 44px; border-radius: 28px; background: #FFFFFF;
    border: 1px solid #DCE3DC; box-shadow: 0 10px 30px rgba(23,47,45,0.08);
    max-width: 440px; text-align: center;
  }}
  .dot-ring {{
    width: 56px; height: 56px; border-radius: 18px;
    background: linear-gradient(160deg, #145E50, #103E36);
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 6px 16px rgba(20,94,80,0.28);
  }}
  .spinner {{
    width: 26px; height: 26px; border: 3px solid rgba(255,255,255,0.28);
    border-top-color: #E29D57; border-radius: 50%; animation: spin 0.9s linear infinite;
  }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  h1 {{ font-size: 20px; font-weight: 700; letter-spacing: -0.02em; }}
  p {{ font-size: 13px; color: #4A615C; line-height: 1.5; }}
  .hint {{ font-size: 11px; color: #6B7E79; margin-top: 6px; }}
</style>
</head>
<body>
  <div class="card">
    <div class="dot-ring"><div class="spinner"></div></div>
    <h1>OmniLocal AI</h1>
    <p id="msg">{message}</p>
    <div class="hint">Alt + Spazio per mostrare o nascondere rapidamente</div>
  </div>
</body>
</html>"""


# --- 5. Gestore Backend (spawn nascosto + teardown pulito) -------------------

class BackendManager:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.base_url, self.port, self.api_token = resolve_server_endpoint(project_root)
        self.proc: Optional[subprocess.Popen] = None
        self.owned_by_desktop = False

    def ensure_running(self, wait_timeout_s: float = 35.0) -> Tuple[bool, str]:
        if is_server_alive(self.base_url):
            self.owned_by_desktop = False
            return True, "Connesso al server OmniLocal già attivo."

        launch = build_backend_launch(self.project_root, self.port, self.api_token)
        if not launch:
            return False, "Python backend (.venv) non trovato nella cartella di OmniLocal."
        cmd, env = launch

        log_dir = _desktop_prefs_path().parent
        log_file = open(log_dir / "backend_desktop.log", "a", encoding="utf-8", errors="replace")

        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(self.project_root / "backend"),
                env=env,
                stdout=log_file,
                stderr=log_file,
                creationflags=creation_flags,
            )
            self.owned_by_desktop = True
        except Exception as exc:
            return False, f"Impossibile avviare il server locale: {exc}"

        deadline = time.time() + wait_timeout_s
        while time.time() < deadline:
            if is_server_alive(self.base_url, timeout=1.0):
                return True, "Server locale pronto."
            if self.proc.poll() is not None:
                return False, f"Il server locale si è chiuso con codice {self.proc.returncode}. Controlla backend_desktop.log."
            time.sleep(0.45)

        return False, "Timeout durante l'avvio del server locale su " + self.base_url

    def restart(self) -> Tuple[bool, str]:
        self.stop_if_owned()
        time.sleep(0.5)
        return self.ensure_running()

    def stop_if_owned(self) -> None:
        if not self.owned_by_desktop or self.proc is None:
            return
        try:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=4.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        except Exception:
            pass
        self.proc = None
        self.owned_by_desktop = False


# --- 6. Win32 Single-Instance, DWM Titlebar Theme & Global Hotkey -----------

def _hex_to_colorref(hex_color: str) -> Optional[int]:
    """Converte `#RRGGBB` in Win32 COLORREF (`0x00BBGGRR`)."""
    s = (hex_color or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return None
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return (b << 16) | (g << 8) | r
    except ValueError:
        return None


def apply_windows_titlebar_theme(bg_hex: str, text_hex: str = "", is_dark: bool = False) -> bool:
    """Sincronizza il colore della titlebar Windows 11 (DWM) col tema attivo di OmniLocal."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        hwnd = user32.FindWindowW(None, APP_NAME)
        if not hwnd:
            return False
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        DWMWA_CAPTION_COLOR = 35
        DWMWA_TEXT_COLOR = 36

        dark_val = ctypes.c_int(1 if is_dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        bg_ref = _hex_to_colorref(bg_hex)
        if bg_ref is not None:
            c_bg = ctypes.c_uint(bg_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(c_bg), ctypes.sizeof(c_bg))

        fg_ref = _hex_to_colorref(text_hex)
        if fg_ref is not None:
            c_fg = ctypes.c_uint(fg_ref)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_TEXT_COLOR, ctypes.byref(c_fg), ctypes.sizeof(c_fg))
        return True
    except Exception:
        return False


class DesktopJsApi:
    """Bridge JS esposto come `window.pywebview.api` per sincronizzare la titlebar nativa."""

    def set_titlebar_theme(self, bg_hex: str, text_hex: str = "", is_dark: bool = False) -> bool:
        return apply_windows_titlebar_theme(bg_hex, text_hex, bool(is_dark))


def _acquire_single_instance_mutex() -> Optional[int]:
    if sys.platform != "win32":
        return 1
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        # Prova a portare in primo piano la finestra esistente
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, APP_NAME)
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
        return None
    return handle


def _start_global_hotkey_thread(on_toggle, stop_event: threading.Event) -> None:
    """Registra Alt+Spazio (MOD_ALT=0x0001, VK_SPACE=0x20) in un thread Win32 dedicato."""
    if sys.platform != "win32":
        return

    def _loop():
        user32 = ctypes.windll.user32
        MOD_ALT = 0x0001
        MOD_NOREPEAT = 0x4000
        VK_SPACE = 0x20
        WM_HOTKEY = 0x0312
        HOTKEY_ID = 1042

        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_ALT | MOD_NOREPEAT, VK_SPACE):
            logger.info("Scorciatoia Alt+Spazio già occupata da un'altra app.")
            return

        class MSG(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.c_void_p),
                ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint),
                ("pt_x", ctypes.c_long),
                ("pt_y", ctypes.c_long),
            ]

        msg = MSG()
        try:
            while not stop_event.is_set():
                # PeekMessage non bloccante così possiamo uscire pulitamente su stop_event
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        try:
                            on_toggle()
                        except Exception:
                            pass
                else:
                    time.sleep(0.06)
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    threading.Thread(target=_loop, daemon=True, name="omnilocal-hotkey").start()


# --- 7. Versione, WebView2 e Main Desktop App --------------------------------

def _read_bundled_version() -> str:
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / VERSION_FILE_NAME)
        try:
            candidates.append(Path(sys.executable).resolve().parent / VERSION_FILE_NAME)
        except Exception:
            pass
    candidates.append(Path(__file__).resolve().parent / VERSION_FILE_NAME)
    for path in candidates:
        try:
            if path.is_file():
                value = path.read_text(encoding="utf-8-sig").strip()
                if value:
                    return value
        except OSError:
            continue
    return ""


def get_app_version() -> str:
    """Restituisce la versione dell'exe (file `version.txt`) o il fallback di sviluppo."""
    env_version = os.environ.get("OMNILOCAL_DESKTOP_VERSION", "").strip()
    if env_version:
        return env_version
    return _read_bundled_version() or DESKTOP_VERSION


def _webview2_registry_locations(winreg):
    guid = WEBVIEW2_CLIENT_GUID
    return [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\ClientState\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\ClientState\{guid}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\ClientState\{guid}"),
    ]


def is_webview2_installed() -> bool:
    """Verifica il runtime WebView2 tramite registro Windows (stessa chiave di install.ps1)."""
    if sys.platform != "win32":
        return True
    try:
        import winreg
    except ImportError:
        return False
    for root, subkey in _webview2_registry_locations(winreg):
        try:
            with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ) as key:
                version, _ = winreg.QueryValueEx(key, "pv")
                version = str(version or "").strip()
                if version and version != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


def show_webview2_missing_message() -> None:
    """Mostra un messaggio nativo con link al bootstrapper Evergreen, senza crash."""
    text = (
        "OmniLocal AI richiede Microsoft Edge WebView2 Runtime.\n\n"
        "Installalo dal bootstrapper Evergreen:\n"
        f"{WEBVIEW2_DOWNLOAD_URL}\n\n"
        "Dopo l'installazione, riavvia OmniLocal AI.\n\n"
        "Vuoi aprire la pagina di download ora?"
    )
    if sys.platform == "win32":
        try:
            result = ctypes.windll.user32.MessageBoxW(0, text, APP_NAME, 0x04 | 0x40)
            if result == 6:  # IDYES
                webbrowser.open(WEBVIEW2_DOWNLOAD_URL)
            return
        except Exception:
            logger.exception("Impossibile mostrare il messaggio WebView2 mancante")
    logger.error("WebView2 Runtime non trovato: %s", WEBVIEW2_DOWNLOAD_URL)
    try:
        print(text, file=sys.stderr)
    except Exception:
        pass


def _print_version_and_exit() -> int:
    line = f"OmniLocal AI {get_app_version()}\n"
    try:
        if sys.stdout is not None:
            sys.stdout.write(line)
            sys.stdout.flush()
            return 0
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            ctypes.windll.kernel32.AttachConsole(-1)
            with open("CONOUT$", "w", encoding="utf-8") as out:
                out.write(line)
        except Exception:
            pass
    return 0


# --- 8. Main Desktop App (WebView2 + System Tray) ----------------------------

def _load_tray_icon_image():
    from PIL import Image
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "assets" / "omnilocal.png")
    candidates.append(Path(__file__).resolve().parent / "assets" / "omnilocal.png")
    for p in candidates:
        if p.is_file():
            try:
                return Image.open(p)
            except Exception:
                pass
    # Fallback generato in memoria
    from generate_icon import build_logo_image
    return build_logo_image(64)


def run_desktop_app() -> int:
    if "--version" in sys.argv:
        return _print_version_and_exit()

    if not is_webview2_installed():
        show_webview2_missing_message()
        return 1

    start_minimized = "--minimized" in sys.argv
    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        return 0

    project_root = resolve_project_root()
    if not project_root:
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(
                0,
                "Cartella backend di OmniLocal AI non trovata.\n"
                "Posiziona OmniLocal.exe nella cartella `omnilocal.ai` oppure crea un file `omnilocal_root.txt` con il percorso completo.",
                APP_NAME,
                0x10,
            )
        return 1

    import webview
    import pystray

    backend = BackendManager(project_root)
    prefs = load_window_prefs()
    stop_event = threading.Event()
    quitting = {"flag": False}
    visible = {"flag": not start_minimized}
    window_holder: Dict[str, Any] = {"win": None}

    def show_window():
        win = window_holder.get("win")
        if not win:
            return
        try:
            win.show()
            win.restore()
            visible["flag"] = True
        except Exception:
            pass

    def hide_window():
        win = window_holder.get("win")
        if not win:
            return
        try:
            win.hide()
            visible["flag"] = False
        except Exception:
            pass

    def toggle_window():
        if visible["flag"]:
            hide_window()
        else:
            show_window()

    def on_closing():
        if quitting["flag"]:
            win = window_holder.get("win")
            if win:
                try:
                    save_window_prefs(win.width, win.height)
                except Exception:
                    pass
            return True
        # Chiudere con la X minimizza nella System Tray invece di spegnere il server
        hide_window()
        return False

    js_api = DesktopJsApi()
    win = webview.create_window(
        APP_NAME,
        html=build_splash_html("Connessione al motore locale OmniLocal AI..."),
        width=int(prefs.get("width", 1340)),
        height=int(prefs.get("height", 860)),
        min_size=(820, 580),
        resizable=True,
        hidden=start_minimized,
        js_api=js_api,
    )
    window_holder["win"] = win
    win.events.closing += on_closing

    def _inject_token_and_load():
        ok, msg = backend.ensure_running()
        if not ok:
            try:
                win.load_html(build_splash_html(f"Errore avvio server: {msg}"))
            except Exception:
                pass
            return
        try:
            win.load_url(backend.base_url)
            def _on_loaded():
                try:
                    # Rimuove eventuali vecchi Service Worker PWA in cache WebView2 (che bloccherebbero gli aggiornamenti UI)
                    win.evaluate_js(
                        "(async function(){"
                        "  try {"
                        "    var hadSw = false;"
                        "    if ('serviceWorker' in navigator) {"
                        "      var regs = await navigator.serviceWorker.getRegistrations();"
                        "      if (regs && regs.length) { hadSw = true; await Promise.all(regs.map(function(r){ return r.unregister(); })); }"
                        "    }"
                        "    if ('caches' in window) {"
                        "      var keys = await caches.keys();"
                        "      var mine = keys.filter(function(k){ return k.indexOf('omnilocal') === 0; });"
                        "      if (mine.length) { hadSw = true; await Promise.all(mine.map(function(k){ return caches.delete(k); })); }"
                        "    }"
                        "    if (hadSw && !sessionStorage.getItem('ol_sw_purged')) {"
                        "      sessionStorage.setItem('ol_sw_purged', '1');"
                        "      location.reload();"
                        "      return;"
                        "    }"
                        "  } catch(e) {}"
                        "  var cs = getComputedStyle(document.documentElement);"
                        "  var bg = (cs.getPropertyValue('--ol-bg')||'').trim();"
                        "  var fg = (cs.getPropertyValue('--ol-text')||'').trim();"
                        "  var dk = document.documentElement.classList.contains('dark');"
                        "  if (window.pywebview && window.pywebview.api && bg) window.pywebview.api.set_titlebar_theme(bg, fg, dk);"
                        "})();"
                    )
                except Exception:
                    pass
                if backend.api_token:
                    try:
                        tok_js = json.dumps(backend.api_token)
                        win.evaluate_js(
                            f"if (!localStorage.getItem('omnilocal_api_token')) {{"
                            f"  localStorage.setItem('omnilocal_api_token', {tok_js});"
                            f"  location.reload();"
                            f"}}"
                        )
                    except Exception:
                        pass
            win.events.loaded += _on_loaded
        except Exception as exc:
            logger.error("Errore caricamento URL in WebView2: %s", exc)

    # System Tray Icon
    tray_ref: Dict[str, Any] = {"icon": None}

    def _on_quit(icon, _item):
        quitting["flag"] = True
        stop_event.set()
        try:
            icon.stop()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass
        backend.stop_if_owned()

    def _on_toggle_autostart(_icon, _item):
        set_windows_autostart(not is_windows_autostart_enabled())

    def _on_restart_backend(_icon, _item):
        def _bg():
            try:
                win.load_html(build_splash_html("Riavvio server locale OmniLocal AI..."))
            except Exception:
                pass
            ok, msg = backend.restart()
            if ok:
                win.load_url(backend.base_url)
            else:
                win.load_html(build_splash_html(f"Errore riavvio: {msg}"))
        threading.Thread(target=_bg, daemon=True).start()

    def _on_stop_agent(_icon, _item):
        threading.Thread(target=stop_pc_agent_remote, args=(backend.base_url, backend.api_token), daemon=True).start()

    def _on_reload_ui(_icon, _item):
        try:
            win.evaluate_js(
                "(async function(){"
                "  try {"
                "    if ('serviceWorker' in navigator) {"
                "      var regs = await navigator.serviceWorker.getRegistrations();"
                "      await Promise.all(regs.map(function(r){ return r.unregister(); }));"
                "    }"
                "    if ('caches' in window) {"
                "      var keys = await caches.keys();"
                "      await Promise.all(keys.map(function(k){ return caches.delete(k); }));"
                "    }"
                "  } catch(e) {}"
                "  location.reload();"
                "})();"
            )
        except Exception:
            try:
                win.load_url(backend.base_url)
            except Exception:
                pass

    menu = pystray.Menu(
        pystray.MenuItem("Apri OmniLocal AI", lambda i, it: show_window(), default=True),
        pystray.MenuItem("Mostra / Nascondi (Alt+Spazio)", lambda i, it: toggle_window()),
        pystray.MenuItem("Ricarica interfaccia", _on_reload_ui),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Apri nel Browser", lambda i, it: webbrowser.open(backend.base_url)),
        pystray.MenuItem("STOP Agente PC (emergenza)", _on_stop_agent),
        pystray.MenuItem("Riavvia Server Locale", _on_restart_backend),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Avvia con Windows",
            _on_toggle_autostart,
            checked=lambda _item: is_windows_autostart_enabled(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Esci da OmniLocal", _on_quit),
    )

    tray_icon = pystray.Icon("OmniLocalAI", _load_tray_icon_image(), APP_NAME, menu)
    tray_ref["icon"] = tray_icon

    def _start_backend_watchdog_thread():
        def _loop():
            consecutive_failures = 0
            while not stop_event.is_set() and not quitting["flag"]:
                if stop_event.wait(10.0):
                    break
                if quitting["flag"]:
                    break
                if is_server_alive(backend.base_url, timeout=2.5):
                    consecutive_failures = 0
                    continue
                consecutive_failures += 1
                if consecutive_failures < 2:
                    continue
                logger.warning("Server OmniLocal non raggiungibile su %s: riavvio automatico...", backend.base_url)
                ok, msg = backend.ensure_running(wait_timeout_s=35.0)
                if ok:
                    consecutive_failures = 0
                    logger.info("Server OmniLocal riavviato automaticamente: %s", msg)
                    try:
                        win.evaluate_js("window.dispatchEvent(new Event('online'));")
                    except Exception:
                        pass
                else:
                    logger.error("Riavvio automatico server fallito: %s", msg)
                    consecutive_failures = 0
        threading.Thread(target=_loop, daemon=True, name="omnilocal-backend-watchdog").start()

    def _on_webview_started():
        threading.Thread(target=_inject_token_and_load, daemon=True, name="omnilocal-boot").start()
        threading.Thread(target=tray_icon.run, daemon=True, name="omnilocal-tray").start()
        _start_global_hotkey_thread(toggle_window, stop_event)
        _start_backend_watchdog_thread()

    try:
        storage_dir = str(_desktop_prefs_path().parent / "webview2_profile")
        webview.start(
            _on_webview_started,
            gui="edgechromium",
            storage_path=storage_dir,
            private_mode=False,
        )
    finally:
        quitting["flag"] = True
        stop_event.set()
        try:
            tray_icon.stop()
        except Exception:
            pass
        backend.stop_if_owned()

    return 0


if __name__ == "__main__":
    raise SystemExit(run_desktop_app())
