"""Router: progetti workspace, explorer file sandboxato e clip dall'estensione browser."""
import mimetypes
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import memory_manager
import pc_agent
import projects_manager
from database import add_message, create_conversation, list_conversations
from server_core import (
    _BLOCKED_WS_PARTS,
    _classify_workspace_kind,
    _resolve_workspace_safe,
    _save_data_url_upload,
)

router = APIRouter()

_LATEST_EXTENSION_CLIP: Optional[Dict[str, Any]] = None
@router.get("/api/workspace/file")
def api_get_workspace_file(path: str):
    target, rel = _resolve_workspace_safe(path)
    kind = _classify_workspace_kind(target)
    mime_type, _ = mimetypes.guess_type(str(target))
    raw_url = f"/api/workspace/raw/{rel}"
    content: Optional[str] = None
    if kind in ("html", "markdown", "code") or target.suffix.lower() == ".svg":
        content = target.read_text(encoding="utf-8", errors="replace")[:250_000]
    return {
        "ok": True,
        "path": str(target),
        "rel_path": rel,
        "name": target.name,
        "ext": target.suffix.lower(),
        "mime": mime_type or "application/octet-stream",
        "size": target.stat().st_size,
        "kind": kind,
        "raw_url": raw_url,
        "content": content,
    }


@router.get("/api/workspace/raw/{rel_path:path}")
def api_serve_workspace_raw(rel_path: str):
    target, _ = _resolve_workspace_safe(rel_path)
    mime_type, _ = mimetypes.guess_type(str(target))
    if target.suffix.lower() in (".html", ".htm"):
        mime_type = "text/html; charset=utf-8"
    elif target.suffix.lower() == ".svg":
        mime_type = "image/svg+xml"
    elif target.suffix.lower() in (".js", ".mjs"):
        mime_type = "application/javascript; charset=utf-8"
    elif target.suffix.lower() == ".css":
        mime_type = "text/css; charset=utf-8"
    return FileResponse(
        str(target),
        media_type=mime_type or "application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/workspace/recent")
def api_list_recent_workspace_files(limit: int = 24):
    scratch_dir = (pc_agent.DEFAULT_CWD / "scratch").resolve()
    items: List[Dict[str, Any]] = []
    if scratch_dir.exists():
        for root_p, dirnames, filenames in os.walk(scratch_dir):
            dirnames[:] = [d for d in dirnames if not d.startswith("_") and d not in _BLOCKED_WS_PARTS]
            for fn in filenames:
                fp = Path(root_p) / fn
                if fp.suffix.lower() in (".html", ".htm", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".py", ".md"):
                    try:
                        rel = fp.resolve().relative_to(pc_agent.DEFAULT_CWD.resolve()).as_posix()
                        st = fp.stat()
                        items.append({
                            "name": fn,
                            "rel_path": rel,
                            "kind": _classify_workspace_kind(fp),
                            "size": st.st_size,
                            "mtime": st.st_mtime,
                            "raw_url": f"/api/workspace/raw/{rel}",
                        })
                    except OSError:
                        pass
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return {"files": items[: max(1, min(limit, 50))]}


class ExtensionClipRequest(BaseModel):
    title: str = ""
    url: str = ""
    selection: str = ""
    text: str = ""
    screenshot_data_url: Optional[str] = None


@router.post("/api/extension/clip")
def api_extension_clip(req: ExtensionClipRequest):
    global _LATEST_EXTENSION_CLIP
    shot_rel: Optional[str] = None
    if req.screenshot_data_url:
        try:
            shot_rel = _save_data_url_upload(req.screenshot_data_url, "tab_capture.png")
        except Exception:
            shot_rel = None
    _LATEST_EXTENSION_CLIP = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S%f"),
        "title": (req.title or "").strip()[:300],
        "url": (req.url or "").strip()[:1200],
        "selection": (req.selection or "").strip()[:8000],
        "text": (req.text or "").strip()[:24000],
        "screenshot_rel_path": shot_rel,
        "screenshot_url": f"/api/workspace/raw/{shot_rel}" if shot_rel else None,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
    }
    return {"success": True, "clip": _LATEST_EXTENSION_CLIP}


@router.get("/api/extension/latest")
def api_extension_latest():
    return {"clip": _LATEST_EXTENSION_CLIP}

class ProjectConnectRequest(BaseModel):
    path_or_url: str
    name: Optional[str] = None
    device_origin: Optional[str] = None
    token: Optional[str] = None  # PAT GitHub opzionale per repo privati (non persistito)

