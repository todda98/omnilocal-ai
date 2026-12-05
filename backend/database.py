import sqlite3
import uuid
import shutil
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
try:
    from config import load_config
    DB_PATH = Path(load_config().get("database_path", Path(__file__).parent / "app_data.db"))
except Exception:
    DB_PATH = Path(__file__).parent / "app_data.db"

# Migrazione trasparente dal vecchio database se presente
OLD_DB_PATH = Path(__file__).parent / "unsloth_phone.db"
if OLD_DB_PATH.is_file() and not DB_PATH.is_file():
    try:
        shutil.copy2(OLD_DB_PATH, DB_PATH)
    except Exception:
        pass

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                project_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        # Migrazione colonna project_id se non presente
        try:
            cursor.execute("ALTER TABLE conversations ADD COLUMN project_id TEXT")
        except Exception:
            pass
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                reasoning_content TEXT,
                model TEXT,
                tool_events TEXT,
                telemetry TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
        """)
        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN tool_events TEXT")
        except Exception:
            pass
        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN telemetry TEXT")
        except Exception:
            pass
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                path TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL DEFAULT 'local',
                device_origin TEXT DEFAULT 'Workstation V100',
                description TEXT,
                tech_stack TEXT,
                git_url TEXT,
                git_branch TEXT,
                is_favorite INTEGER DEFAULT 0,
                last_scanned_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        # Valori predefiniti globali
        defaults = {
            "temperature": "0.7",
            "max_tokens": "4096",
            "context_window": "51200",
            "reasoning_effort": "medium",
            "web_search": "off",
            "agent_mode": "on",
            "agent_access_level": "full",
            "restriction_level": "uncensored",
            "default_chat_model": "Qwen3.8-27B-ABLITERATED-GGUF",
            "default_image_model": "unsloth/Qwen-Image-2.1",
            "default_device_target": "server"
        }
        for k, v in defaults.items():
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.commit()

def get_settings() -> Dict[str, str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        return {row["key"]: row["value"] for row in rows}

def save_settings(settings_dict: Dict[str, Any]):
    with get_connection() as conn:
        cursor = conn.cursor()
        for k, v in settings_dict.items():
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
        conn.commit()

def list_conversations() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, model, project_id, created_at, updated_at
            FROM conversations
            ORDER BY updated_at DESC
        """)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def get_conversation(conv_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, title, model, project_id, created_at, updated_at FROM conversations WHERE id = ?", (conv_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return dict(row)

def create_conversation(title: str = "Nuova Chat", model: str = "Qwen3.8-27B-ABLITERATED-GGUF", project_id: Optional[str] = None) -> Dict[str, Any]:
    conv_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO conversations (id, title, model, project_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (conv_id, title, model, project_id, now, now))
        conn.commit()
    return {"id": conv_id, "title": title, "model": model, "project_id": project_id, "created_at": now, "updated_at": now}

def update_conversation_project(conv_id: str, project_id: Optional[str]):
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE conversations
            SET project_id = ?, updated_at = ?
            WHERE id = ?
        """, (project_id, now, conv_id))
        conn.commit()

def update_conversation_title(conv_id: str, title: str):
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE conversations
            SET title = ?, updated_at = ?
            WHERE id = ?
        """, (title, now, conv_id))
        conn.commit()

def touch_conversation(conv_id: str):
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()

def delete_conversation(conv_id: str):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
        cursor.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        conn.commit()

