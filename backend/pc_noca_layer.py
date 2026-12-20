"""
OmniLocal AI — NOCA-inspired Computer-Use Layer (Semantic UI Tree, Post-Action Assessor,
and Host-Side Credential Isolation).

Ispirato ai pattern architetturali di NVIDIA NOCA (Apache 2.0):
  1. Albero semantico OS (Windows UI Automation zero-dipendenze + fast-path `uiautomation`
     + fallback Linux AT-SPI) con ruoli (`Button`, `Edit`, `MenuItem`, `TabItem`, ...).
  2. Assessor deterministico post-azione: confronta finestra attiva, albero UI e firma
     visiva prima/dopo ogni step per rilevare click a vuoto o stagnazione.
  3. Isolamento credenziali lato host (`scrub_subprocess_env`): impedisce ai processi
     figli lanciati dagli agenti di leggere API key o token dalle variabili d'ambiente.
"""
from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

IS_WINDOWS = platform.system() == "Windows"
IS_LINUX = platform.system() == "Linux"

_INTERACTIVE_ROLES = {
    "Button",
    "Edit",
    "MenuItem",
    "TabItem",
    "CheckBox",
    "RadioButton",
    "ComboBox",
    "ListItem",
    "Hyperlink",
    "TreeItem",
    "Slider",
    "Document",
    "SplitButton",
}

