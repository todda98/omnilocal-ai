"""
OmniLocal AI - Motore Clean-Room di Estensioni: Skills (SKILL.md), Regole (AGENTS.md),
Hooks di ciclo di vita (hooks.json) e Plugin Manager unificato (plugin.json).

Progettato secondo standard aperti (Agent Skills SKILL.md, AGENTS.md, mcp_config.json):
- Progressive Disclosure: nel system prompt entrano solo nome + descrizione delle skill;
  il contenuto completo viene letto on-demand tramite il tool `read_skill`.
- Deduplicazione per percorso canonico delle regole gerarchiche (workspace -> globale -> plugin).
- Hooks pre_tool / post_tool / on_message con supporto block / warn / log / command.
- Plugin come bundle attivabili/disattivabili in un click.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import config

logger = logging.getLogger("omnilocal.extensions")

_SAFE_SLUG_RE = re.compile(r"[^a-z0-9\-_]+")


def _slugify(raw: str, fallback: str = "item") -> str:
    s = _SAFE_SLUG_RE.sub("-", (raw or "").strip().lower()).strip("-_")
    return (s[:48] or fallback)


def _resolve_safe_child(parent: Path, raw_name: str, *, slugify: bool = True) -> Optional[Tuple[str, Path]]:
    """Risolve un figlio diretto e sicuro di `parent`, bloccando `.` / `..` e path traversal."""
    val = str(raw_name or "").strip()
    if not val or val in (".", "..") or "/" in val or "\\" in val:
        return None
    clean = _slugify(val, "") if slugify else Path(val).name
    if not clean or clean in (".", "..") or "/" in clean or "\\" in clean:
        return None
    parent_resolved = parent.resolve()
    target = (parent_resolved / clean).resolve()
    if target.parent != parent_resolved:
        return None
    return clean, target


def get_extensions_root() -> Path:
    """Cartella persistente delle estensioni (rispetta OMNILOCAL_DATA_DIR)."""
    env_dir = os.environ.get("OMNILOCAL_DATA_DIR", "").strip()
    base = Path(env_dir) if env_dir else Path(config.DATA_DIR)
    root = base / "extensions"
    for sub in ("skills", "rules", "plugins"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def _state_file() -> Path:
    return get_extensions_root() / "extensions_state.json"


def _hooks_file() -> Path:
    return get_extensions_root() / "hooks.json"


def load_extensions_state() -> Dict[str, Any]:
    sf = _state_file()
    if sf.is_file():
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"disabled_plugins": [], "disabled_skills": [], "disabled_rules": [], "disabled_hooks": []}


def save_extensions_state(state: Dict[str, Any]) -> None:
    sf = _state_file()
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


# --- Frontmatter YAML leggero (zero dipendenze esterne) ----------------------

def parse_markdown_frontmatter(raw_text: str) -> Tuple[Dict[str, Any], str]:
    """Estrae frontmatter YAML semplice (--- ... ---) e corpo markdown."""
    text = raw_text or ""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for idx in range(1, min(len(lines), 80)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text
    meta: Dict[str, Any] = {}
    cur_key: Optional[str] = None
    cur_buf: List[str] = []

    def _flush() -> None:
        nonlocal cur_key, cur_buf
        if cur_key is not None:
            meta[cur_key] = " ".join(x.strip() for x in cur_buf if x.strip()).strip()
            cur_key = None
            cur_buf = []

    for ln in lines[1:end_idx]:
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if cur_key is not None and (ln.startswith("  ") or ln.startswith("\t")):
            cur_buf.append(ln.strip())
            continue
        _flush()
        if ":" in ln:
            k, v = ln.split(":", 1)
            k = k.strip()
            v = v.strip()
            if v in (">-", ">", "|", "|-"):
                cur_key = k
                cur_buf = []
            elif v.startswith("[") and v.endswith("]"):
                items = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
                meta[k] = items
            else:
                meta[k] = v.strip("'\"")
    _flush()
    body = "\n".join(lines[end_idx + 1:]).lstrip("\r\n")
    return meta, body


def render_skill_markdown(name: str, description: str, body: str, tags: Optional[List[str]] = None) -> str:
    clean_name = _slugify(name, "custom-skill")
    clean_desc = (description or "").replace("\n", " ").strip()
    lines = ["---", f"name: {clean_name}", f"description: {clean_desc}"]
    if tags:
        clean_tags = [str(t).strip() for t in tags if str(t).strip()]
        if clean_tags:
            lines.append(f"tags: [{', '.join(clean_tags)}]")
    lines.append("---")
    lines.append("")
    lines.append((body or "").strip())
    lines.append("")
    return "\n".join(lines)


# --- Starter Plugins (1-click install, 100% locali/offline) ------------------

STARTER_PLUGINS: List[Dict[str, Any]] = [
    {
        "dir": "safe-shell-guard",
        "name": "Safe Shell Guard",
        "version": "1.0.0",
        "category": "Sicurezza",
        "description": "Blocca automaticamente comandi shell distruttivi (rm -rf /, format, rimozioni di sistema) tramite hook pre-tool e aggiunge una checklist operativa.",
        "skills": [
            {
                "name": "safe-ops",
                "description": "Checklist di sicurezza operativa prima di comandi shell, modifiche file critici o script di sistema.",
                "body": (
                    "# Safe Ops Checklist\n\n"
                    "Prima di eseguire comandi distruttivi o modifiche irreversibili:\n"
                    "1. Verifica il percorso assoluto e limita l'azione alla cartella di progetto.\n"
                    "2. Preferisci dry-run (`--dry-run`, `git status`, `git diff`) prima di sovrascrivere file.\n"
                    "3. Non esporre mai segreti, chiavi API o token nei log o nei commit.\n"
                    "4. Se un'azione tocca database utente o configurazioni di sistema, crea prima un backup `.bak`."
                ),
            }
        ],
        "rules": [
            {
                "filename": "safety.md",
                "trigger": "always_on",
                "description": "Protezione comandi distruttivi e segreti",
                "body": "# Regola Safe Shell Guard\nPrima di modificare o cancellare file importanti, mostra un riepilogo breve dell'impatto e non stampare mai chiavi API o password in chiaro.",
            }
        ],
        "hooks": [
            {
                "id": "safe-shell-block-destructive",
                "event": "pre_tool",
                "tool_pattern": "^(run_command|delete_path)$",
                "arg_pattern": r"""(rm\s+-rf\s+/(?:[\s"']|$)|format\s+[a-z]:|del\s+/s\s+/q\s+[a-z]:\\|mkfs\.|dd\s+if=.*of=/dev/)""",
                "action": "block",
                "message": "Hook Safe Shell Guard: comando potenzialmente distruttivo bloccato automaticamente.",
            }
        ],
    },
    {
        "dir": "personal-productivity",
        "name": "Produttività & Briefing",
        "version": "1.0.0",
        "category": "Produttività",
        "description": "Aggiunge le skill per briefing mattutino, sintesi riunioni e piani d'azione strutturati in italiano.",
        "skills": [
            {
                "name": "daily-briefing",
                "description": "Prepara un briefing giornaliero ordinato con priorità, scadenze, email/calendario e blocchi di lavoro.",
                "body": (
                    "# Daily Briefing\n\n"
                    "Struttura il briefing quotidiano in 4 blocchi compatti:\n"
                    "1. **Top 3 Priorità di oggi** (azioni ad alto impatto).\n"
                    "2. **Agenda & Scadenze** (appuntamenti o promemoria imminenti).\n"
                    "3. **Follow-up in sospeso** (email, messaggi, task aperti).\n"
                    "4. **Prossima azione immediata** (un passo concreto da 15 minuti)."
                ),
            },
            {
                "name": "meeting-notes",
                "description": "Trasforma trascrizioni o appunti grezzi di riunioni in verbale pulito con decisioni e action item.",
                "body": (
                    "# Meeting Notes\n\n"
                    "Estrai dagli appunti:\n"
                    "- **Sintesi esecutiva** (3 righe max)\n"
                    "- **Decisioni prese** (elenco puntato)\n"
                    "- **Action Items** (tabella: Azione | Responsabile | Scadenza)\n"
                    "- **Domande aperte / Rischi**"
                ),
            },
        ],
        "rules": [],
        "hooks": [],
    },
    {
        "dir": "dev-code-reviewer",
        "name": "Dev Code Reviewer",
        "version": "1.0.0",
        "category": "Sviluppo",
        "description": "Skill di code review rigorosa, regole clean-code per workspace e tracciamento modifiche ai file.",
        "skills": [
            {
                "name": "code-review-checklist",
                "description": "Revisione sistematica del codice su bug funzionali, edge case, sicurezza, race condition e test.",
                "body": (
                    "# Code Review Checklist\n\n"
                    "Analizza le modifiche in ordine di severità:\n"
                    "1. **Correttezza & Edge Case:** null/empty, timezone, concorrenza, error handling.\n"
                    "2. **Sicurezza:** injection, path traversal, auth/CORS, segreti.\n"
                    "3. **Performance & Risorse:** query N+1, leak di listener/timer, memoria.\n"
                    "4. **Test & Manutenibilità:** copertura casi limite e chiarezza del diff.\n"
                    "Classifica ogni rilievo come `Bloccante`, `Importante` o `Suggerimento`."
                ),
            }
        ],
        "rules": [
            {
                "filename": "clean-code.md",
                "trigger": "model_decision",
                "description": "Linee guida per refactoring, test e code review",
                "body": "# Clean Code Rule\nQuando scrivi o modifichi codice, mantieni i diff mirati, aggiungi test sui casi di errore e verifica sempre build e lint prima di concludere.",
            }
        ],
        "hooks": [
            {
                "id": "dev-audit-writes",
                "event": "post_tool",
                "tool_pattern": "^(write_file|edit_file|delete_path)$",
                "action": "log",
                "message": "Modifica workspace registrata dal plugin Dev Code Reviewer.",
            }
        ],
    },
    {
        "dir": "smart-home-kit",
        "name": "Smart Home & Routine Kit",
        "version": "1.0.0",
        "category": "Casa & Domotica",
        "description": "Skill per progettare automazioni domotiche e preset MCP pronto per Home Assistant.",
        "skills": [
            {
                "name": "home-automation-planner",
                "description": "Progetta scene e automazioni Home Assistant (YAML/trigger/condizioni) in modo sicuro e verificabile.",
                "body": (
                    "# Home Automation Planner\n\n"
                    "Quando progetti una routine domestica:\n"
                    "1. Definisci **Trigger**, **Condizioni** (es. presenza/orario) e **Azioni**.\n"
                    "2. Evita loop infiniti o attivazioni notturne indesiderate.\n"
                    "3. Conferma sempre con l'utente prima di agire su serrature, allarmi o riscaldamento."
                ),
            }
        ],
        "rules": [],
        "hooks": [],
        "mcp_config": {
            "mcpServers": {
                "home_assistant_starter": {
                    "transport": "http",
                    "url": "http://homeassistant.local:8123/mcp_server/sse",
                    "allowed_domains": ["home"],
                    "read_only": True,
                    "enabled": False,
                }
            }
        },
    },
]


