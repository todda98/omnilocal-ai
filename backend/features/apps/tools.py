"""Strumenti agente per l'app Spese e per App Factory (app web create dall'AI)."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from . import factory, service

TOOL_NAMES = {
    "expense_tracker_summary",
    "expense_tracker_search_transactions",
    "program_factory_create",
    "program_factory_write_files",
    "program_factory_read_file",
    "app_list",
    "app_state_get",
    "app_state_set",
}

_PROTECTED_STATE_APPS = {"expense-tracker"}


def _dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def _opt_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _files_arg(value: Any) -> Dict[str, str]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except Exception:
            raise ValueError("Il parametro 'files' deve essere un oggetto JSON {percorso: contenuto}")
    if not isinstance(value, dict):
        raise ValueError("Il parametro 'files' deve essere un oggetto JSON {percorso: contenuto}")
    return value


def handle_tool(name: str, args: Dict[str, Any], owner_id: str = "default") -> Optional[str]:
    if name not in TOOL_NAMES:
        return None
    args = args or {}
    try:
        if name == "expense_tracker_summary":
            try:
                recent_limit = int(args.get("recent_limit") or 20)
            except (TypeError, ValueError):
                recent_limit = 20
            return _dumps(service.finance_summary(
                owner_id,
                period=str(args.get("period") or "current"),
                recent_limit=recent_limit,
            ))
        if name == "expense_tracker_search_transactions":
            try:
                limit = int(args.get("limit") or 50)
            except (TypeError, ValueError):
                limit = 50
            return _dumps(service.search_transactions(
                owner_id,
                query=str(args.get("query") or ""),
                category=str(args.get("category") or ""),
                date_from=str(args.get("date_from") or ""),
                date_to=str(args.get("date_to") or ""),
                account=str(args.get("account") or ""),
                min_amount=_opt_float(args.get("min_amount")),
                max_amount=_opt_float(args.get("max_amount")),
                limit=limit,
            ))
        if name == "program_factory_create":
            return _dumps(factory.create_app(
                owner_id,
                name=str(args.get("name") or ""),
                description=str(args.get("description") or ""),
                slug=str(args.get("slug") or "").strip() or None,
                template=str(args.get("template") or "static"),
            ))
        if name == "program_factory_write_files":
            return _dumps(factory.write_files(
                owner_id,
                str(args.get("slug") or ""),
                _files_arg(args.get("files")),
            ))
        if name == "program_factory_read_file":
            return _dumps(factory.read_file(
                str(args.get("slug") or ""),
                str(args.get("path") or ""),
                int(args.get("max_chars") or 20000),
            ))
        if name == "app_list":
            apps_out = []
            if factory.PROGRAMS_ROOT.is_dir():
                for child in sorted(factory.PROGRAMS_ROOT.iterdir()):
                    if not child.is_dir():
                        continue
                    slug = child.name
                    if not factory.SLUG_RE.match(slug):
                        continue
                    meta: Dict[str, Any] = {}
                    manifest = child / "app.json"
                    if manifest.is_file():
                        try:
                            meta = json.loads(manifest.read_text(encoding="utf-8"))
                        except Exception:
                            meta = {}
                    row = service.get_state(owner_id, slug)
                    apps_out.append({
                        "slug": slug,
                        "name": str(meta.get("name") or slug),
                        "description": str(meta.get("description") or ""),
                        "url": f"/apps/{slug}/",
                        "has_state": bool(row and row.get("state") is not None),
                        "updated_at": row.get("updated_at") if row else None,
                    })
            return _dumps({"ok": True, "count": len(apps_out), "apps": apps_out})
        if name == "app_state_get":
            row = service.get_state(owner_id, str(args.get("app_id") or ""))
            if not row:
                return _dumps({"ok": True, "app_id": args.get("app_id"), "state": None, "message": "Nessuno stato salvato per questa app."})
            raw = json.dumps(row.get("state"), ensure_ascii=False)
            max_chars = max(500, min(int(args.get("max_chars") or 12000), 60000))
            truncated = len(raw) > max_chars
            out = {"ok": True, "app_id": args.get("app_id"), "updated_at": row.get("updated_at"), "revision": row.get("revision")}
            if truncated:
                out["state_preview"] = raw[:max_chars]
                out["truncated"] = True
                out["full_chars"] = len(raw)
            else:
                out["state"] = row.get("state")
            return _dumps(out)
        if name == "app_state_set":
            app_id = str(args.get("app_id") or "").strip().lower()
            if not app_id or not factory.SLUG_RE.match(app_id):
                raise ValueError("app_id non valido: usa lo slug dell'app interna (es. 'allenamento').")
            if app_id in _PROTECTED_STATE_APPS:
                raise ValueError(f"Lo stato dell'app di sistema '{app_id}' è protetto da sovrascrittura diretta.")
            raw_state = args.get("state")
            if isinstance(raw_state, str):
                try:
                    raw_state = json.loads(raw_state)
                except Exception:
                    raise ValueError("Il parametro 'state' deve essere un oggetto JSON valido.")
            if not isinstance(raw_state, dict):
                raise ValueError("Il parametro 'state' deve essere un oggetto JSON (dict).")
            merge = True if args.get("merge") is None else bool(args.get("merge"))
            next_state: Dict[str, Any] = dict(raw_state)
            if merge:
                existing = service.get_state(owner_id, app_id)
                cur = existing.get("state") if existing else None
                if isinstance(cur, dict):
                    if isinstance(cur.get("state"), dict) and len(cur) == 1:
                        cur = cur["state"]
                    next_state = {**cur, **raw_state}
            saved = service.save_state(owner_id, app_id, next_state)
            return _dumps({
                "ok": True,
                "app_id": app_id,
                "url": f"/apps/{app_id}/",
                "merged": merge,
                "revision": saved.get("revision"),
                "updated_at": saved.get("updated_at"),
                "keys": list(next_state.keys())[:30],
                "message": f"Stato dell'app '{app_id}' aggiornato con successo.",
            })
    except ValueError as exc:
        return _dumps({"ok": False, "error": str(exc)})
    except Exception as exc:
        return _dumps({"ok": False, "error": f"Errore interno tool {name}: {exc}"})
    return None
