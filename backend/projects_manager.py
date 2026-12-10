"""
OmniLocal AI - Multi-Device Projects & Workspace Manager
Gestisce la scansione, connessione, navigazione e contesto AI per progetti
locali, condivisi su rete e remoti (LAN / Tailscale / Git) su N dispositivi.
"""

import os
import re
import sys
import json
import uuid
import shutil
import socket
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional

from database import (
    upsert_project,
    list_db_projects,
    get_db_project,
    delete_db_project,
    toggle_project_favorite,
    init_db
)

logger = logging.getLogger("omnilocal.projects")

def _detect_default_project_dirs() -> List[Path]:
    """Rileva dinamicamente le cartelle dei progetti senza percorsi personali hardcoded."""
    dirs: List[Path] = []
    env_dirs = os.environ.get("OMNILOCAL_PROJECTS_DIRS", "").strip()
    if env_dirs:
        for raw in env_dirs.split(os.pathsep):
            p = Path(raw.strip())
            if p.is_dir() and p not in dirs:
                dirs.append(p)

    # Cartella genitore di omnilocal.ai (es. workspace corrente)
    repo_root = Path(__file__).resolve().parent.parent
    for cand in [
        repo_root.parent,
        repo_root.parent.parent,
        Path.home() / "Projects",
        Path.home() / "Documents" / "Projects",
    ]:
        try:
            if cand.is_dir() and cand not in dirs:
                dirs.append(cand)
        except Exception:
            pass
    return dirs


DEFAULT_PROJECT_DIRS = _detect_default_project_dirs()

# Cartella gestita dove vengono clonati/aggiornati i repo Git collegati
# dall'interfaccia (evita di sovrapporsi alle directory scansionate).
GIT_CLONES_DIR = Path(os.environ.get("OMNILOCAL_GIT_DIR", str(Path.home() / "OmniLocalProjects")))

def _git_auth_url(url: str, token: Optional[str]) -> str:
    """Inietta un token GitHub (PAT) in un URL https per repo privati."""
    if token and url.startswith("https://"):
        return url.replace("https://", f"https://x-access-token:{token}@", 1)
    return url

def clone_or_update_git_repo(url: str, name: str, token: Optional[str] = None) -> Path:
    """Clona un repo Git remoto in GIT_CLONES_DIR (o aggiorna se già presente).
    Il token (se fornito) viene usato solo per l'operazione e non persistito."""
    GIT_CLONES_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "repo"
    dest = GIT_CLONES_DIR / safe
    auth_url = _git_auth_url(url, token)
    if dest.exists() and (dest / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(dest), "pull", "--ff-only"],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0:
            logger.warning(f"git pull non riuscito per {dest}: {proc.stderr.strip()[:200]}")
        return dest
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    proc = subprocess.run(
        ["git", "clone", auth_url, str(dest)],
        capture_output=True, text=True, timeout=300,
    )
    if proc.returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        err = (proc.stderr or proc.stdout or "").strip()
        err = re.sub(r"https://[^@]*@", "https://", err)  # non leakare il token negli errori
        raise RuntimeError(f"git clone fallito: {err[:300] or 'errore sconosciuto'}")
    return dest

IGNORED_DIRS = {
    "node_modules", ".git", "venv", ".venv", "dist", "build", ".next",
    ".cache", "__pycache__", ".idea", ".vscode", "temp", "tmp",
    "android", "ios", "windows", "linux", "macos"  # unless root
}

def _detect_gpu_label() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            encoding="utf-8", errors="ignore", timeout=2
        ).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    return "GPU Host"

def get_device_name() -> str:
    """Restituisce il nome descrittivo dell'host server."""
    try:
        hostname = socket.gethostname()
        return f"{hostname} ({_detect_gpu_label()})"
    except Exception:
        return "Workstation Host"