# --- Discovery: Plugins, Skills, Rules, Hooks --------------------------------

def _walk_ancestors_to_root(workspace_dir: Optional[str]) -> List[Path]:
    if not workspace_dir:
        return []
    try:
        cur = Path(workspace_dir).resolve()
        if not cur.exists():
            return []
        if cur.is_file():
            cur = cur.parent
    except Exception:
        return []
    chain: List[Path] = []
    for _ in range(8):
        chain.append(cur)
        if (cur / ".git").exists():
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    return chain


def list_plugins() -> List[Dict[str, Any]]:
    root = get_extensions_root() / "plugins"
    state = load_extensions_state()
    disabled_set = set(state.get("disabled_plugins") or [])
    plugins: List[Dict[str, Any]] = []
    if not root.is_dir():
        return plugins

    for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue
        manifest_path = entry / "plugin.json"
        meta: Dict[str, Any] = {}
        if manifest_path.is_file():
            try:
                meta = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        pdir = entry.name
        skills_found: List[str] = []
        sdir = entry / "skills"
        if sdir.is_dir():
            for sk in sorted(sdir.iterdir()):
                if sk.is_dir() and (sk / "SKILL.md").is_file():
                    skills_found.append(sk.name)
        rules_found: List[str] = []
        rdir = entry / "rules"
        if rdir.is_dir():
            for rf in sorted(rdir.glob("*.md")):
                rules_found.append(rf.name)
        hooks_count = 0
        hfile = entry / "hooks.json"
        if hfile.is_file():
            try:
                hd = json.loads(hfile.read_text(encoding="utf-8"))
                hooks_count = len(hd.get("hooks", hd) if isinstance(hd, dict) else (hd if isinstance(hd, list) else []))
            except Exception:
                hooks_count = 0
        mcp_servers: List[str] = []
        mfile = entry / "mcp_config.json"
        if mfile.is_file():
            try:
                md = json.loads(mfile.read_text(encoding="utf-8"))
                srvs = md.get("mcpServers") if isinstance(md, dict) else {}
                if isinstance(srvs, dict):
                    mcp_servers = list(srvs.keys())
            except Exception:
                pass
        plugins.append({
            "dir": pdir,
            "name": str(meta.get("name") or pdir),
            "version": str(meta.get("version") or "1.0.0"),
            "category": str(meta.get("category") or "Custom"),
            "description": str(meta.get("description") or ""),
            "enabled": pdir not in disabled_set,
            "skills": skills_found,
            "rules": rules_found,
            "hooks_count": hooks_count,
            "mcp_servers": mcp_servers,
            "path": str(entry),
        })
    return plugins