def get_messages(conv_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, conversation_id, role, content, reasoning_content, model, tool_events, telemetry, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
        """, (conv_id,))
        rows = cursor.fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            for col, empty_val in (("tool_events", []), ("telemetry", None)):
                raw_val = item.get(col)
                if raw_val:
                    try:
                        item[col] = json.loads(raw_val)
                    except Exception:
                        item[col] = empty_val
                else:
                    item[col] = empty_val
            result.append(item)
        return result

def add_message(
    conv_id: str,
    role: str,
    content: str,
    reasoning_content: Optional[str] = None,
    model: Optional[str] = None,
    tool_events: Optional[List[Dict[str, Any]]] = None,
    telemetry: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    msg_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    tool_events_json = json.dumps(tool_events, ensure_ascii=False) if tool_events else None
    telemetry_json = json.dumps(telemetry, ensure_ascii=False) if telemetry else None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO messages (id, conversation_id, role, content, reasoning_content, model, tool_events, telemetry, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (msg_id, conv_id, role, content, reasoning_content, model, tool_events_json, telemetry_json, now))
        cursor.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()
    return {
        "id": msg_id,
        "conversation_id": conv_id,
        "role": role,
        "content": content,
        "reasoning_content": reasoning_content,
        "model": model,
        "tool_events": tool_events or [],
        "telemetry": telemetry,
        "created_at": now
    }

def save_media_image(
    prompt: str,
    model_id: str,
    model_name: str,
    filename: str,
    url: str,
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    guidance: float = 3.5,
    seed: Optional[int] = None
) -> Dict[str, Any]:
    img_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS media_gallery (
                id TEXT PRIMARY KEY,
                prompt TEXT NOT NULL,
                model_id TEXT NOT NULL,
                model_name TEXT NOT NULL,
                filename TEXT NOT NULL,
                url TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                steps INTEGER NOT NULL,
                guidance REAL NOT NULL,
                seed INTEGER,
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            INSERT INTO media_gallery (id, prompt, model_id, model_name, filename, url, width, height, steps, guidance, seed, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (img_id, prompt, model_id, model_name, filename, url, width, height, steps, guidance, seed, now))
        conn.commit()
    return {
        "id": img_id,
        "prompt": prompt,
        "model_id": model_id,
        "model_name": model_name,
        "filename": filename,
        "url": url,
        "width": width,
        "height": height,
        "steps": steps,
        "guidance": guidance,
        "seed": seed,
        "created_at": now
    }

def list_media_gallery(limit: int = 50) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS media_gallery (
                id TEXT PRIMARY KEY,
                prompt TEXT NOT NULL,
                model_id TEXT NOT NULL,
                model_name TEXT NOT NULL,
                filename TEXT NOT NULL,
                url TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                steps INTEGER NOT NULL,
                guidance REAL NOT NULL,
                seed INTEGER,
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            SELECT id, prompt, model_id, model_name, filename, url, width, height, steps, guidance, seed, created_at
            FROM media_gallery
            ORDER BY created_at DESC
            LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def delete_media_image(img_id: str) -> Optional[str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT filename FROM media_gallery WHERE id = ?", (img_id,))
        row = cursor.fetchone()
        filename = row["filename"] if row else None
        if filename:
            cursor.execute("DELETE FROM media_gallery WHERE id = ?", (img_id,))
            conn.commit()
        return filename

# --- GESTIONE PROGETTI MULTI-DISPOSITIVO ---

def upsert_project(
    project_id: str,
    name: str,
    path: str,
    project_type: str = "local",
    device_origin: str = "Workstation V100",
    description: Optional[str] = None,
    tech_stack: Optional[List[str]] = None,
    git_url: Optional[str] = None,
    git_branch: Optional[str] = None,
    is_favorite: Optional[int] = None
) -> Dict[str, Any]:
    import json
    now = datetime.utcnow().isoformat()
    tech_json = json.dumps(tech_stack or [])
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, is_favorite FROM projects WHERE path = ? OR id = ?", (path, project_id))
        existing = cursor.fetchone()
        if existing:
            fav = existing["is_favorite"] if is_favorite is None else is_favorite
            cursor.execute("""
                UPDATE projects
                SET name = ?, type = ?, device_origin = ?, description = COALESCE(?, description),
                    tech_stack = ?, git_url = COALESCE(?, git_url), git_branch = COALESCE(?, git_branch),
                    is_favorite = ?, last_scanned_at = ?
                WHERE id = ?
            """, (name, project_type, device_origin, description, tech_json, git_url, git_branch, fav, now, existing["id"]))
            project_id = existing["id"]
        else:
            fav = 1 if is_favorite == 1 else 0
            cursor.execute("""
                INSERT INTO projects (
                    id, name, path, type, device_origin, description, tech_stack,
                    git_url, git_branch, is_favorite, last_scanned_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (project_id, name, path, project_type, device_origin, description, tech_json, git_url, git_branch, fav, now, now))
        conn.commit()
        return get_db_project(project_id)

def list_db_projects() -> List[Dict[str, Any]]:
    import json
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, name, path, type, device_origin, description, tech_stack, git_url, git_branch, is_favorite, last_scanned_at, created_at
            FROM projects
            ORDER BY is_favorite DESC, name ASC
        """)
        rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["tech_stack"] = json.loads(d.get("tech_stack") or "[]")
            except Exception:
                d["tech_stack"] = []
            result.append(d)
        return result

def get_db_project(project_id: str) -> Optional[Dict[str, Any]]:
    import json
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE id = ? OR path = ?", (project_id, project_id))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["tech_stack"] = json.loads(d.get("tech_stack") or "[]")
        except Exception:
            d["tech_stack"] = []
        return d

def delete_db_project(project_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cursor.rowcount > 0

def toggle_project_favorite(project_id: str) -> Optional[bool]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT is_favorite FROM projects WHERE id = ?", (project_id,))
        row = cursor.fetchone()
        if not row:
            return None
        new_fav = 0 if row["is_favorite"] == 1 else 1
        cursor.execute("UPDATE projects SET is_favorite = ? WHERE id = ?", (new_fav, project_id))
        conn.commit()
        return new_fav == 1