@router.get("/api/projects")
def api_list_projects(rescan: bool = False):
    """Restituisce tutti i progetti scoperti e registrati con telemetria di rete."""
    if rescan:
        projs = projects_manager.scan_and_sync_projects()
        try:
            memory_manager.index_all_projects_to_memory(force_scan=False)
        except Exception:
            pass
    else:
        projs = projects_manager.list_db_projects()
        if not projs:
            projs = projects_manager.scan_and_sync_projects()
            try:
                memory_manager.index_all_projects_to_memory(force_scan=False)
            except Exception:
                pass
        else:
            for p in projs:
                if p.get("type") == "git":
                    p["exists"] = True
                    continue
                p_path = Path(p["path"])
                try:
                    exists = p_path.is_dir()
                except OSError:
                    exists = False
                p["exists"] = exists
                if exists:
                    p["git_info"] = projects_manager.get_git_details(p_path)
    network = projects_manager.get_network_device_status()
    return {"projects": projs, "count": len(projs), "network": network}

@router.post("/api/projects")
def api_connect_project(req: ProjectConnectRequest):
    """Registra un nuovo percorso di progetto o repository Git."""
    raw_target = (req.path_or_url or "").strip()
    if not raw_target:
        raise HTTPException(status_code=400, detail="Percorso o URL del progetto obbligatorio.")
    try:
        proj = projects_manager.register_custom_project(
            path_or_url=raw_target,
            custom_name=req.name,
            device_origin=req.device_origin,
            token=req.token
        )
        try:
            memory_manager.index_all_projects_to_memory(force_scan=False)
        except Exception:
            pass
        return {"success": True, "project": proj}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete("/api/projects/{project_id}")
def api_delete_project(project_id: str):
    """Rimuove un progetto dal database."""
    success = projects_manager.delete_db_project(project_id)
    if not success:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return {"success": True}

@router.post("/api/projects/{project_id}/favorite")
def api_toggle_favorite_project(project_id: str):
    """Mette o toglie il segnalibro preferito al progetto."""
    res = projects_manager.toggle_project_favorite(project_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return {"success": True, "is_favorite": res}

@router.get("/api/projects/{project_id}/tree")
def api_get_project_tree(project_id: str, depth: int = 3):
    """Restituisce l'albero gerarchico dei file del progetto."""
    try:
        tree = projects_manager.get_project_file_tree(project_id=project_id, max_depth=depth)
        return tree
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/api/projects/{project_id}/file")
def api_read_project_file(project_id: str, path: str):
    """Legge il contenuto di un file di progetto in modo sicuro."""
    try:
        file_data = projects_manager.read_project_file_content(project_id=project_id, rel_path=path)
        return file_data
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/api/projects/{project_id}/chat")
def api_start_project_chat(project_id: str):
    """Inizializza una nuova sessione di chat con l'agente di coding, iniettando l'intero contesto del progetto."""
    proj = projects_manager.get_db_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    context_summary = projects_manager.build_project_context_summary(project_id)
    
    conv_title = f"Progetto: {proj['name']}"
    conv = create_conversation(title=conv_title, project_id=proj["id"])
    
    add_message(
        conv_id=conv["id"],
        role="assistant",
        content=(
            f"📂 **Workspace Connesso:** `{proj['name']}`\n\n"
            f"📍 **Percorso:** `{proj['path']}`\n"
            f"🛠️ **Stack Tecnologico:** {', '.join(proj.get('tech_stack', []))}\n"
            f"💻 **Origine:** {proj.get('device_origin', 'Host')}\n\n"
            "Ho indicizzato l'architettura e i file di questo progetto. Sono a tua disposizione per scrivere codice, analizzare l'architettura, fare reverse engineering o effettuare debug!"
        ),
        model=conv.get("model")
    )
    
    return {
        "conversation_id": conv["id"],
        "title": conv_title,
        "project": proj,
        "context_summary": context_summary
    }

@router.get("/api/projects/{project_id}/chat")
def api_get_project_chat(project_id: str):
    """Riutilizza l'ultima conversazione del progetto (evita chat duplicate a ogni click);
    se non esiste, conversation_id=None e il frontend creerà al volo con la POST."""
    proj = projects_manager.get_db_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    for conv in list_conversations():
        if conv.get("project_id") == project_id:
            return {"conversation_id": conv["id"], "title": conv["title"], "project": proj, "existing": True}
    return {"conversation_id": None, "title": None, "project": proj, "existing": False}