def get_git_details(folder: Path) -> Optional[Dict[str, Any]]:
    """Estrae informazioni Git dal repository se presente."""
    git_dir = folder / ".git"
    if not git_dir.exists():
        return None
    try:
        branch = subprocess.check_output(
            ["git", "-C", str(folder), "rev-parse", "--abbrev-ref", "HEAD"],
            text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        status_raw = subprocess.check_output(
            ["git", "-C", str(folder), "status", "--porcelain"],
            text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        modified_count = len(status_raw.splitlines()) if status_raw else 0
        last_commit = subprocess.check_output(
            ["git", "-C", str(folder), "log", "-1", "--pretty=format:%s (%cr)"],
            text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        remote_url = None
        try:
            remote_url = subprocess.check_output(
                ["git", "-C", str(folder), "config", "--get", "remote.origin.url"],
                text=True, stderr=subprocess.DEVNULL, timeout=1
            ).strip()
        except Exception:
            pass

        return {
            "branch": branch or "main",
            "modified_count": modified_count,
            "is_clean": modified_count == 0,
            "last_commit": last_commit,
            "remote_url": remote_url
        }
    except Exception:
        return None

def detect_tech_stack(folder: Path) -> List[str]:
    """Rileva automaticamente stack tecnologico e framework."""
    stack = []
    
    # 1. Node / JavaScript / TypeScript / Frontend (controlla sia root che ./frontend o ./web)
    pkg_candidates = [folder / "package.json", folder / "frontend" / "package.json", folder / "web" / "package.json"]
    for pkg_file in pkg_candidates:
        if pkg_file.is_file():
            if "Node.js" not in stack:
                stack.append("Node.js")
            try:
                with open(pkg_file, "r", encoding="utf-8", errors="ignore") as f:
                    pj = json.load(f)
                    deps = {**pj.get("dependencies", {}), **pj.get("devDependencies", {})}
                    if "react" in deps and "React" not in stack:
                        stack.append("React")
                    if "vite" in deps and "Vite" not in stack:
                        stack.append("Vite")
                    if "next" in deps and "Next.js" not in stack:
                        stack.append("Next.js")
                    if "tailwindcss" in deps and "Tailwind" not in stack:
                        stack.append("Tailwind")
                    if ("typescript" in deps or (folder / "tsconfig.json").is_file() or (folder / "frontend" / "tsconfig.json").is_file()) and "TypeScript" not in stack:
                        stack.append("TypeScript")
                    if ("electron" in deps or "@capacitor/core" in deps) and "Capacitor/Mobile" not in stack:
                        stack.append("Capacitor/Mobile")
            except Exception:
                pass

    # 2. Python / AI / Data / Backend (controlla sia root che ./backend o ./server)
    py_candidates = [
        folder / "requirements.txt", folder / "backend" / "requirements.txt",
        folder / "pyproject.toml", folder / "backend" / "pyproject.toml",
        folder / "main.py", folder / "backend" / "main.py",
        folder / "app.py", folder / "backend" / "app.py"
    ]
    if any(p.is_file() for p in py_candidates):
        if "Python" not in stack:
            stack.append("Python")
        try:
            req_text = ""
            for rf in [folder / "requirements.txt", folder / "backend" / "requirements.txt", folder / "pyproject.toml"]:
                if rf.is_file():
                    req_text += rf.read_text(encoding="utf-8", errors="ignore").lower() + "\n"
            if "fastapi" in req_text or (folder / "backend" / "main.py").is_file():
                if "FastAPI" not in stack:
                    stack.append("FastAPI")
            if "streamlit" in req_text and "Streamlit" not in stack:
                stack.append("Streamlit")
            if ("torch" in req_text or "pytorch" in req_text) and "PyTorch" not in stack:
                stack.append("PyTorch")
            if ("llama" in req_text or "gguf" in req_text or (folder / "run_llama.bat").is_file()) and "llama.cpp" not in stack:
                stack.append("llama.cpp")
            if "comfy" in req_text and "ComfyUI" not in stack:
                stack.append("ComfyUI")
        except Exception:
            pass

    # 3. Docker / Devops
    if (folder / "Dockerfile").is_file() or (folder / "docker-compose.yml").is_file():
        stack.append("Docker")

    # 4. Mobile / Flutter / Rust / Go
    if (folder / "pubspec.yaml").is_file():
        stack.append("Flutter")
    if (folder / "Cargo.toml").is_file():
        stack.append("Rust")
    if (folder / "go.mod").is_file():
        stack.append("Go")

    # Fallback generico
    if not stack:
        stack.append("Codice Sorgente")

    return list(dict.fromkeys(stack))

def extract_project_description(folder: Path) -> Optional[str]:
    """Estrae una breve descrizione da README.md o package.json."""
    for readme_name in ["README.md", "readme.md", "README.txt"]:
        rf = folder / readme_name
        if rf.is_file():
            try:
                lines = rf.read_text(encoding="utf-8", errors="ignore").splitlines()
                desc_lines = []
                for line in lines:
                    line = line.strip()
                    if not line:
                        if desc_lines:
                            break
                        continue
                    if line.startswith("#"):
                        # Se è un titolo, continua per trovare la prima frase
                        continue
                    if line.startswith(("[!", "```", "<", "![", "-")):
                        continue
                    desc_lines.append(line)
                    if len(desc_lines) >= 2:
                        break
                if desc_lines:
                    full_desc = " ".join(desc_lines)
                    return full_desc[:240] + ("..." if len(full_desc) > 240 else "")
            except Exception:
                pass

    pkg_file = folder / "package.json"
    if pkg_file.is_file():
        try:
            with open(pkg_file, "r", encoding="utf-8", errors="ignore") as f:
                pj = json.load(f)
                desc = pj.get("description")
                if desc:
                    return desc[:200]
        except Exception:
            pass

    return None

def inspect_folder_project(folder: Path, device_label: Optional[str] = None) -> Dict[str, Any]:
    """Analizza in profondità una cartella di progetto."""
    name = folder.name
    # Normalizza nome se tipo "sandbox" in "Genitore - Sandbox"
    if name.lower() == "sandbox" and folder.parent.name:
        name = f"{folder.parent.name} (Sandbox)"
    elif name.lower() in ("backend", "frontend") and folder.parent.name:
        name = f"{folder.parent.name} ({name.capitalize()})"

    p_id = str(uuid.uuid5(uuid.NAMESPACE_URL, str(folder.resolve()).lower()))
    git_info = get_git_details(folder)
    tech_stack = detect_tech_stack(folder)
    desc = extract_project_description(folder)
    
    # Conteggio file rapido (senza scendere nei folder ignorati)
    file_count = 0
    try:
        for root, dirs, files in os.walk(str(folder)):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
            file_count += len(files)
            if file_count > 500:
                break
    except Exception:
        file_count = 0

    return {
        "id": p_id,
        "name": name,
        "path": str(folder.resolve()),
        "type": "local",
        "device_origin": device_label or get_device_name(),
        "description": desc or f"Progetto {name} con stack {', '.join(tech_stack[:3])}",
        "tech_stack": tech_stack,
        "git_url": git_info.get("remote_url") if git_info else None,
        "git_branch": git_info.get("branch") if git_info else None,
        "git_info": git_info,
        "file_count": file_count,
        "is_favorite": 0
    }

NON_PROJECT_NAMES = IGNORED_DIRS | {
    "src", "docs", "public", "api", "npm-cache", "unsloth-tmp", "third_party",
    "tests", "licenses", "scripts", "skills", "experiments", "native", "website",
    "supabase", "examples", "coverage", "assets", "dist", "build"
}

def scan_and_sync_projects() -> List[Dict[str, Any]]:
    """Scansiona tutti i percorsi di progetto configurati e li sincronizza nel database SQLite."""
    init_db()
    detected_folders: List[Path] = []

    # 1. Esplora le directory base di primo livello
    for base in DEFAULT_PROJECT_DIRS:
        if not base.is_dir():
            continue
        try:
            for item in base.iterdir():
                if item.is_dir() and not item.name.startswith(".") and item.name.lower() not in NON_PROJECT_NAMES:
                    # Se ha un git, package o python diretto
                    if (item / ".git").is_dir() or (item / "package.json").is_file() or (item / "requirements.txt").is_file():
                        detected_folders.append(item)
                    # Scansiona anche subfolder a profondità 1 (es. JEV-66a13b49/sandbox o Revers Engineer app/omnilocal.ai)
                    for sub in item.iterdir():
                        if sub.is_dir() and not sub.name.startswith(".") and sub.name.lower() not in NON_PROJECT_NAMES:
                            if (sub / ".git").is_dir() or (sub / "package.json").is_file() or (sub / "requirements.txt").is_file() or (sub / "main.py").is_file():
                                detected_folders.append(sub)
                            # Se sub è "sandbox", cerca eventuali progetti interni
                            if sub.name.lower() == "sandbox":
                                for sub_sub in sub.iterdir():
                                    if sub_sub.is_dir() and not sub_sub.name.startswith(".") and sub_sub.name.lower() not in NON_PROJECT_NAMES:
                                        if (sub_sub / ".git").is_dir() or (sub_sub / "package.json").is_file() or (sub_sub / "requirements.txt").is_file():
                                            detected_folders.append(sub_sub)
        except Exception as e:
            logger.warning(f"Errore scansione {base}: {e}")

    # Rimuovi duplicati mantenendo l'ordine
    unique_folders = []
    seen_paths = set()
    for f in detected_folders:
        try:
            resolved = str(f.resolve()).lower()
            if resolved not in seen_paths:
                seen_paths.add(resolved)
                unique_folders.append(f)
        except Exception:
            pass

    # Upsert di ciascun progetto nel DB (mantenendo i preferiti esistenti)
    for folder in unique_folders:
        try:
            meta = inspect_folder_project(folder)
            upsert_project(
                project_id=meta["id"],
                name=meta["name"],
                path=meta["path"],
                project_type="local",
                device_origin=meta["device_origin"],
                description=meta["description"],
                tech_stack=meta["tech_stack"],
                git_url=meta["git_url"],
                git_branch=meta["git_branch"],
                is_favorite=None  # Preserva preferito esistente
            )
        except Exception as e:
            logger.warning(f"Errore upsert progetto {folder}: {e}")

    # Carica da DB e arricchisce con git_info live
    db_projects = list_db_projects()
    enriched = []
    for p in db_projects:
        p_path = Path(p["path"])
        if p_path.is_dir():
            p["git_info"] = get_git_details(p_path)
            p["exists"] = True
        else:
            p["git_info"] = None
            p["exists"] = False
        enriched.append(p)

    return enriched

def register_custom_project(path_or_url: str, custom_name: Optional[str] = None, device_origin: Optional[str] = None, token: Optional[str] = None) -> Dict[str, Any]:
    """Collega manualmente un progetto (percorso su disco, share di rete o repo Git).
    I repo Git vengono clonati in GIT_CLONES_DIR così explorer, file e chat funzionano."""
    init_db()
    clean_target = path_or_url.strip()

    # Se è un URL Git
    if clean_target.startswith(("http://", "https://", "git@")) or clean_target.endswith(".git"):
        name = custom_name or clean_target.split("/")[-1].replace(".git", "")
        dest = clone_or_update_git_repo(clean_target, name, token)
        p_id = str(uuid.uuid5(uuid.NAMESPACE_URL, clean_target.lower()))
        git_info = get_git_details(dest)
        item = upsert_project(
            project_id=p_id,
            name=name,
            path=str(dest),
            project_type="git",
            device_origin=device_origin or "Repository Remoto (Git)",
            description=f"Repository Git clonato in {dest} — {clean_target}",
            tech_stack=["Git", "Cloud"],
            git_url=clean_target,
            git_branch=(git_info or {}).get("branch"),
            is_favorite=1
        )
        return item

    # Se è un percorso locale o share di rete (es. \\PC-SERVER\Projects o D:\progetti)
    folder = Path(clean_target)
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Il percorso specificato non esiste o non è una cartella accessibile: {clean_target}")

    resolved = folder.resolve()
    forbidden_roots = {Path(resolved.anchor)}
    for sys_dir in [
        os.environ.get("SystemRoot", r"C:\Windows"),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        "/etc", "/proc", "/sys", "/dev", "/bin", "/sbin", "/usr", "/boot"
    ]:
        if sys_dir:
            try:
                forbidden_roots.add(Path(sys_dir).resolve())
            except Exception:
                pass
    for bad in forbidden_roots:
        if resolved == bad or (bad != Path(resolved.anchor) and bad in resolved.parents):
            raise PermissionError("Percorso di sistema non consentito come workspace progetto.")

    meta = inspect_folder_project(folder, device_label=device_origin)
    if custom_name:
        meta["name"] = custom_name

    item = upsert_project(
        project_id=meta["id"],
        name=meta["name"],
        path=meta["path"],
        project_type="local" if not str(clean_target).startswith("\\\\") else "network_share",
        device_origin=device_origin or meta["device_origin"],
        description=meta["description"],
        tech_stack=meta["tech_stack"],
        git_url=meta["git_url"],
        git_branch=meta["git_branch"],
        is_favorite=1
    )
    return item

def get_project_file_tree(project_id: str, max_depth: int = 3) -> Dict[str, Any]:
    """Genera l'albero di cartelle e file per l'esplorazione del codice."""
    proj = get_db_project(project_id)
    if not proj:
        raise ValueError("Progetto non trovato")

    folder = Path(proj["path"])
    if not folder.is_dir():
        raise FileNotFoundError(f"La cartella del progetto non è accessibile su questo host: {folder}")

    def build_tree(current: Path, depth: int):
        if depth > max_depth:
            return []
        items = []
        try:
            entries = sorted(list(current.iterdir()), key=lambda x: (not x.is_dir(), x.name.lower()))
            for entry in entries:
                if entry.name.startswith(".") or entry.name in IGNORED_DIRS:
                    continue
                rel_path = str(entry.relative_to(folder)).replace("\\", "/")
                if entry.is_dir():
                    items.append({
                        "name": entry.name,
                        "path": rel_path,
                        "type": "directory",
                        "children": build_tree(entry, depth + 1)
                    })
                else:
                    try:
                        sz = entry.stat().st_size
                    except Exception:
                        sz = 0
                    items.append({
                        "name": entry.name,
                        "path": rel_path,
                        "type": "file",
                        "size": sz,
                        "extension": entry.suffix.lower()
                    })
        except Exception as e:
            logger.warning(f"Errore lettura cartella {current}: {e}")
        return items

    return {
        "project_id": project_id,
        "name": proj["name"],
        "path": proj["path"],
        "tree": build_tree(folder, 1)
    }

def read_project_file_content(project_id: str, rel_path: str, max_chars: int = 150000) -> Dict[str, Any]:
    """Legge in modo sicuro il contenuto di un file di progetto per visualizzazione e analisi AI."""
    proj = get_db_project(project_id)
    if not proj:
        raise ValueError("Progetto non trovato")

    base_folder = Path(proj["path"]).resolve()
    target_file = (base_folder / rel_path).resolve()

    # Prevenzione Path Traversal rigorosa (evita bypass per prefisso di stringa)
    try:
        target_file.relative_to(base_folder)
    except ValueError:
        raise PermissionError("Accesso negato: percorso non consentito")

    if not target_file.is_file():
        raise FileNotFoundError(f"File non trovato: {rel_path}")

    # Rilevamento binario rapido
    binary_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf", ".exe", ".dll", ".gguf", ".safetensors", ".zip", ".tar", ".gz"}
    if target_file.suffix.lower() in binary_exts:
        return {
            "name": target_file.name,
            "path": rel_path,
            "is_binary": True,
            "size": target_file.stat().st_size,
            "content": f"[File binario / multimediale: {target_file.name} ({round(target_file.stat().st_size/1024, 1)} KB)]"
        }

    try:
        content = target_file.read_text(encoding="utf-8", errors="replace")
        truncated = len(content) > max_chars
        return {
            "name": target_file.name,
            "path": rel_path,
            "is_binary": False,
            "size": target_file.stat().st_size,
            "content": content[:max_chars],
            "truncated": truncated,
            "extension": target_file.suffix.lower()
        }
    except Exception as e:
        raise RuntimeError(f"Errore lettura file: {e}")

def build_project_context_summary(project_id: str) -> str:
    """Compila il contesto base del progetto."""
    return build_project_deep_context(project_id)

def build_project_deep_context(project_id: str, user_message: Optional[str] = None) -> str:
    """
    Compila un contesto approfondito, verificato e arricchito con file sorgente reali
    dal disco host, da iniettare nel prompt di sistema dell'assistente AI.
    """
    proj = get_db_project(project_id)
    if not proj:
        return ""

    p_path = Path(proj["path"])
    lines = [
        "============================================================",
        f"=== CONTESTO PROGETTO ATTIVO: {proj['name']} ===",
        "============================================================",
        f"Nome Progetto: {proj['name']}",
        f"Percorso Assoluto su Disco Host: {proj['path']}",
        f"Stack Tecnologico: {', '.join(proj.get('tech_stack', []))}",
        f"Dispositivo / Nodo di Origine: {proj.get('device_origin', 'Workstation Host')}",
    ]

    if not p_path.is_dir():
        if proj.get("git_url"):
            lines.append(f"Repository Git Remoto: {proj['git_url']}")
            lines.append(f"Branch: {proj.get('git_branch', 'main')}")
        lines.append("============================================================")
        return "\n".join(lines)

    # 1. Informazioni Git live
    git = get_git_details(p_path)
    if git:
        lines.append(f"Git Branch Attivo: {git['branch']} ({'Pulito' if git['is_clean'] else f'{git['modified_count']} file modificati/non committati'})")
        if git.get("last_commit"):
            lines.append(f"Ultimo Commit Git: {git['last_commit']}")
        if git.get("remote_url"):
            lines.append(f"Git Remote Origin: {git['remote_url']}")

    # 2. Albero dei file del repository (Top 3 livelli)
    try:
        tree_lines = []
        def render_tree(curr: Path, prefix: str = "", depth: int = 1):
            if depth > 3:
                return
            entries = sorted(list(curr.iterdir()), key=lambda x: (not x.is_dir(), x.name.lower()))
            entries = [e for e in entries if not e.name.startswith(".") and e.name not in IGNORED_DIRS]
            for i, entry in enumerate(entries[:25]):
                connector = "\\-- " if i == len(entries) - 1 else "+-- "
                if entry.is_dir():
                    tree_lines.append(f"{prefix}{connector}{entry.name}/")
                    sub_prefix = prefix + ("    " if i == len(entries) - 1 else "|   ")
                    render_tree(entry, sub_prefix, depth + 1)
                else:
                    tree_lines.append(f"{prefix}{connector}{entry.name}")

        render_tree(p_path)
        if tree_lines:
            lines.append("\n--- STRUTTURA DEL REPOSITORY (ALBERO FILE) ---")
            lines.extend(tree_lines[:45])
            if len(tree_lines) > 45:
                lines.append(f"... (+ altri {len(tree_lines) - 45} elementi nel filesystem)")
    except Exception as e:
        logger.warning(f"Errore generazione albero per prompt: {e}")

    # 3. Lettura diretta del README.md reale
    for readme_name in ["README.md", "readme.md", "README.txt"]:
        rf = p_path / readme_name
        if rf.is_file():
            try:
                readme_text = rf.read_text(encoding="utf-8", errors="replace")
                if readme_text.strip():
                    lines.append("\n--- DOCUMENTAZIONE PRINCIPALE (README.md) ---")
                    lines.append(readme_text[:4000])
                    if len(readme_text) > 4000:
                        lines.append("\n[... resto del README omesso per limiti di lunghezza ...]")
                    break
            except Exception:
                pass

    # 4. Manifesti di progetto (package.json / requirements.txt)
    for pkg_cand in [p_path / "package.json", p_path / "frontend" / "package.json"]:
        if pkg_cand.is_file():
            try:
                with open(pkg_cand, "r", encoding="utf-8", errors="ignore") as f:
                    pj = json.load(f)
                    lines.append(f"\n--- MANIFESTO PACCHETTI ({pkg_cand.relative_to(p_path)}) ---")
                    if pj.get("name"):
                        lines.append(f"Package Name: {pj.get('name')}")
                    if pj.get("description"):
                        lines.append(f"Descrizione: {pj.get('description')}")
                    if pj.get("scripts"):
                        lines.append(f"Scripts: {json.dumps(pj.get('scripts'))}")
                    if pj.get("dependencies"):
                        lines.append(f"Dependencies: {list(pj.get('dependencies', {}).keys())[:25]}")
                    break
            except Exception:
                pass

    for req_cand in [p_path / "requirements.txt", p_path / "backend" / "requirements.txt", p_path / "pyproject.toml"]:
        if req_cand.is_file():
            try:
                req_text = req_cand.read_text(encoding="utf-8", errors="replace").strip()
                if req_text:
                    lines.append(f"\n--- DIPENDENZE PYTHON ({req_cand.relative_to(p_path)}) ---")
                    lines.append(req_text[:1500])
                    break
            except Exception:
                pass

    # 5. Lettura dinamica di file citati dall'utente nel messaggio (on-demand file injection)
    if user_message:
        msg_lower = user_message.lower()
        candidate_files = []
        try:
            for root, dirs, files in os.walk(str(p_path)):
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
                for f in files:
                    # Se il nome file esatto (es. App.tsx, main.py, database.py) compare nel messaggio
                    if f.lower() in msg_lower and len(f) > 3:
                        candidate_files.append(Path(root) / f)
                        if len(candidate_files) >= 3:
                            break
                if len(candidate_files) >= 3:
                    break
        except Exception:
            pass

        for c_file in candidate_files:
            try:
                rel = c_file.relative_to(p_path)
                if c_file.suffix.lower() in {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".html", ".css", ".yaml", ".yml", ".toml", ".sh", ".bat"}:
                    f_content = c_file.read_text(encoding="utf-8", errors="replace")
                    lines.append(f"\n=== CONTENUTO FILE RICHIESTO DALL'UTENTE: {rel} (LETTO DIRETTAMENTE DA DISCO) ===")
                    lines.append(f_content[:6000])
                    if len(f_content) > 6000:
                        lines.append(f"\n[... file {rel} troncato a 6000 caratteri ...]")
                    lines.append("================================================================================")
            except Exception:
                pass

    # 6. Direttive tassative di grounding e anti-allucinazione
    lines.extend([
        "\n[DIRETTIVE VINCOLANTI SULL'ACCESSO AI FILE E ATTENDIBILITÀ]:",
        f"- HAI ACCESSO DIRETTO AI FILE SUL DISCO HOST: I dettagli, il codice, l'albero e la documentazione sopra riportati sono stati letti DIRETTAMENTE dal percorso '{p_path}' in tempo reale.",
        "- NON DIRE MAI 'Non ho accesso ai file effettivi del progetto', 'Posso basarmi solo sul nome', o frasi simili, poiché hai a disposizione tutti i dati reali del codice e dell'architettura.",
        "- IGNORA QUALSIASI SUGGESTIONE DAL NOME DELLA CARTELLA GENITORE: Se la cartella superiore si chiama 'Revers Engineer app', non dedurre che sia un disassemblatore di malware o uno strumento come IDA/Ghidra. Il progetto reale è descritto dal README e dai sorgenti inclusi sopra.",
        "- Rispondi in italiano con massima precisione tecnica, riferendoti ai file, alle cartelle, ai componenti e alle funzionalità effettivamente presenti nel repository."
    ])
    lines.append("============================================================")

    return "\n".join(lines)

def detect_lan_ip() -> str:
    """Rileva automaticamente l'indirizzo IP locale nella rete LAN."""
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    return lan_ip


def _find_tailscale_exe() -> str:
    for cand in [
        "tailscale",
        r"C:\Program Files\Tailscale\tailscale.exe",
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
    ]:
        if cand == "tailscale" or os.path.isfile(cand):
            return cand
    return "tailscale"


_TS_IP_CACHE: Optional[str] = None
_TS_DNS_CACHE: Optional[str] = None


def detect_tailscale_ip() -> Optional[str]:
    """Rileva dinamicamente l'eventuale IP Tailscale (range CGNAT 100.64.0.0/10) su questo host."""
    global _TS_IP_CACHE
    ts_bin = _find_tailscale_exe()
    try:
        out = subprocess.check_output([ts_bin, "ip", "-4"], text=True, stderr=subprocess.DEVNULL, timeout=3.0).strip()
        if out:
            first = out.splitlines()[0].strip()
            if first:
                _TS_IP_CACHE = first
                return first
    except Exception:
        pass

    try:
        import ipaddress
        cgnat = ipaddress.ip_network("100.64.0.0/10")
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip_str = info[4][0]
            try:
                if ipaddress.ip_address(ip_str) in cgnat:
                    _TS_IP_CACHE = ip_str
                    return ip_str
            except Exception:
                pass
    except Exception:
        pass
    return _TS_IP_CACHE


def detect_tailscale_dns() -> Optional[str]:
    """Rileva il dominio MagicDNS Tailscale (necessario per certificati HTTPS e WebGPU mobile)."""
    global _TS_DNS_CACHE
    ts_bin = _find_tailscale_exe()
    try:
        raw = subprocess.check_output([ts_bin, "status", "--json"], text=True, stderr=subprocess.DEVNULL, timeout=3.0)
        data = json.loads(raw)
        cert_domains = data.get("CertDomains") or []
        if cert_domains:
            _TS_DNS_CACHE = str(cert_domains[0]).rstrip(".")
            return _TS_DNS_CACHE
        dns_name = (data.get("Self") or {}).get("DNSName") or ""
        if dns_name:
            _TS_DNS_CACHE = str(dns_name).rstrip(".")
            return _TS_DNS_CACHE
    except Exception:
        pass
    return _TS_DNS_CACHE


def get_https_cert_paths() -> Optional[Dict[str, str]]:
    """Verifica se esistono certificati TLS in ./certs/ per servire WebGPU/Client-Hints via HTTPS."""
    certs_dir = Path(__file__).resolve().parent.parent / "certs"
    if not certs_dir.is_dir():
        return None
    crts = sorted(list(certs_dir.glob("*.crt")) + list(certs_dir.glob("*.pem")))
    keys = sorted(certs_dir.glob("*.key"))
    for crt in crts:
        if crt.name.endswith("-key.pem"):
            continue
        stem = crt.stem
        matching_key = certs_dir / f"{stem}.key"
        if matching_key.is_file():
            return {"certfile": str(crt), "keyfile": str(matching_key)}
    if crts and keys:
        return {"certfile": str(crts[0]), "keyfile": str(keys[0])}
    return None


def get_network_device_status() -> Dict[str, Any]:
    """Fornisce le coordinate di rete per connettere N dispositivi (telefoni, tablet, laptop, PC remoti)."""
    hostname = socket.gethostname()
    lan_ip = detect_lan_ip()
    tailscale_ip = detect_tailscale_ip()
    tailscale_dns = detect_tailscale_dns()
    tls_certs = get_https_cert_paths()
    gpu_label = _detect_gpu_label()

    https_host = tailscale_dns or tailscale_ip or lan_ip
    https_url = f"https://{https_host}:8000" if tls_certs else (f"https://{tailscale_dns}" if tailscale_dns else None)

    devices = [
        {
            "id": "host-workstation",
            "name": f"Workstation GPU ({hostname})",
            "type": "server_gpu",
            "ip": lan_ip,
            "status": "online",
            "is_current_host": True
        }
    ]
    if tailscale_ip:
        devices.append({
            "id": "tailscale-node",
            "name": "Rete Protetta Tailscale (Accesso Globale)",
            "type": "vpn_node",
            "ip": tailscale_ip,
            "dns_name": tailscale_dns,
            "status": "online",
            "is_current_host": False
        })
    devices.append({
        "id": "mobile-client",
        "name": "Dispositivi Mobili (Android APK / Web)",
        "type": "mobile_client",
        "status": "ready",
        "hint": (
            f"Apri {https_url or (tailscale_ip + ':8000') if tailscale_ip else ('http://' + lan_ip + ':8000')}"
        ) + " da qualunque telefono o laptop per accedere ai progetti.",
        "is_current_host": False
    })

    return {
        "host_name": hostname,
        "server_role": f"OmniLocal Host Node ({gpu_label})",
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "tailscale_dns": tailscale_dns,
        "https_configured": bool(tls_certs),
        "https_url": https_url,
        "lan_url": f"http://{lan_ip}:8000",
        "tailscale_url": f"http://{tailscale_ip}:8000" if tailscale_ip else None,
        "localhost_url": "http://127.0.0.1:8000",
        "tailscale_active": bool(tailscale_ip),
        "connected_devices": devices
    }
