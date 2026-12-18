"""Router REST per Skills (SKILL.md), Regole (AGENTS.md), Hooks e Plugin Manager."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import extensions_engine
import mcp_client

router = APIRouter()


class PluginToggleIn(BaseModel):
    enabled: bool


class StarterInstallIn(BaseModel):
    dir: str


class PluginCreateIn(BaseModel):
    dir_name: str = ""
    name: str
    version: str = "1.0.0"
    category: str = "Custom"
    description: str = ""
    skills: List[Dict[str, Any]] = Field(default_factory=list)
    rules: List[Dict[str, Any]] = Field(default_factory=list)
    hooks: List[Dict[str, Any]] = Field(default_factory=list)
    mcp_config: Optional[Dict[str, Any]] = None


class SkillUpsertIn(BaseModel):
    name: str
    description: str
    body: str
    tags: List[str] = Field(default_factory=list)


class SkillImportIn(BaseModel):
    source: str


class RuleUpsertIn(BaseModel):
    filename: str
    body: str
    trigger: str = "always_on"
    description: str = ""


class HookUpsertIn(BaseModel):
    id: str = ""
    event: str = "pre_tool"
    tool_pattern: str = ".*"
    arg_pattern: str = ""
    action: str = "warn"
    message: str = ""
    command: str = ""
    enabled: bool = True


@router.get("/api/extensions/overview")
def api_extensions_overview(workspace_dir: Optional[str] = None):
    plugins = extensions_engine.list_plugins()
    installed_dirs = {p["dir"] for p in plugins}
    starters = [
        {
            "dir": s["dir"],
            "name": s["name"],
            "version": s.get("version", "1.0.0"),
            "category": s.get("category", "Starter"),
            "description": s.get("description", ""),
            "installed": s["dir"] in installed_dirs,
            "skills_count": len(s.get("skills") or []),
            "rules_count": len(s.get("rules") or []),
            "hooks_count": len(s.get("hooks") or []),
            "has_mcp": bool(s.get("mcp_config")),
        }
        for s in extensions_engine.STARTER_PLUGINS
    ]
    return {
        "plugins": plugins,
        "starters": starters,
        "skills": extensions_engine.list_skills(workspace_dir=workspace_dir),
        "rules": extensions_engine.list_rules(workspace_dir=workspace_dir),
        "hooks": extensions_engine.list_hooks(),
        "recent_hook_events": extensions_engine.get_recent_hook_events(25),
        "root_dir": str(extensions_engine.get_extensions_root()),
    }


@router.post("/api/extensions/plugins/install-starter")
def api_install_starter_plugin(req: StarterInstallIn):
    try:
        plugin = extensions_engine.install_starter_plugin(req.dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    # Se il plugin include un mcp_config.json, importalo in modo idempotente
    pdir = extensions_engine.get_extensions_root() / "plugins" / plugin["dir"]
    mfile = pdir / "mcp_config.json"
    imported_mcp = 0
    if mfile.is_file():
        try:
            res = mcp_client.import_mcp_config_json(mfile.read_text(encoding="utf-8"), owner_id="default")
            imported_mcp = res.get("imported", 0)
        except Exception:
            imported_mcp = 0
    return {"ok": True, "plugin": plugin, "imported_mcp": imported_mcp}


@router.post("/api/extensions/plugins/create")
def api_create_plugin(req: PluginCreateIn):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Nome plugin obbligatorio.")
    plugin = extensions_engine.create_plugin_bundle(
        dir_name=req.dir_name or req.name,
        name=req.name,
        version=req.version,
        category=req.category,
        description=req.description,
        skills=req.skills,
        rules=req.rules,
        hooks=req.hooks,
        mcp_config=req.mcp_config,
    )
    return {"ok": True, "plugin": plugin}


@router.post("/api/extensions/plugins/{plugin_dir}/toggle")
def api_toggle_plugin(plugin_dir: str, req: PluginToggleIn):
    try:
        res = extensions_engine.toggle_plugin(plugin_dir, req.enabled)
        return {"ok": True, **res}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/api/extensions/plugins/{plugin_dir}")
def api_delete_plugin(plugin_dir: str):
    ok = extensions_engine.delete_plugin(plugin_dir)
    if not ok:
        raise HTTPException(status_code=404, detail="Plugin non trovato.")
    return {"ok": True}


@router.get("/api/extensions/skills/{name}")
def api_read_skill(name: str, workspace_dir: Optional[str] = None):
    sk = extensions_engine.read_skill_content(name, workspace_dir=workspace_dir)
    if not sk:
        raise HTTPException(status_code=404, detail=f"Skill '{name}' non trovata.")
    return sk


@router.post("/api/extensions/skills")
def api_upsert_skill(req: SkillUpsertIn):
    if not req.name.strip() or not req.body.strip():
        raise HTTPException(status_code=400, detail="Nome e contenuto della skill sono obbligatori.")
    sk = extensions_engine.save_global_skill(req.name, req.description, req.body, req.tags)
    return {"ok": True, "skill": sk}


@router.post("/api/extensions/skills/import")
def api_import_skills(req: SkillImportIn):
    try:
        res = extensions_engine.import_skills_from_source(req.source)
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Errore importazione skill: {exc}")


@router.delete("/api/extensions/skills/{name}")
def api_delete_skill(name: str):
    if not extensions_engine.delete_global_skill(name):
        raise HTTPException(status_code=404, detail="Skill globale non trovata.")
    return {"ok": True}


@router.post("/api/extensions/rules")
def api_upsert_rule(req: RuleUpsertIn):
    if not req.filename.strip() or not req.body.strip():
        raise HTTPException(status_code=400, detail="Nome file e contenuto della regola sono obbligatori.")
    rl = extensions_engine.save_global_rule(req.filename, req.body, req.trigger, req.description)
    return {"ok": True, "rule": rl}


@router.delete("/api/extensions/rules/{filename}")
def api_delete_rule(filename: str):
    if not extensions_engine.delete_global_rule(filename):
        raise HTTPException(status_code=404, detail="Regola globale non trovata.")
    return {"ok": True}


@router.post("/api/extensions/hooks")
def api_upsert_hook(req: HookUpsertIn):
    entry = extensions_engine.save_global_hook(req.model_dump())
    return {"ok": True, "hook": entry}


@router.delete("/api/extensions/hooks/{hook_id}")
def api_delete_hook(hook_id: str):
    if not extensions_engine.delete_global_hook(hook_id):
        raise HTTPException(status_code=404, detail="Hook globale non trovato.")
    return {"ok": True}