_SENSITIVE_ENV_RE = re.compile(
    r"(?:^|_)(?:API_KEY|APIKEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE_KEY|ACCESS_KEY|AUTH_KEY|CLIENT_SECRET)$"
    r"|^(?:OPENAI|ANTHROPIC|GEMINI|GOOGLE_API|OPENROUTER|GROQ|DEEPSEEK|HF_TOKEN|HUGGING_FACE|OMNILOCAL_API|AWS_SECRET|AWS_SESSION|GH_TOKEN|GITHUB_TOKEN)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UIElement:
    role: str
    name: str
    cx: int
    cy: int
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    def as_legacy_tuple(self) -> Tuple[str, int, int]:
        label = f"[{self.role}] {self.name}" if self.role else self.name
        return (label[:44], self.cx, self.cy)


_PS_UIA_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$hwnd = [IntPtr]::new([Int64]__HWND__)
if ($hwnd -eq [IntPtr]::Zero) { '[]'; exit 0 }
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if ($null -eq $root) { '[]'; exit 0 }
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$queue = New-Object System.Collections.Queue
$queue.Enqueue(@($root, 0))
$out = New-Object System.Collections.ArrayList
$seen = 0
$maxEl = __MAX_ELEMENTS__
while ($queue.Count -gt 0 -and $out.Count -lt $maxEl -and $seen -lt 180) {
    $pair = $queue.Dequeue()
    $el = $pair[0]
    $depth = $pair[1]
    $seen++
    try {
        $name = ($el.Current.Name)
        if ($name) { $name = $name.Trim() }
        $ct = $el.Current.ControlType.ProgrammaticName
        if ($ct) { $ct = $ct -replace '^ControlType\.', '' }
        $rect = $el.Current.BoundingRectangle
        $off = $el.Current.IsOffscreen
        if (-not $off -and $name -and $rect.Width -gt 4 -and $rect.Height -gt 4 -and -not [double]::IsInfinity($rect.Left)) {
            $cx = [int][Math]::Round($rect.Left + $rect.Width / 2.0)
            $cy = [int][Math]::Round($rect.Top + $rect.Height / 2.0)
            [void]$out.Add(@{
                role = $ct
                name = if ($name.Length -gt 42) { $name.Substring(0, 42) } else { $name }
                cx = $cx
                cy = $cy
                left = [int][Math]::Round($rect.Left)
                top = [int][Math]::Round($rect.Top)
                right = [int][Math]::Round($rect.Right)
                bottom = [int][Math]::Round($rect.Bottom)
            })
        }
    } catch {}
    if ($depth -lt 4) {
        try {
            $child = $walker.GetFirstChild($el)
            $cCount = 0
            while ($null -ne $child -and $cCount -lt 22) {
                $queue.Enqueue(@($child, $depth + 1))
                $child = $walker.GetNextSibling($child)
                $cCount++
            }
        } catch {}
    }
}
if ($out.Count -eq 0) { '[]' } else { $out | ConvertTo-Json -Compress }
"""


class SemanticUITreeCache:
    """Cache breve con TTL + invalidazione immediata dopo ogni azione mutativa."""

    def __init__(self, ttl_sec: float = 2.0) -> None:
        self.ttl_sec = ttl_sec
        self._title: Optional[str] = None
        self._ts: float = 0.0
        self._elements: List[UIElement] = []

    def invalidate(self) -> None:
        self._title = None
        self._ts = 0.0
        self._elements = []

    def get_or_collect(self, title: str, max_elements: int = 35) -> List[UIElement]:
        now = time.monotonic()
        if (
            title
            and self._title == title
            and (now - self._ts) <= self.ttl_sec
            and self._elements
        ):
            return list(self._elements)
        els = collect_semantic_ui_tree(max_elements=max_elements)
        self._title = title
        self._ts = now
        self._elements = list(els)
        return els


def _collect_via_uiautomation_pkg(max_elements: int = 35) -> Optional[List[UIElement]]:
    """Fast-path se il pacchetto Python `uiautomation` e' installato."""
    if not IS_WINDOWS:
        return None
    try:
        import uiautomation as auto
    except Exception:
        return None
    elements: List[UIElement] = []
    try:
        root = auto.GetForegroundControl()
        queue: List[Tuple[Any, int]] = [(root, 0)]
        seen = 0
        while queue and len(elements) < max_elements and seen < 150:
            ctrl, depth = queue.pop(0)
            seen += 1
            try:
                name = str(getattr(ctrl, "Name", "") or "").strip()
                role_raw = str(getattr(ctrl, "ControlTypeName", "") or "")
                role = role_raw.replace("Control", "").strip()
                rect = ctrl.BoundingRectangle
                if name and rect and rect.width() > 4 and rect.height() > 4:
                    cx = int((rect.left + rect.right) // 2)
                    cy = int((rect.top + rect.bottom) // 2)
                    elements.append(
                        UIElement(
                            role=role,
                            name=name[:42],
                            cx=cx,
                            cy=cy,
                            left=int(rect.left),
                            top=int(rect.top),
                            right=int(rect.right),
                            bottom=int(rect.bottom),
                        )
                    )
            except Exception:
                pass
            if depth < 4:
                try:
                    for child in list(ctrl.GetChildren())[:20]:
                        queue.append((child, depth + 1))
                except Exception:
                    pass
    except Exception:
        return []
    return elements


def _collect_via_windows_dotnet(max_elements: int = 35, timeout_sec: float = 3.5) -> List[UIElement]:
    """Fallback zero-dipendenze su Windows tramite .NET UIAutomationClient (senza compilazione C#)."""
    if not IS_WINDOWS:
        return []
    try:
        import ctypes

        hwnd = int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        hwnd = 0
    if not hwnd:
        return []
    script = (
        _PS_UIA_SCRIPT
        .replace("__MAX_ELEMENTS__", str(max(5, int(max_elements))))
        .replace("__HWND__", str(hwnd))
    )
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            creationflags=creationflags,
        )
        raw = (res.stdout or "").strip()
        if not raw or not raw.startswith(("[", "{")):
            return []
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]
        if not isinstance(parsed, list):
            return []
        elements: List[UIElement] = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            elements.append(
                UIElement(
                    role=str(item.get("role") or "").strip(),
                    name=name[:42],
                    cx=int(item.get("cx") or 0),
                    cy=int(item.get("cy") or 0),
                    left=int(item.get("left") or 0),
                    top=int(item.get("top") or 0),
                    right=int(item.get("right") or 0),
                    bottom=int(item.get("bottom") or 0),
                )
            )
        return elements[:max_elements]
    except Exception:
        return []


def collect_semantic_ui_tree(max_elements: int = 35) -> List[UIElement]:
    """Raccoglie gli elementi semantici della finestra attiva (Windows UIA / fallback)."""
    if IS_WINDOWS:
        fast = _collect_via_uiautomation_pkg(max_elements=max_elements)
        if fast is not None:
            return fast
        return _collect_via_windows_dotnet(max_elements=max_elements)
    return []


def format_semantic_ui_tree(
    elements: List[UIElement],
    orig_w: int,
    orig_h: int,
    mod_w: int,
    mod_h: int,
    max_items: int = 28,
) -> str:
    """Formatta gli elementi UI scalati nello spazio immagine del modello Vision."""
    if not elements:
        return ""
    sx = mod_w / max(1, orig_w)
    sy = mod_h / max(1, orig_h)
    # Priorita' ai controlli interattivi rispetto ai puri contenitori/testi.
    ordered = sorted(
        elements,
        key=lambda e: (0 if e.role in _INTERACTIVE_ROLES else 1),
    )
    parts: List[str] = []
    for el in ordered[:max_items]:
        mx = int(round(el.cx * sx))
        my = int(round(el.cy * sy))
        tag = f"[{el.role}] " if el.role else ""
        parts.append(f"{tag}{el.name}@({mx},{my})")
    return " | ".join(parts)


def resolve_semantic_target(
    query: str,
    elements: Iterable[UIElement],
    role_hint: Optional[str] = None,
) -> Optional[UIElement]:
    """Trova il miglior elemento UI corrispondente a `query` (exact -> prefix -> substring)."""
    q = (query or "").strip().lower()
    if not q:
        return None
    role_q = (role_hint or "").strip().lower()
    best: Optional[Tuple[int, UIElement]] = None
    for el in elements:
        name_l = el.name.lower()
        role_l = el.role.lower()
        score = 0
        if name_l == q:
            score = 100
        elif name_l.startswith(q):
            score = 80
        elif q in name_l:
            score = 60
        else:
            continue
        if role_q and role_l == role_q:
            score += 20
        elif el.role in _INTERACTIVE_ROLES:
            score += 10
        if best is None or score > best[0]:
            best = (score, el)
    return best[1] if best else None


def ui_tree_fingerprint(elements: Iterable[UIElement]) -> str:
    """Impronta deterministica leggera dell'albero UI per l'Assessor post-azione."""
    items = [f"{e.role}:{e.name}:{e.cx // 16},{e.cy // 16}" for e in list(elements)[:25]]
    return "|".join(items)


class StepAssessor:
    """Assessor deterministico stile NOCA: verifica se lo step ha prodotto un effetto reale."""

    def __init__(self) -> None:
        self.prev_title: Optional[str] = None
        self.prev_ui_fp: Optional[str] = None
        self.no_effect_streak: int = 0

    def assess(
        self,
        *,
        window_title: str,
        screen_changed: bool,
        ui_elements: List[UIElement],
        last_action_summary: str = "",
    ) -> Dict[str, Any]:
        cur_fp = ui_tree_fingerprint(ui_elements)
        if self.prev_title is None:
            self.prev_title = window_title
            self.prev_ui_fp = cur_fp
            return {
                "status": "initial",
                "changed": True,
                "no_effect_streak": 0,
                "note": "",
            }

        win_changed = (window_title or "") != (self.prev_title or "")
        ui_changed = bool(cur_fp) and (cur_fp != (self.prev_ui_fp or ""))

        if win_changed:
            self.no_effect_streak = 0
            note = f"[ASSESSOR] Finestra attiva cambiata: '{self.prev_title}' -> '{window_title}'."
            status = "ok_window_changed"
            changed = True
        elif ui_changed:
            self.no_effect_streak = 0
            note = "[ASSESSOR] Albero UI aggiornato dopo l'ultima azione."
            status = "ok_ui_changed"
            changed = True
        elif screen_changed:
            self.no_effect_streak = 0
            note = ""
            status = "ok_visual_changed"
            changed = True
        else:
            self.no_effect_streak += 1
            status = "no_effect"
            changed = False
            act_hint = f" ({last_action_summary[:60]})" if last_action_summary else ""
            if self.no_effect_streak >= 2:
                note = (
                    f"[ASSESSOR] ATTENZIONE: nessun effetto visivo né nell'albero UI per "
                    f"{self.no_effect_streak} step consecutivi{act_hint}. "
                    "Non ripetere la stessa azione: usa una coordinata dell'albero UI [Role] Nome@(x,y), "
                    "una scorciatoia da tastiera o cambia strategia."
                )
            else:
                note = (
                    f"[ASSESSOR] L'ultima azione{act_hint} non ha cambiato la schermata né l'albero UI: "
                    "verifica il focus della finestra prima di ritentare."
                )

        self.prev_title = window_title
        self.prev_ui_fp = cur_fp
        return {
            "status": status,
            "changed": changed,
            "no_effect_streak": self.no_effect_streak,
            "note": note,
        }


def scrub_subprocess_env(
    env: Optional[Dict[str, str]] = None,
    *,
    extra_keep: Optional[Iterable[str]] = None,
) -> Dict[str, str]:
    """Isolamento credenziali stile NVIDIA OpenShell: rimuove API key e token dall'env
    dei sottoprocessi lanciati dagli agenti."""
    src = dict(os.environ if env is None else env)
    keep = {str(k).upper() for k in (extra_keep or ())}
    cleaned: Dict[str, str] = {}
    for k, v in src.items():
        if k.upper() in keep:
            cleaned[k] = v
            continue
        if _SENSITIVE_ENV_RE.search(k):
            continue
        cleaned[k] = v
    return cleaned