def list_skills(workspace_dir: Optional[str] = None, include_disabled: bool = True) -> List[Dict[str, Any]]:
    """Discovery gerarchica con precedenza: workspace > global > plugin abilitati."""
    state = load_extensions_state()
    disabled_plugins = set(state.get("disabled_plugins") or [])
    disabled_skills = set(state.get("disabled_skills") or [])

    sources: List[Tuple[str, str, Path]] = []  # (scope, source_label, skill_md_path)
    # 1. Workspace ancestors (massima priorita')
    for anc in _walk_ancestors_to_root(workspace_dir):
        for sub in (".agents/skills", "skills"):
            sdir = anc / sub
            if sdir.is_dir():
                for child in sorted(sdir.iterdir()):
                    sm = child / "SKILL.md"
                    if child.is_dir() and sm.is_file():
                        sources.append(("workspace", f"workspace:{anc.name}", sm))
    # 2. Globali OmniLocal
    gdir = get_extensions_root() / "skills"
    if gdir.is_dir():
        for child in sorted(gdir.iterdir()):
            sm = child / "SKILL.md"
            if child.is_dir() and sm.is_file():
                sources.append(("global", "global", sm))
    # 3. Plugin installati (solo abilitati)
    pdir = get_extensions_root() / "plugins"
    if pdir.is_dir():
        for plug in sorted(pdir.iterdir()):
            if not plug.is_dir() or plug.name in disabled_plugins:
                continue
            psdir = plug / "skills"
            if psdir.is_dir():
                for child in sorted(psdir.iterdir()):
                    sm = child / "SKILL.md"
                    if child.is_dir() and sm.is_file():
                        sources.append(("plugin", f"plugin:{plug.name}", sm))

    seen_names: set[str] = set()
    out: List[Dict[str, Any]] = []
    for scope, source_label, sm in sources:
        try:
            raw = sm.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        meta, body = parse_markdown_frontmatter(raw)
        name = _slugify(str(meta.get("name") or sm.parent.name), sm.parent.name)
        if name in seen_names:
            continue
        seen_names.add(name)
        enabled = name not in disabled_skills
        if not include_disabled and not enabled:
            continue
        desc = str(meta.get("description") or "").strip()
        if not desc:
            first_line = next((ln.strip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
            desc = first_line[:180] or f"Skill {name}"
        tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
        out.append({
            "name": name,
            "description": desc,
            "scope": scope,
            "source": source_label,
            "tags": tags,
            "enabled": enabled,
            "editable": scope == "global",
            "path": str(sm),
            "size_chars": len(body),
            "body_preview": body[:240],
        })
    return out


def read_skill_content(name: str, workspace_dir: Optional[str] = None) -> Optional[Dict[str, Any]]:
    target = _slugify(name, name)
    for sk in list_skills(workspace_dir=workspace_dir, include_disabled=True):
        if sk["name"] == target or sk["name"].lower() == (name or "").strip().lower():
            p = Path(sk["path"])
            if p.is_file():
                raw = p.read_text(encoding="utf-8", errors="replace")
                meta, body = parse_markdown_frontmatter(raw)
                return {**sk, "meta": meta, "body": body, "raw": raw}
    return None


def list_rules(workspace_dir: Optional[str] = None, include_disabled: bool = True) -> List[Dict[str, Any]]:
    """Discovery gerarchica delle regole (AGENTS.md, OMNILOCAL.md, rules/*.md) con deduplicazione path."""
    state = load_extensions_state()
    disabled_plugins = set(state.get("disabled_plugins") or [])
    disabled_rules = set(state.get("disabled_rules") or [])

    candidates: List[Tuple[str, str, Path]] = []
    for anc in _walk_ancestors_to_root(workspace_dir):
        for fname in ("OMNILOCAL.md", "AGENTS.md"):
            fp = anc / fname
            if fp.is_file():
                candidates.append(("workspace", f"workspace:{anc.name}", fp))
        rdir = anc / ".agents" / "rules"
        if rdir.is_dir():
            for rf in sorted(rdir.glob("*.md")):
                candidates.append(("workspace", f"workspace:{anc.name}", rf))

    grdir = get_extensions_root() / "rules"
    if grdir.is_dir():
        for rf in sorted(grdir.glob("*.md")):
            candidates.append(("global", "global", rf))

    pdir = get_extensions_root() / "plugins"
    if pdir.is_dir():
        for plug in sorted(pdir.iterdir()):
            if not plug.is_dir() or plug.name in disabled_plugins:
                continue
            prdir = plug / "rules"
            if prdir.is_dir():
                for rf in sorted(prdir.glob("*.md")):
                    candidates.append(("plugin", f"plugin:{plug.name}", rf))

    seen_paths: set[str] = set()
    out: List[Dict[str, Any]] = []
    for scope, source_label, fp in candidates:
        try:
            canon = str(fp.resolve()).lower()
        except Exception:
            canon = str(fp).lower()
        if canon in seen_paths:
            continue
        seen_paths.add(canon)
        try:
            raw = fp.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        meta, body = parse_markdown_frontmatter(raw)
        rule_id = f"{source_label}:{fp.name}"
        enabled = rule_id not in disabled_rules
        if not include_disabled and not enabled:
            continue
        trigger = str(meta.get("trigger") or "always_on").strip().lower()
        if trigger not in ("always_on", "model_decision"):
            trigger = "always_on"
        out.append({
            "id": rule_id,
            "name": fp.name,
            "scope": scope,
            "source": source_label,
            "trigger": trigger,
            "description": str(meta.get("description") or fp.stem),
            "enabled": enabled,
            "editable": scope == "global",
            "path": str(fp),
            "body": body.strip(),
            "size_chars": len(body.strip()),
        })
    return out


def list_hooks(include_disabled: bool = True) -> List[Dict[str, Any]]:
    state = load_extensions_state()
    disabled_plugins = set(state.get("disabled_plugins") or [])
    disabled_hooks = set(state.get("disabled_hooks") or [])
    out: List[Dict[str, Any]] = []

    def _load_file(fp: Path, source: str, editable: bool) -> None:
        if not fp.is_file():
            return
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            return
        raw_list = data.get("hooks", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            hid = str(item.get("id") or f"{source}-{len(out)+1}")
            enabled = (item.get("enabled", True) is not False) and (hid not in disabled_hooks)
            if not include_disabled and not enabled:
                continue
            out.append({
                "id": hid,
                "event": str(item.get("event") or "pre_tool"),
                "tool_pattern": str(item.get("tool_pattern") or ".*"),
                "arg_pattern": str(item.get("arg_pattern") or ""),
                "action": str(item.get("action") or "log"),
                "message": str(item.get("message") or ""),
                "command": str(item.get("command") or ""),
                "source": source,
                "enabled": enabled,
                "editable": editable,
            })

    _load_file(_hooks_file(), "global", True)
    pdir = get_extensions_root() / "plugins"
    if pdir.is_dir():
        for plug in sorted(pdir.iterdir()):
            if plug.is_dir() and plug.name not in disabled_plugins:
                _load_file(plug / "hooks.json", f"plugin:{plug.name}", False)
    return out


# --- Prompt builders (Progressive Disclosure + Hierarchical Rules) -----------

def build_skills_index_prompt(workspace_dir: Optional[str] = None, max_skills: int = 40) -> str:
    """Inietta SOLO nome e descrizione delle skill abilitate (zero bloat nel contesto)."""
    skills = list_skills(workspace_dir=workspace_dir, include_disabled=False)[:max_skills]
    if not skills:
        return ""
    lines = [
        "[SKILLS DISPONIBILI — CARICAMENTO PROGRESSIVO]:",
        "Quando la richiesta dell'utente corrisponde a una delle skill sotto, chiama il tool `read_skill(name)` per leggerne la procedura completa prima di procedere:",
    ]
    for sk in skills:
        lines.append(f"- `{sk['name']}` ({sk['source']}): {sk['description'][:200]}")
    return "\n".join(lines)


def build_rules_prompt(workspace_dir: Optional[str] = None, max_chars: int = 4500) -> str:
    """Compone le regole attive: `always_on` iniettate integralmente, `model_decision` solo come indice."""
    rules = list_rules(workspace_dir=workspace_dir, include_disabled=False)
    if not rules:
        return ""
    always_blocks: List[str] = []
    conditional_lines: List[str] = []
    used = 0
    for r in rules:
        if r["trigger"] == "always_on" and r["body"]:
            chunk = f"### Regola [{r['source']}/{r['name']}]\n{r['body'][:1500]}"
            if used + len(chunk) <= max_chars:
                always_blocks.append(chunk)
                used += len(chunk)
        elif r["trigger"] == "model_decision":
            conditional_lines.append(f"- `{r['name']}` ({r['source']}): {r['description']}")
    parts: List[str] = []
    if always_blocks:
        parts.append("[REGOLE ATTIVE DEL WORKSPACE E DEI PLUGIN]:\n" + "\n\n".join(always_blocks))
    if conditional_lines:
        parts.append("[REGOLE CONTESTUALI DISPONIBILI]:\n" + "\n".join(conditional_lines))
    return "\n\n".join(parts)


# --- Hook runner (pre_tool / post_tool / on_message) -------------------------

_RECENT_HOOK_EVENTS: List[Dict[str, Any]] = []


def get_recent_hook_events(limit: int = 30) -> List[Dict[str, Any]]:
    return list(_RECENT_HOOK_EVENTS[-limit:])


def run_hooks(
    event: str,
    *,
    tool_name: str = "",
    tool_args: Optional[Dict[str, Any]] = None,
    tool_result: str = "",
    message: str = "",
) -> Dict[str, Any]:
    """Valuta gli hook attivi per l'evento indicato.

    Ritorna:
      {"blocked": bool, "reason": str, "warnings": [str], "triggered": [str]}
    """
    hooks = [h for h in list_hooks(include_disabled=False) if h["event"] == event]
    result = {"blocked": False, "reason": "", "warnings": [], "triggered": []}
    if not hooks:
        return result

    args_text = json.dumps(tool_args or {}, ensure_ascii=False)
    haystack = f"{tool_name} {args_text} {message}"

    for h in hooks:
        tpat = h.get("tool_pattern") or ".*"
        if tool_name:
            try:
                if not re.search(tpat, tool_name, re.IGNORECASE):
                    continue
            except re.error:
                if tpat.lower() not in tool_name.lower():
                    continue
        apat = (h.get("arg_pattern") or "").strip()
        if apat:
            try:
                if not re.search(apat, haystack, re.IGNORECASE):
                    continue
            except re.error:
                if apat.lower() not in haystack.lower():
                    continue

        result["triggered"].append(h["id"])
        action = (h.get("action") or "log").strip().lower()
        msg = h.get("message") or f"Hook {h['id']} attivato su {tool_name or event}"

        _RECENT_HOOK_EVENTS.append({
            "ts": datetime.now(timezone.utc).isoformat(),
            "hook_id": h["id"],
            "event": event,
            "tool": tool_name,
            "action": action,
            "message": msg[:240],
        })
        if len(_RECENT_HOOK_EVENTS) > 100:
            del _RECENT_HOOK_EVENTS[:-100]

        if action == "block":
            result["blocked"] = True
            result["reason"] = msg
            return result
        if action == "warn":
            result["warnings"].append(msg)
        elif action == "log":
            logger.info("Hook [%s] %s (%s): %s", h["id"], event, tool_name, msg)
        elif action == "command" and h.get("command"):
            try:
                env = dict(os.environ)
                env["OMNILOCAL_HOOK_EVENT"] = event
                env["OMNILOCAL_HOOK_TOOL"] = tool_name
                env["OMNILOCAL_HOOK_ARGS"] = args_text[:4000]
                proc = subprocess.run(
                    h["command"],
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                    env=env,
                )
                if proc.returncode != 0 and event == "pre_tool":
                    result["blocked"] = True
                    result["reason"] = (proc.stderr or proc.stdout or msg).strip()[:400]
                    return result
            except Exception as exc:
                logger.warning("Hook command %s fallito: %s", h["id"], exc)

    return result


# --- Mutations (CRUD per Plugin, Skills, Rules, Hooks) -----------------------

def toggle_plugin(plugin_dir: str, enabled: bool) -> Dict[str, Any]:
    resolved = _resolve_safe_child(get_extensions_root() / "plugins", plugin_dir, slugify=True)
    if resolved is None:
        raise FileNotFoundError(f"Plugin '{plugin_dir}' non trovato.")
    clean, target = resolved
    if not target.is_dir():
        raise FileNotFoundError(f"Plugin '{clean}' non trovato.")
    state = load_extensions_state()
    disabled = set(state.get("disabled_plugins") or [])
    if enabled:
        disabled.discard(clean)
    else:
        disabled.add(clean)
    state["disabled_plugins"] = sorted(disabled)
    save_extensions_state(state)
    return {"dir": clean, "enabled": enabled}


def install_starter_plugin(starter_dir: str) -> Dict[str, Any]:
    spec = next((s for s in STARTER_PLUGINS if s["dir"] == starter_dir), None)
    if not spec:
        raise ValueError(f"Plugin starter '{starter_dir}' non trovato.")
    return create_plugin_bundle(
        dir_name=spec["dir"],
        name=spec["name"],
        version=spec.get("version", "1.0.0"),
        category=spec.get("category", "Starter"),
        description=spec.get("description", ""),
        skills=spec.get("skills") or [],
        rules=spec.get("rules") or [],
        hooks=spec.get("hooks") or [],
        mcp_config=spec.get("mcp_config"),
    )


def create_plugin_bundle(
    *,
    dir_name: str,
    name: str,
    version: str = "1.0.0",
    category: str = "Custom",
    description: str = "",
    skills: Optional[List[Dict[str, Any]]] = None,
    rules: Optional[List[Dict[str, Any]]] = None,
    hooks: Optional[List[Dict[str, Any]]] = None,
    mcp_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    clean_dir = _slugify(dir_name or name, "custom-plugin")
    pdir = get_extensions_root() / "plugins" / clean_dir
    pdir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": (name or clean_dir).strip(),
        "version": (version or "1.0.0").strip(),
        "category": (category or "Custom").strip(),
        "description": (description or "").strip(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    (pdir / "plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    for sk in skills or []:
        sname = _slugify(sk.get("name", ""), "skill")
        sfolder = pdir / "skills" / sname
        sfolder.mkdir(parents=True, exist_ok=True)
        (sfolder / "SKILL.md").write_text(
            render_skill_markdown(sname, sk.get("description", ""), sk.get("body", ""), sk.get("tags")),
            encoding="utf-8",
        )

    for rl in rules or []:
        fname = Path(str(rl.get("filename") or "rule.md")).name
        if not fname.endswith(".md"):
            fname += ".md"
        rfolder = pdir / "rules"
        rfolder.mkdir(parents=True, exist_ok=True)
        trig = rl.get("trigger") or "always_on"
        rdesc = (rl.get("description") or "").replace("\n", " ").strip()
        content = f"---\ntrigger: {trig}\ndescription: {rdesc}\n---\n\n{(rl.get('body') or '').strip()}\n"
        (rfolder / fname).write_text(content, encoding="utf-8")

    if hooks:
        (pdir / "hooks.json").write_text(json.dumps({"hooks": hooks}, indent=2, ensure_ascii=False), encoding="utf-8")

    if mcp_config and isinstance(mcp_config, dict):
        (pdir / "mcp_config.json").write_text(json.dumps(mcp_config, indent=2, ensure_ascii=False), encoding="utf-8")

    # Assicura che il plugin appena installato sia attivo
    state = load_extensions_state()
    disabled = set(state.get("disabled_plugins") or [])
    disabled.discard(clean_dir)
    state["disabled_plugins"] = sorted(disabled)
    save_extensions_state(state)

    return next((p for p in list_plugins() if p["dir"] == clean_dir), {"dir": clean_dir, **manifest})


def delete_plugin(plugin_dir: str) -> bool:
    resolved = _resolve_safe_child(get_extensions_root() / "plugins", plugin_dir, slugify=True)
    if resolved is None:
        return False
    clean, target = resolved
    if not target.is_dir():
        return False
    shutil.rmtree(target)
    state = load_extensions_state()
    disabled = set(state.get("disabled_plugins") or [])
    disabled.discard(clean)
    state["disabled_plugins"] = sorted(disabled)
    save_extensions_state(state)
    return True


def save_global_skill(name: str, description: str, body: str, tags: Optional[List[str]] = None) -> Dict[str, Any]:
    clean = _slugify(name, "custom-skill")
    sdir = get_extensions_root() / "skills" / clean
    sdir.mkdir(parents=True, exist_ok=True)
    sm = sdir / "SKILL.md"
    sm.write_text(render_skill_markdown(clean, description, body, tags), encoding="utf-8")
    return read_skill_content(clean) or {"name": clean, "description": description, "body": body}


def _copy_skill_dir_safely(skill_md: Path) -> Dict[str, Any]:
    """Importa un file SKILL.md locale (e l'eventuale sottocartella references/) nelle skill globali."""
    raw = skill_md.read_text(encoding="utf-8", errors="replace")
    if len(raw.encode("utf-8")) > 512_000:
        raise ValueError(f"SKILL.md troppo grande ({skill_md.name}, max 512 KB).")
    meta, _body = parse_markdown_frontmatter(raw)
    clean = _slugify(str(meta.get("name") or skill_md.parent.name), "imported-skill")
    dest_dir = get_extensions_root() / "skills" / clean
    dest_dir.mkdir(parents=True, exist_ok=True)
    (dest_dir / "SKILL.md").write_text(raw, encoding="utf-8")

    # Copia eventuale cartella references/ affiancata (documentazione di supporto della skill)
    src_refs = skill_md.parent / "references"
    if src_refs.is_dir():
        dst_refs = dest_dir / "references"
        dst_refs.mkdir(parents=True, exist_ok=True)
        total_bytes = 0
        for item in sorted(src_refs.rglob("*")):
            if not item.is_file() or item.suffix.lower() not in (".md", ".txt", ".json", ".yaml", ".yml"):
                continue
            sz = item.stat().st_size
            if sz > 256_000 or total_bytes + sz > 2_000_000:
                continue
            rel = item.relative_to(src_refs)
            target = dst_refs / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            total_bytes += sz
    return read_skill_content(clean) or {"name": clean, "description": str(meta.get("description") or "")}


def _github_blob_to_raw(url: str) -> str:
    m = re.match(r"^https?://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+)$", url.strip())
    if m:
        owner, repo, branch, path = m.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    return url.strip()


def import_skills_from_source(source: str) -> Dict[str, Any]:
    """
    Importa una o piu' skill standard (`SKILL.md`) da:
      - percorso locale (file `SKILL.md`, cartella di una skill, oppure root di un repository con `skills/*/SKILL.md`)
      - URL GitHub/raw (file `SKILL.md` o repository GitHub pubblico con cartella `skills/`)
    """
    src = (source or "").strip().strip('"').strip("'")
    if not src:
        raise ValueError("Inserisci un percorso locale o un URL GitHub di una skill SKILL.md.")

    # 1) URL remoto HTTPS (GitHub / raw)
    if re.match(r"^https?://", src, re.IGNORECASE):
        import urllib.request
        raw_url = _github_blob_to_raw(src)
        imported: List[Dict[str, Any]] = []

        def _fetch_text(u: str, max_bytes: int = 512_000) -> str:
            req = urllib.request.Request(u, headers={"User-Agent": "OmniLocal-AI/2.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise ValueError("File remoto troppo grande (max 512 KB).")
                return data.decode("utf-8", errors="replace")

        def _save_raw_skill(raw_text: str, fallback_slug: str) -> Dict[str, Any]:
            meta, _body = parse_markdown_frontmatter(raw_text)
            clean = _slugify(str(meta.get("name") or fallback_slug), "imported-skill")
            dest = get_extensions_root() / "skills" / clean
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "SKILL.md").write_text(raw_text, encoding="utf-8")
            return read_skill_content(clean) or {"name": clean, "description": str(meta.get("description") or "")}

        if raw_url.lower().endswith(".md"):
            text = _fetch_text(raw_url)
            parent_slug = Path(raw_url.rstrip("/")).parent.name or "imported-skill"
            imported.append(_save_raw_skill(text, parent_slug))
            return {"imported": imported, "count": len(imported), "source": raw_url}

        # Repository GitHub (es. https://github.com/owner/repo o .../tree/main/skills/name)
        m_repo = re.match(r"^https?://github\.com/([^/]+)/([^/#?]+)(?:/tree/([^/]+)(?:/(.+))?)?/?$", src.rstrip("/"))
        if not m_repo:
            raise ValueError("URL non riconosciuto: passa un link diretto a SKILL.md oppure un repository GitHub (es. https://github.com/owner/repo).")
        owner, repo, branch, subpath = m_repo.groups()
        repo = repo[:-4] if repo.endswith(".git") else repo
        ref_q = f"?ref={branch}" if branch else ""

        # Prova prima SKILL.md nel subpath o nella root, poi la directory `skills/`
        candidate_api_paths = []
        if subpath:
            candidate_api_paths.append(subpath.strip("/"))
        else:
            candidate_api_paths.extend(["skills", ".agents/skills", ""])

        for ap in candidate_api_paths:
            api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{ap}{ref_q}" if ap else f"https://api.github.com/repos/{owner}/{repo}/contents{ref_q}"
            try:
                listing = json.loads(_fetch_text(api_url, max_bytes=256_000))
            except Exception:
                continue
            if not isinstance(listing, list):
                continue
            # SKILL.md diretto in questa cartella?
            direct = next((item for item in listing if isinstance(item, dict) and item.get("name") == "SKILL.md" and item.get("download_url")), None)
            if direct:
                raw_text = _fetch_text(direct["download_url"])
                slug_hint = Path(ap).name if ap else repo
                imported.append(_save_raw_skill(raw_text, slug_hint))
                break
            # Sottocartelle di skill (es. skills/<slug>/SKILL.md)
            for item in listing:
                if len(imported) >= 10:
                    break
                if isinstance(item, dict) and item.get("type") == "dir" and item.get("path"):
                    sub_api = f"https://api.github.com/repos/{owner}/{repo}/contents/{item['path']}/SKILL.md{ref_q}"
                    try:
                        meta_obj = json.loads(_fetch_text(sub_api, max_bytes=128_000))
                        dl = meta_obj.get("download_url") if isinstance(meta_obj, dict) else None
                        if dl:
                            imported.append(_save_raw_skill(_fetch_text(dl), item.get("name") or repo))
                    except Exception:
                        continue
            if imported:
                break

        if not imported:
            raise ValueError("Nessun file SKILL.md trovato nel repository GitHub indicato.")
        return {"imported": imported, "count": len(imported), "source": src}

    # 2) Percorso locale (file SKILL.md, cartella skill, oppure root repo con skills/*/SKILL.md)
    p = Path(src).expanduser()
    if not p.exists():
        raise ValueError(f"Percorso non trovato: {p}")

    found_files: List[Path] = []
    if p.is_file():
        if p.suffix.lower() != ".md":
            raise ValueError("Seleziona un file Markdown SKILL.md o una cartella.")
        found_files.append(p)
    else:
        if (p / "SKILL.md").is_file():
            found_files.append(p / "SKILL.md")
        else:
            for sub in (p / "skills", p / ".agents" / "skills", p):
                if not sub.is_dir():
                    continue
                for child in sorted(sub.iterdir()):
                    if child.is_dir() and (child / "SKILL.md").is_file():
                        if (child / "SKILL.md") not in found_files:
                            found_files.append(child / "SKILL.md")
                if found_files:
                    break

    if not found_files:
        raise ValueError(f"Nessun file SKILL.md trovato in: {p}")

    imported = [_copy_skill_dir_safely(sm) for sm in found_files[:15]]
    return {"imported": imported, "count": len(imported), "source": str(p)}


def delete_global_skill(name: str) -> bool:
    resolved = _resolve_safe_child(get_extensions_root() / "skills", name, slugify=True)
    if resolved is None:
        return False
    _clean, sdir = resolved
    if not sdir.is_dir():
        return False
    shutil.rmtree(sdir)
    return True


def save_global_rule(filename: str, body: str, trigger: str = "always_on", description: str = "") -> Dict[str, Any]:
    clean = _slugify(Path(filename).stem, "rule") + ".md"
    rdir = get_extensions_root() / "rules"
    rdir.mkdir(parents=True, exist_ok=True)
    trig = trigger if trigger in ("always_on", "model_decision") else "always_on"
    desc = (description or Path(clean).stem).replace("\n", " ").strip()
    content = f"---\ntrigger: {trig}\ndescription: {desc}\n---\n\n{(body or '').strip()}\n"
    fp = rdir / clean
    fp.write_text(content, encoding="utf-8")
    return {"name": clean, "trigger": trig, "description": desc, "path": str(fp)}


def delete_global_rule(filename: str) -> bool:
    resolved = _resolve_safe_child(get_extensions_root() / "rules", filename, slugify=False)
    if resolved is None:
        return False
    _clean, fp = resolved
    if not fp.is_file():
        return False
    fp.unlink()
    return True


def save_global_hook(hook: Dict[str, Any]) -> Dict[str, Any]:
    hf = _hooks_file()
    existing: List[Dict[str, Any]] = []
    if hf.is_file():
        try:
            d = json.loads(hf.read_text(encoding="utf-8"))
            existing = list(d.get("hooks", []) if isinstance(d, dict) else (d if isinstance(d, list) else []))
        except Exception:
            existing = []
    hid = _slugify(str(hook.get("id") or f"hook-{int(time.time())}"), "hook")
    entry = {
        "id": hid,
        "event": str(hook.get("event") or "pre_tool"),
        "tool_pattern": str(hook.get("tool_pattern") or ".*"),
        "arg_pattern": str(hook.get("arg_pattern") or ""),
        "action": str(hook.get("action") or "warn"),
        "message": str(hook.get("message") or ""),
        "command": str(hook.get("command") or ""),
        "enabled": hook.get("enabled", True) is not False,
    }
    existing = [x for x in existing if x.get("id") != hid]
    existing.append(entry)
    hf.write_text(json.dumps({"hooks": existing}, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry


def delete_global_hook(hook_id: str) -> bool:
    hf = _hooks_file()
    if not hf.is_file():
        return False
    try:
        d = json.loads(hf.read_text(encoding="utf-8"))
        existing = list(d.get("hooks", []) if isinstance(d, dict) else (d if isinstance(d, list) else []))
    except Exception:
        return False
    filtered = [x for x in existing if x.get("id") != hook_id]
    if len(filtered) == len(existing):
        return False
    hf.write_text(json.dumps({"hooks": filtered}, indent=2, ensure_ascii=False), encoding="utf-8")
    return True
