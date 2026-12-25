import os
import sqlite3
import threading
import uuid
import shutil
import json
import weakref
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Dict, Any
try:
    from config import load_config, DATA_DIR
    _cfg_db = str(load_config().get("database_path") or "").strip()
    DB_PATH = Path(_cfg_db) if _cfg_db else DATA_DIR / "app_data.db"
except Exception:
    DB_PATH = Path(os.environ.get("OMNILOCAL_DATA_DIR", "").strip() or Path(__file__).parent) / "app_data.db"

# Migrazione trasparente dal vecchio database se presente
OLD_DB_PATH = Path(__file__).parent / "unsloth_phone.db"
if OLD_DB_PATH.is_file() and not DB_PATH.is_file():
    try:
        shutil.copy2(OLD_DB_PATH, DB_PATH)
    except Exception:
        pass

# Tassonomia unica dei tipi di ricordo (allineata al prompt di estrazione e a
# memory_v2). Le categorie "goal/constraint/decision" coprono intenzioni
# future, vincoli e scelte tecniche che prima finivano tutte in "fact".
MEMORY_CATEGORIES = (
    "identity", "preference", "goal", "constraint", "project",
    "decision", "rule", "fact", "episode",
)


class MaintenanceModeError(RuntimeError):
    """Sollevata quando il database e' in modalita' manutenzione (es. ripristino in corso)."""


_MAINTENANCE_LOCK = threading.RLock()
_MAINTENANCE_MODE = False
_MAINTENANCE_REASON = ""
_ACTIVE_CONNECTIONS: "weakref.WeakSet[sqlite3.Connection]" = weakref.WeakSet()


class _TrackedConnection(sqlite3.Connection):
    """Connessione SQLite tracciata per consentire chiusura pulita in manutenzione."""

    def close(self) -> None:
        with _MAINTENANCE_LOCK:
            _ACTIVE_CONNECTIONS.discard(self)
        super().close()


def is_maintenance_mode() -> bool:
    with _MAINTENANCE_LOCK:
        return _MAINTENANCE_MODE


def get_maintenance_status() -> Dict[str, Any]:
    with _MAINTENANCE_LOCK:
        return {"active": _MAINTENANCE_MODE, "reason": _MAINTENANCE_REASON}


def enter_maintenance(reason: str = "restore") -> None:
    global _MAINTENANCE_MODE, _MAINTENANCE_REASON
    with _MAINTENANCE_LOCK:
        _MAINTENANCE_MODE = True
        _MAINTENANCE_REASON = reason


def exit_maintenance() -> None:
    global _MAINTENANCE_MODE, _MAINTENANCE_REASON
    with _MAINTENANCE_LOCK:
        _MAINTENANCE_MODE = False
        _MAINTENANCE_REASON = ""


def close_tracked_connections() -> int:
    """Chiude le connessioni SQLite aperte dal processo tramite get_connection()."""
    with _MAINTENANCE_LOCK:
        conns = list(_ACTIVE_CONNECTIONS)
        _ACTIVE_CONNECTIONS.clear()
    closed = 0
    for c in conns:
        try:
            c.close()
            closed += 1
        except Exception:
            pass
    return closed


def get_connection(*, _allow_during_maintenance: bool = False) -> sqlite3.Connection:
    with _MAINTENANCE_LOCK:
        if _MAINTENANCE_MODE and not _allow_during_maintenance:
            raise MaintenanceModeError(
                "Database in manutenzione (ripristino in corso). Riprova tra poco."
            )
    conn = sqlite3.connect(str(DB_PATH), factory=_TrackedConnection, check_same_thread=False)
    with _MAINTENANCE_LOCK:
        if _MAINTENANCE_MODE and not _allow_during_maintenance:
            conn.close()
            raise MaintenanceModeError(
                "Database in manutenzione (ripristino in corso). Riprova tra poco."
            )
        _ACTIVE_CONNECTIONS.add(conn)
    conn.row_factory = sqlite3.Row
    # Spec Fase 2: WAL per letture/scritture concorrenti, enforcement chiavi
    # esterne (ON DELETE CASCADE reali), busy_timeout contro "database is locked".
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db(
    db_path: Optional[Path] = None,
    *,
    record_migration_status: bool = True,
    strict_migrations: bool = False,
) -> List[str]:
    if db_path is not None:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
    else:
        conn = get_connection(_allow_during_maintenance=True)
    try:
        return _init_db_on_connection(
            conn,
            record_migration_status=record_migration_status,
            strict_migrations=strict_migrations,
        )
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _init_db_on_connection(
    conn: sqlite3.Connection,
    *,
    record_migration_status: bool = True,
    strict_migrations: bool = False,
) -> List[str]:
    with conn:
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
        for col_sql in (
            "ALTER TABLE conversations ADD COLUMN project_id TEXT",
            "ALTER TABLE conversations ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'default'",
            "ALTER TABLE conversations ADD COLUMN domain TEXT NOT NULL DEFAULT 'global'",
            "ALTER TABLE conversations ADD COLUMN persona TEXT NOT NULL DEFAULT ''",
        ):
            try:
                cursor.execute(col_sql)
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
                plan_steps TEXT,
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
        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN agent_meta TEXT")
        except Exception:
            pass
        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN plan_steps TEXT")
        except Exception:
            pass
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id)")
        # Spec Fase 2: pulizia orfani accumulati prima dell'attivazione di
        # PRAGMA foreign_keys=ON (message senza conversation esistente).
        cursor.execute("""
            DELETE FROM messages
            WHERE conversation_id NOT IN (SELECT id FROM conversations)
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                path TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL DEFAULT 'local',
                device_origin TEXT DEFAULT 'Workstation',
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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                scope TEXT NOT NULL DEFAULT 'global',
                project_id TEXT,
                category TEXT NOT NULL DEFAULT 'fact',
                content TEXT NOT NULL,
                keywords TEXT DEFAULT '',
                importance INTEGER NOT NULL DEFAULT 3,
                source_conv_id TEXT,
                embedding BLOB,
                embed_model TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        for col_sql in (
            "ALTER TABLE memories ADD COLUMN embedding BLOB",
            "ALTER TABLE memories ADD COLUMN embed_model TEXT DEFAULT ''",
        ):
            try:
                cursor.execute(col_sql)
            except Exception:
                pass
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_scope_proj ON memories(scope, project_id)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_summaries (
                conversation_id TEXT PRIMARY KEY,
                project_id TEXT,
                title TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            DELETE FROM conversation_summaries
            WHERE conversation_id NOT IN (SELECT id FROM conversations)
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS persona_profiles (
                id TEXT PRIMARY KEY,
                label TEXT,
                description TEXT,
                prompt TEXT,
                local_only INTEGER,
                color TEXT,
                voice TEXT DEFAULT '',
                avatar_url TEXT DEFAULT '',
                voice_style TEXT DEFAULT '',
                auto_approve INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        """)
        for col_sql in (
            "ALTER TABLE persona_profiles ADD COLUMN voice TEXT DEFAULT ''",
            "ALTER TABLE persona_profiles ADD COLUMN avatar_url TEXT DEFAULT ''",
            "ALTER TABLE persona_profiles ADD COLUMN voice_style TEXT DEFAULT ''",
            "ALTER TABLE persona_profiles ADD COLUMN auto_approve INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE persona_profiles ADD COLUMN runtime_config TEXT DEFAULT ''",
        ):
            try:
                cursor.execute(col_sql)
            except Exception:
                pass
        # Fase 6: agenti personalizzati (nome, scopo, task ricorrenti) + storico esecuzioni
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS custom_agents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                purpose TEXT NOT NULL DEFAULT '',
                tasks TEXT NOT NULL DEFAULT '[]',
                schedule TEXT NOT NULL DEFAULT 'off',
                schedule_time TEXT NOT NULL DEFAULT '08:00',
                schedule_day INTEGER NOT NULL DEFAULT 1,
                enabled INTEGER NOT NULL DEFAULT 1,
                access_level TEXT NOT NULL DEFAULT 'standard',
                last_run_at TEXT,
                created_at TEXT NOT NULL
            )
        """)
        for col_sql in (
            "ALTER TABLE custom_agents ADD COLUMN voice TEXT DEFAULT ''",
            "ALTER TABLE custom_agents ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'default'",
            "ALTER TABLE custom_agents ADD COLUMN domain TEXT NOT NULL DEFAULT 'global'",
            "ALTER TABLE custom_agents ADD COLUMN local_only INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE custom_agents ADD COLUMN allowed_tools TEXT DEFAULT ''",
            "ALTER TABLE custom_agents ADD COLUMN auto_approve INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE custom_agents ADD COLUMN runtime_config TEXT DEFAULT ''",
            "ALTER TABLE custom_agents ADD COLUMN last_read_at TEXT DEFAULT ''",
        ):
            try:
                cursor.execute(col_sql)
            except Exception:
                pass
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_runs (
                id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'running',
                trigger TEXT NOT NULL DEFAULT 'manual',
                started_at TEXT NOT NULL,
                finished_at TEXT,
                output TEXT,
                FOREIGN KEY (agent_id) REFERENCES custom_agents(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agent_runs_agent ON agent_runs(agent_id)")
        # Fase 6b: chat personale di ogni agente (memoria conversazionale)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_messages (
                id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (agent_id) REFERENCES custom_agents(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agent_messages_agent ON agent_messages(agent_id)")
        cursor.execute("""
            DELETE FROM agent_messages
            WHERE agent_id NOT IN (SELECT id FROM custom_agents)
        """)
        # Fase 6c: conversazioni TRA agenti (consultazioni ask_agent)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_interactions (
                id TEXT PRIMARY KEY,
                from_agent TEXT NOT NULL,
                to_agent TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                reply TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (from_agent) REFERENCES custom_agents(id) ON DELETE CASCADE,
                FOREIGN KEY (to_agent) REFERENCES custom_agents(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agent_interactions_created ON agent_interactions(created_at)")
        # Memoria v2 Fase B (live trial, 2026-12-13): schema additivo + import
        # idempotente dei ricordi v1. La tabella v1 resta la fonte del percorso
        # principale; un errore shadow non deve impedire l'avvio.
        try:
            import memory_v2
            memory_v2.ensure_memory_v2_schema(conn)
            memory_v2.import_v1_memories(conn)
            memory_v2.backfill_v1_category_layers(conn)
        except Exception:
            pass
        cursor.execute("""
            DELETE FROM agent_interactions
            WHERE from_agent NOT IN (SELECT id FROM custom_agents)
               OR to_agent NOT IN (SELECT id FROM custom_agents)
        """)
        # Metriche aggregate memoria (punto 2): eventi leggeri, nessun testo
        # della query, per misurare qualita'/latenza/token del retrieval.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memory_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                event_type TEXT NOT NULL,
                conv_id TEXT NOT NULL DEFAULT '',
                intent TEXT NOT NULL DEFAULT '',
                latency_ms REAL NOT NULL DEFAULT 0,
                ctx_chars INTEGER NOT NULL DEFAULT 0,
                facts_count INTEGER NOT NULL DEFAULT 0,
                add_count INTEGER NOT NULL DEFAULT 0,
                update_count INTEGER NOT NULL DEFAULT 0,
                supersede_count INTEGER NOT NULL DEFAULT 0,
                noop_count INTEGER NOT NULL DEFAULT 0,
                skipped_count INTEGER NOT NULL DEFAULT 0,
                meta_json TEXT NOT NULL DEFAULT '{}'
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_memory_metrics_created ON memory_metrics(created_at)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_memory_metrics_type ON memory_metrics(event_type, created_at)"
        )
        # Personal AI OS Fase 3-4: Connessioni (Email IMAP/SMTP, Server MCP, Samsung Health / Health Connect)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS email_accounts (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                label TEXT NOT NULL DEFAULT '',
                provider TEXT NOT NULL DEFAULT 'custom',
                email_address TEXT NOT NULL,
                imap_host TEXT NOT NULL,
                imap_port INTEGER NOT NULL DEFAULT 993,
                imap_ssl INTEGER NOT NULL DEFAULT 1,
                smtp_host TEXT NOT NULL DEFAULT '',
                smtp_port INTEGER NOT NULL DEFAULT 465,
                smtp_ssl INTEGER NOT NULL DEFAULT 1,
                username TEXT NOT NULL DEFAULT '',
                password_enc TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                last_sync_at TEXT,
                last_error TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mcp_servers (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                name TEXT NOT NULL,
                transport TEXT NOT NULL DEFAULT 'stdio',
                command TEXT NOT NULL DEFAULT '',
                args_json TEXT NOT NULL DEFAULT '[]',
                url TEXT NOT NULL DEFAULT '',
                env_enc TEXT NOT NULL DEFAULT '',
                headers_enc TEXT NOT NULL DEFAULT '',
                allowed_domains_json TEXT NOT NULL DEFAULT '["*"]',
                enabled INTEGER NOT NULL DEFAULT 1,
                read_only INTEGER NOT NULL DEFAULT 1,
                tools_cache_json TEXT NOT NULL DEFAULT '[]',
                last_status TEXT DEFAULT 'idle',
                last_error TEXT DEFAULT '',
                last_sync_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS health_records (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                source TEXT NOT NULL DEFAULT 'samsung_export',
                metric_type TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                end_at TEXT DEFAULT '',
                value_num REAL,
                value_text TEXT DEFAULT '',
                unit TEXT DEFAULT '',
                meta_json TEXT NOT NULL DEFAULT '{}',
                source_uid TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(owner_id, source, metric_type, recorded_at, source_uid)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_health_owner_metric_dt ON health_records(owner_id, metric_type, recorded_at)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS health_sync_logs (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                source TEXT NOT NULL,
                records_imported INTEGER NOT NULL DEFAULT 0,
                summary_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS google_oauth_clients (
                owner_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL DEFAULT '',
                client_secret_enc TEXT NOT NULL DEFAULT '',
                redirect_uri TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS google_accounts (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default',
                email TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                picture TEXT NOT NULL DEFAULT '',
                client_id TEXT NOT NULL DEFAULT '',
                client_secret_enc TEXT NOT NULL DEFAULT '',
                access_token_enc TEXT NOT NULL DEFAULT '',
                refresh_token_enc TEXT NOT NULL DEFAULT '',
                token_expires_at TEXT DEFAULT '',
                scopes_json TEXT NOT NULL DEFAULT '[]',
                enabled INTEGER NOT NULL DEFAULT 1,
                last_sync_at TEXT,
                last_error TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(owner_id, email)
            )
        """)
        # Valori predefiniti globali
        defaults = {
            "temperature": "0.7",
            "max_tokens": "4096",
            "context_window": "51200",
            "reasoning_effort": "medium",
            "web_search": "off",
            "agent_mode": "off",
            "agent_access_level": "sandbox",
            "pc_control": "off",
            "memory_enabled": "on",
            "memory_v2_shadow": "on",
            "memory_v2_live": "on",
            "memory_v2_rerank_shadow": "on",
            "tts_voice": "edge:it-IT-IsabellaNeural",
            "voice_language": "it",
            "voice_engine": "pipeline",
            "hidden_voices": "[]",
            "qwen3_clone_size": "1.7B",
            "omni_model": "Qwen/Qwen2.5-Omni-3B",
            "omni_speaker": "edge:it-IT-IsabellaNeural",
            "autoload_on_startup": "off",
            "llm_provider": "local",
            "api_provider_preset": "openrouter",
            "api_base_url": "https://openrouter.ai/api/v1",
            "api_key": "",
            "api_model": "",
            "strata_url": "",
            "strata_api_key": "",
            "strata_model": "",
            "restriction_level": "uncensored",
            "default_chat_model": "Qwen3.8-27B-ABLITERATED-GGUF",
            "default_image_model": "unsloth/Qwen-Image-2.1",
            "default_device_target": "server",
            "loop_supervisor_mode": "openrouter",
            "computer_advisor_enabled": "on",
            "computer_advisor_provider": "api",
            "computer_agent_provider": "auto",
            "loop_worker_provider": "auto",
            "loop_max_corrections": "2",
            "llama_flash_attn": "auto",
            "llama_kv_cache": "auto",
            "llama_ple_mtp": "auto",
            "llama_extra_args": "",
        }
        for k, v in defaults.items():
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.commit()
        # Estensioni modulari versionate (Dispensa, Dashboard, Programmi, Finanze).
        try:
            from migrations import apply_migrations
            return apply_migrations(conn, record_status=record_migration_status)
        except Exception:
            if strict_migrations:
                raise
            import logging
            logging.getLogger("omnilocal").exception("Migrazioni modulari non applicate")
            return []

_SENSITIVE_SETTING_KEYS = {"api_key", "strata_api_key"}


def get_settings() -> Dict[str, str]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        out = {row["key"]: row["value"] for row in rows}
    # I segreti sono cifrati nel DB (secrets_vault) ma decifrati in memoria per
    # i chiamanti interni: nessuna API li restituisce in chiaro.
    try:
        import secrets_vault
        for key in _SENSITIVE_SETTING_KEYS:
            val = out.get(key)
            if isinstance(val, str) and val.startswith("enc:v1:"):
                out[key] = secrets_vault.decrypt_secret(val)
    except Exception:
        pass
    return out

def save_settings(settings_dict: Dict[str, Any]):
    try:
        import secrets_vault
    except Exception:
        secrets_vault = None
    with get_connection() as conn:
        cursor = conn.cursor()
        for k, v in settings_dict.items():
            raw = str(v)
            if secrets_vault is not None and k in _SENSITIVE_SETTING_KEYS and raw.strip():
                raw = secrets_vault.encrypt_secret(raw)
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, raw))
        conn.commit()

def list_conversations(owner_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        sql = """
            SELECT c.id, c.title, c.model, c.project_id, p.name AS project_name,
                   COALESCE(c.owner_id, 'default') AS owner_id,
                   COALESCE(c.domain, 'global') AS domain,
                   COALESCE(c.persona, '') AS persona,
                   COALESCE((
                       SELECT cs.summary FROM conversation_summaries cs
                       WHERE cs.conversation_id = c.id AND cs.summary != ''
                       ORDER BY cs.updated_at DESC LIMIT 1
                   ), '') AS summary,
                   (SELECT COUNT(*) FROM messages m
                    WHERE m.conversation_id = c.id AND m.role = 'user') AS user_message_count,
                   (SELECT COUNT(*) FROM messages m
                    WHERE m.conversation_id = c.id) AS message_count,
                   c.created_at, c.updated_at
            FROM conversations c
            LEFT JOIN projects p ON p.id = c.project_id
        """
        params: List[Any] = []
        if owner_id:
            sql += " WHERE COALESCE(c.owner_id, 'default') = ?"
            params.append(owner_id)
        sql += " ORDER BY c.updated_at DESC"
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]

def get_conversation(conv_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT c.id, c.title, c.model, c.project_id, p.name AS project_name,
               COALESCE(c.owner_id, 'default') AS owner_id,
               COALESCE(c.domain, 'global') AS domain,
               COALESCE(c.persona, '') AS persona,
               c.created_at, c.updated_at
        FROM conversations c
        LEFT JOIN projects p ON p.id = c.project_id
        WHERE c.id = ?
    """, (conv_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return dict(row)

def create_conversation(
    title: str = "Nuova Chat",
    model: str = "Qwen3.8-27B-ABLITERATED-GGUF",
    project_id: Optional[str] = None,
    owner_id: str = "default",
    domain: str = "global",
    persona: str = "",
) -> Dict[str, Any]:
    conv_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    clean_owner = (owner_id or "default").strip() or "default"
    clean_domain = (domain or "global").strip().lower() or "global"
    clean_persona = (persona or "").strip().lower()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO conversations (id, title, model, project_id, owner_id, domain, persona, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (conv_id, title, model, project_id, clean_owner, clean_domain, clean_persona, now, now))
        conn.commit()
    return {
        "id": conv_id,
        "title": title,
        "model": model,
        "project_id": project_id,
        "owner_id": clean_owner,
        "domain": clean_domain,
        "persona": clean_persona,
        "created_at": now,
        "updated_at": now,
    }


def update_conversation_domain(conv_id: str, domain: str, persona: str = ""):
    now = datetime.utcnow().isoformat()
    clean_domain = (domain or "global").strip().lower() or "global"
    clean_persona = (persona or "").strip().lower()
    with get_connection() as conn:
        conn.execute(
            "UPDATE conversations SET domain = ?, persona = ?, updated_at = ? WHERE id = ?",
            (clean_domain, clean_persona, now, conv_id),
        )
        conn.commit()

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

def delete_messages_from(conv_id: str, msg_id: str) -> int:
    """Elimina il messaggio indicato e tutti i successivi nella stessa conversazione.

    Usato dalle azioni UI 'modifica' e 'rigenera': tronca la conversazione dal
    messaggio indicato. Restituisce il numero di messaggi eliminati (0 se il
    messaggio non appartiene alla conversazione).
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT created_at FROM messages WHERE id = ? AND conversation_id = ?",
            (msg_id, conv_id),
        )
        row = cursor.fetchone()
        if not row:
            return 0
        cursor.execute(
            "DELETE FROM messages WHERE conversation_id = ? AND created_at >= ?",
            (conv_id, row["created_at"]),
        )
        deleted = cursor.rowcount
        conn.commit()
        return deleted

def get_messages(conv_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, conversation_id, role, content, reasoning_content, model, tool_events, telemetry, agent_meta, plan_steps, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
        """, (conv_id,))
        rows = cursor.fetchall()
        result: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            for col, empty_val in (("tool_events", []), ("telemetry", None), ("agent_meta", None), ("plan_steps", [])):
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
    agent_meta: Optional[Dict[str, Any]] = None,
    plan_steps: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    msg_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    tool_events_json = json.dumps(tool_events, ensure_ascii=False) if tool_events else None
    telemetry_json = json.dumps(telemetry, ensure_ascii=False) if telemetry else None
    agent_meta_json = json.dumps(agent_meta, ensure_ascii=False) if agent_meta else None
    plan_steps_json = json.dumps(plan_steps, ensure_ascii=False) if plan_steps else None
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO messages (id, conversation_id, role, content, reasoning_content, model, tool_events, telemetry, agent_meta, plan_steps, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (msg_id, conv_id, role, content, reasoning_content, model, tool_events_json, telemetry_json, agent_meta_json, plan_steps_json, now))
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
        "agent_meta": agent_meta,
        "plan_steps": plan_steps or [],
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
    device_origin: str = "Workstation",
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


def _norm_tokens(text: str) -> set:
    import re
    return {t for t in re.findall(r"[a-z0-9àèéìòù]{3,}", (text or "").lower())}


def list_memories(
    limit: int = 200,
    query: str = "",
    scope: Optional[str] = None,
    project_id: Optional[str] = None,
    include_embeddings: bool = False,
) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cols = (
            "m.id, m.scope, m.project_id, m.category, m.content, m.keywords, m.importance, "
            "m.source_conv_id, COALESCE(m.embed_model, '') AS embed_model, "
            "(m.embedding IS NOT NULL) AS has_vector, m.created_at, m.updated_at, p.name AS project_name"
        )
        if include_embeddings:
            cols += ", m.embedding"
        sql = f"""
            SELECT {cols}
            FROM memories m
            LEFT JOIN projects p ON m.project_id = p.id
            WHERE 1=1
        """
        params: List[Any] = []
        if scope:
            sql += " AND m.scope = ?"
            params.append(scope)
        if project_id:
            sql += " AND m.project_id = ?"
            params.append(project_id)
        if query.strip():
            like_q = f"%{query.strip()}%"
            sql += " AND (m.content LIKE ? OR m.keywords LIKE ? OR m.category LIKE ?)"
            params.extend([like_q, like_q, like_q])
        sql += " ORDER BY m.importance DESC, m.updated_at DESC LIMIT ?"
        params.append(limit)
        cursor.execute(sql, params)
        rows = []
        for r in cursor.fetchall():
            d = dict(r)
            d["has_vector"] = bool(d.get("has_vector"))
            rows.append(d)
        return rows


def add_or_update_memory(
    content: str,
    category: str = "fact",
    scope: str = "global",
    project_id: Optional[str] = None,
    keywords: str = "",
    importance: int = 3,
    source_conv_id: Optional[str] = None,
    embedding: Optional[bytes] = None,
    embed_model: str = "",
) -> Dict[str, Any]:
    clean = " ".join((content or "").strip().split())
    if not clean:
        raise ValueError("Contenuto memoria vuoto")
    scope = "project" if (scope == "project" and project_id) else "global"
    category = (category or "fact").strip().lower()
    if category not in MEMORY_CATEGORIES:
        category = "fact"
    importance = max(1, min(5, int(importance or 3)))
    now = datetime.utcnow().isoformat()
    new_tokens = _norm_tokens(clean)
    norm_lower = clean.lower()

    with get_connection() as conn:
        cursor = conn.cursor()
        # Verifica duplicati o fatti sovrascrivibili sullo stesso scope/categoria
        cursor.execute(
            "SELECT id, content, category, importance, keywords, project_id FROM memories WHERE scope = ? AND COALESCE(project_id, '') = ?",
            (scope, project_id or ""),
        )
        rows = cursor.fetchall()
        matched_id = None
        best_overlap = 0.0
        for r in rows:
            existing_text = (r["content"] or "").strip()
            if existing_text.lower() == norm_lower:
                matched_id = r["id"]
                break
            old_tokens = _norm_tokens(existing_text)
            if new_tokens and old_tokens:
                inter = len(new_tokens & old_tokens)
                union = len(new_tokens | old_tokens)
                jaccard = inter / max(1, union)
                # Pair di nomi: sovrascrivibili solo se riguardano lo STESSO soggetto
                # (nome utente vs nome utente, nome assistente vs nome assistente).
                # Prima il fatto "L'assistente AI si chiama X" veniva cancellato dal
                # salvataggio di "L'utente si chiama Y" (stessa categoria + "chiam").
                new_is_bot = ("assistente" in norm_lower) or ("il tuo nome" in norm_lower)
                ex_is_bot = ("assistente" in existing_text.lower()) or ("il tuo nome" in existing_text.lower())
                is_name_pair = (
                    category == "identity"
                    and r["category"] == "identity"
                    and ("chiam" in norm_lower or "nome" in norm_lower)
                    and ("chiam" in existing_text.lower() or "nome" in existing_text.lower())
                    and new_is_bot == ex_is_bot
                )
                is_proj_map = (
                    category == "project"
                    and r["category"] == "project"
                    and existing_text.lower().startswith("mappa progetto ")
                    and norm_lower.startswith("mappa progetto ")
                )
                if is_name_pair or is_proj_map or (jaccard >= 0.65 and jaccard > best_overlap):
                    best_overlap = jaccard
                    matched_id = r["id"]

        if matched_id:
            if embedding is not None:
                cursor.execute(
                    """
                    UPDATE memories
                    SET content = ?, category = ?, keywords = ?, importance = ?,
                        source_conv_id = COALESCE(?, source_conv_id),
                        embedding = ?, embed_model = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (clean, category, keywords or "", importance, source_conv_id, embedding, embed_model or "", now, matched_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE memories
                    SET content = ?, category = ?, keywords = ?, importance = ?,
                        source_conv_id = COALESCE(?, source_conv_id), updated_at = ?
                    WHERE id = ?
                    """,
                    (clean, category, keywords or "", importance, source_conv_id, now, matched_id),
                )
            conn.commit()
            return {
                "id": matched_id,
                "scope": scope,
                "project_id": project_id,
                "category": category,
                "content": clean,
                "keywords": keywords or "",
                "importance": importance,
                "has_vector": embedding is not None,
                "embed_model": embed_model or "",
                "updated_at": now,
                "updated": True,
            }

        mem_id = str(uuid.uuid4())
        cursor.execute(
            """
            INSERT INTO memories (id, scope, project_id, category, content, keywords, importance, source_conv_id, embedding, embed_model, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (mem_id, scope, project_id, category, clean, keywords or "", importance, source_conv_id, embedding, embed_model or "", now, now),
        )
        conn.commit()
        return {
            "id": mem_id,
            "scope": scope,
            "project_id": project_id,
            "category": category,
            "content": clean,
            "keywords": keywords or "",
            "importance": importance,
            "has_vector": embedding is not None,
            "embed_model": embed_model or "",
            "created_at": now,
            "updated_at": now,
            "updated": False,
        }


def get_memory(memory_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        r = conn.execute(
            "SELECT id, scope, project_id, category, content, keywords, importance, "
            "source_conv_id, created_at, updated_at FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()
        return dict(r) if r else None


def update_memory_by_id(
    memory_id: str,
    content: str,
    category: str = "fact",
    keywords: str = "",
    importance: int = 3,
    source_conv_id: Optional[str] = None,
    embedding: Optional[bytes] = None,
    embed_model: str = "",
) -> Optional[Dict[str, Any]]:
    """Aggiorna un ricordo esistente per id (usato dal ciclo UPDATE di mem0)."""
    clean = " ".join((content or "").strip().split())
    if not clean:
        return None
    if category not in MEMORY_CATEGORIES:
        category = "fact"
    importance = max(1, min(5, int(importance or 3)))
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cur = conn.cursor()
        if embedding is not None:
            cur.execute(
                """
                UPDATE memories
                SET content = ?, category = ?, keywords = ?, importance = ?,
                    source_conv_id = COALESCE(?, source_conv_id),
                    embedding = ?, embed_model = ?, updated_at = ?
                WHERE id = ?
                """,
                (clean, category, keywords or "", importance, source_conv_id,
                 embedding, embed_model or "", now, memory_id),
            )
        else:
            cur.execute(
                """
                UPDATE memories
                SET content = ?, category = ?, keywords = ?, importance = ?,
                    source_conv_id = COALESCE(?, source_conv_id), updated_at = ?
                WHERE id = ?
                """,
                (clean, category, keywords or "", importance, source_conv_id, now, memory_id),
            )
        if cur.rowcount <= 0:
            return None
        conn.commit()
        row = cur.execute(
            "SELECT id, scope, project_id, category, content, keywords, importance, "
            "source_conv_id, created_at, updated_at FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()
        return dict(row) if row else None


def supersede_memory_v1(
    old_id: str,
    new_id: str,
    content: str,
    category: str = "fact",
    scope: str = "global",
    project_id: Optional[str] = None,
    keywords: str = "",
    importance: int = 3,
    source_conv_id: Optional[str] = None,
    embedding: Optional[bytes] = None,
    embed_model: str = "",
) -> Dict[str, Any]:
    """Sostituisce in v1 il ricordo vecchio con uno nuovo (id nuovo).

    La riga v2 del vecchio resta come storico (status superseded): qui si
    tocca solo la tabella v1 ``memories`` usata dal fallback.
    """
    clean = " ".join((content or "").strip().split())
    if not clean:
        raise ValueError("Contenuto memoria vuoto")
    if category not in MEMORY_CATEGORIES:
        category = "fact"
    scope = "project" if (scope == "project" and project_id) else "global"
    importance = max(1, min(5, int(importance or 3)))
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM memories WHERE id = ?", (old_id,))
        cur.execute(
            """
            INSERT INTO memories (id, scope, project_id, category, content, keywords,
                                  importance, source_conv_id, embedding, embed_model,
                                  created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id, scope, project_id, category, clean, keywords or "", importance,
             source_conv_id, embedding, embed_model or "", now, now),
        )
        conn.commit()
        return {
            "id": new_id,
            "scope": scope,
            "project_id": project_id,
            "category": category,
            "content": clean,
            "keywords": keywords or "",
            "importance": importance,
            "source_conv_id": source_conv_id,
            "created_at": now,
            "updated_at": now,
        }


def update_memory_embedding(memory_id: str, embedding: bytes, embed_model: str):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE memories SET embedding = ?, embed_model = ? WHERE id = ?",
            (embedding, embed_model, memory_id),
        )
        conn.commit()


def list_memories_needing_embedding(target_model: str, limit: int = 100) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, content, keywords
            FROM memories
            WHERE embedding IS NULL OR COALESCE(embed_model, '') != ?
            ORDER BY importance DESC, updated_at DESC
            LIMIT ?
            """,
            (target_model, limit),
        )
        return [dict(r) for r in cursor.fetchall()]


def _v2_mirror_hard_delete(conn, public_id: str) -> None:
    """Fase E: rimuove anche lo specchio v2 (stesso public_id). Mai solleva."""
    try:
        if not public_id:
            return
        import memory_v2

        memory_v2.delete_memory_v2(conn, str(public_id), hard=True, actor="mirror")
    except Exception:
        pass


def delete_memory(memory_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        deleted = cursor.rowcount > 0
        conn.commit()
        if deleted:
            _v2_mirror_hard_delete(conn, memory_id)
        return deleted


def delete_memories_matching(query_text: str) -> int:
    q = (query_text or "").strip().lower()
    if not q:
        return 0
    tokens = _norm_tokens(q)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, content, keywords FROM memories")
        rows = cursor.fetchall()
        to_delete = []
        for r in rows:
            hay = f"{r['content']} {r['keywords']}".lower()
            if q in hay:
                to_delete.append(r["id"])
                continue
            if tokens:
                row_tokens = _norm_tokens(hay)
                if len(tokens & row_tokens) >= max(1, min(len(tokens), 2)) and (len(tokens & row_tokens) / max(1, len(tokens))) >= 0.6:
                    to_delete.append(r["id"])
        for mid in to_delete:
            cursor.execute("DELETE FROM memories WHERE id = ?", (mid,))
        conn.commit()
        for mid in to_delete:
            _v2_mirror_hard_delete(conn, mid)
        return len(to_delete)


def clear_memories(scope: Optional[str] = None, project_id: Optional[str] = None) -> int:
    with get_connection() as conn:
        cursor = conn.cursor()
        if scope and project_id:
            ids = [r[0] for r in cursor.execute(
                "SELECT id FROM memories WHERE scope = ? AND project_id = ?", (scope, project_id)).fetchall()]
            cursor.execute("DELETE FROM memories WHERE scope = ? AND project_id = ?", (scope, project_id))
        elif scope:
            ids = [r[0] for r in cursor.execute(
                "SELECT id FROM memories WHERE scope = ?", (scope,)).fetchall()]
            cursor.execute("DELETE FROM memories WHERE scope = ?", (scope,))
        else:
            ids = [r[0] for r in cursor.execute("SELECT id FROM memories").fetchall()]
            cursor.execute("DELETE FROM memories")
            cursor.execute("DELETE FROM conversation_summaries")
        deleted = cursor.rowcount
        conn.commit()
        for mid in ids:
            _v2_mirror_hard_delete(conn, mid)
        return deleted


def record_memory_metric(
    event_type: str,
    *,
    conv_id: str = "",
    intent: str = "",
    latency_ms: float = 0.0,
    ctx_chars: int = 0,
    facts_count: int = 0,
    add_count: int = 0,
    update_count: int = 0,
    supersede_count: int = 0,
    noop_count: int = 0,
    skipped_count: int = 0,
    meta: Optional[Dict[str, Any]] = None,
) -> bool:
    """Registra un evento metrica memoria. Non deve mai rompere il flusso."""
    try:
        now = datetime.utcnow().isoformat()
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO memory_metrics (
                    created_at, event_type, conv_id, intent, latency_ms, ctx_chars,
                    facts_count, add_count, update_count, supersede_count,
                    noop_count, skipped_count, meta_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now, str(event_type or "event"), str(conv_id or "")[:64],
                    str(intent or "")[:32], float(latency_ms or 0.0),
                    int(ctx_chars or 0), int(facts_count or 0), int(add_count or 0),
                    int(update_count or 0), int(supersede_count or 0),
                    int(noop_count or 0), int(skipped_count or 0),
                    json.dumps(meta or {}, ensure_ascii=False, default=str)[:2000],
                ),
            )
        return True
    except Exception:
        return False


def get_memory_metrics_summary(days: int = 7) -> Dict[str, Any]:
    """Riepilogo metriche memoria per /api/memories/stats (finestra in giorni)."""
    try:
        days = max(1, min(90, int(days or 7)))
    except Exception:
        days = 7
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    out: Dict[str, Any] = {
        "period_days": days,
        "since": since,
        "ops": {"events": 0, "facts": 0, "add": 0, "update": 0,
                "supersede": 0, "noop": 0, "skipped": 0},
        "live": {"queries": 0, "non_empty": 0, "avg_ms": 0.0,
                 "avg_ctx_chars": 0.0, "intents": {}},
        "rerank_shadow": {"runs": 0, "avg_ms": 0.0},
        "extraction_errors": 0,
        "by_day": [],
        "memories": {"active": 0, "by_category": {}, "by_layer": {}, "by_domain": {}},
    }
    try:
        with get_connection() as conn:
            out["ops"] = dict(conn.execute(
                """
                SELECT COUNT(*) AS events,
                       COALESCE(SUM(facts_count), 0) AS facts,
                       COALESCE(SUM(add_count), 0) AS "add",
                       COALESCE(SUM(update_count), 0) AS "update",
                       COALESCE(SUM(supersede_count), 0) AS supersede,
                       COALESCE(SUM(noop_count), 0) AS noop,
                       COALESCE(SUM(skipped_count), 0) AS skipped
                FROM memory_metrics WHERE event_type = 'ops' AND created_at >= ?
                """, (since,)).fetchone())
            live = conn.execute(
                """
                SELECT COUNT(*) AS queries,
                       COALESCE(SUM(CASE WHEN ctx_chars > 0 THEN 1 ELSE 0 END), 0) AS non_empty,
                       COALESCE(AVG(latency_ms), 0.0) AS avg_ms,
                       COALESCE(AVG(ctx_chars), 0.0) AS avg_ctx_chars
                FROM memory_metrics WHERE event_type = 'live_query' AND created_at >= ?
                """, (since,)).fetchone()
            out["live"] = {
                "queries": int(live["queries"] or 0),
                "non_empty": int(live["non_empty"] or 0),
                "avg_ms": round(float(live["avg_ms"] or 0.0), 2),
                "avg_ctx_chars": round(float(live["avg_ctx_chars"] or 0.0), 1),
                "intents": {
                    str(r["intent"] or "unknown"): int(r["n"])
                    for r in conn.execute(
                        """
                        SELECT intent, COUNT(*) AS n FROM memory_metrics
                        WHERE event_type = 'live_query' AND created_at >= ?
                        GROUP BY intent ORDER BY n DESC
                        """, (since,)).fetchall()
                },
            }
            rr = conn.execute(
                """
                SELECT COUNT(*) AS runs, COALESCE(AVG(latency_ms), 0.0) AS avg_ms
                FROM memory_metrics WHERE event_type = 'rerank_shadow' AND created_at >= ?
                """, (since,)).fetchone()
            out["rerank_shadow"] = {
                "runs": int(rr["runs"] or 0),
                "avg_ms": round(float(rr["avg_ms"] or 0.0), 2),
            }
            out["extraction_errors"] = int(conn.execute(
                "SELECT COUNT(*) FROM memory_metrics WHERE event_type = 'extraction_error' AND created_at >= ?",
                (since,)).fetchone()[0] or 0)
            out["by_day"] = [
                {
                    "day": str(r["day"]),
                    "ops_events": int(r["ops_events"] or 0),
                    "add": int(r["add"] or 0),
                    "update": int(r["update"] or 0),
                    "supersede": int(r["supersede"] or 0),
                    "noop": int(r["noop"] or 0),
                    "live_queries": int(r["live_queries"] or 0),
                    "avg_ms": round(float(r["avg_ms"] or 0.0), 2),
                    "avg_ctx_chars": round(float(r["avg_ctx_chars"] or 0.0), 1),
                }
                for r in conn.execute(
                    """
                    SELECT substr(created_at, 1, 10) AS day,
                           SUM(CASE WHEN event_type = 'ops' THEN 1 ELSE 0 END) AS ops_events,
                           SUM(CASE WHEN event_type = 'ops' THEN add_count ELSE 0 END) AS "add",
                           SUM(CASE WHEN event_type = 'ops' THEN update_count ELSE 0 END) AS "update",
                           SUM(CASE WHEN event_type = 'ops' THEN supersede_count ELSE 0 END) AS supersede,
                           SUM(CASE WHEN event_type = 'ops' THEN noop_count ELSE 0 END) AS noop,
                           SUM(CASE WHEN event_type = 'live_query' THEN 1 ELSE 0 END) AS live_queries,
                           AVG(CASE WHEN event_type = 'live_query' THEN latency_ms END) AS avg_ms,
                           AVG(CASE WHEN event_type = 'live_query' THEN ctx_chars END) AS avg_ctx_chars
                    FROM memory_metrics WHERE created_at >= ?
                    GROUP BY day ORDER BY day DESC LIMIT 30
                    """, (since,)).fetchall()
            ]
            has_items = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_items'"
            ).fetchone()
            if has_items:
                out["memories"]["active"] = int(conn.execute(
                    "SELECT COUNT(*) FROM memory_items WHERE status = 'active'").fetchone()[0] or 0)
                for field, col in (("by_category", "category"), ("by_layer", "layer"), ("by_domain", "domain")):
                    out["memories"][field] = {
                        str(r[col] or "unknown"): int(r["n"])
                        for r in conn.execute(
                            f"SELECT {col}, COUNT(*) AS n FROM memory_items "
                            f"WHERE status = 'active' GROUP BY {col} ORDER BY n DESC"
                        ).fetchall()
                    }
    except Exception as e:
        out["error"] = str(e)
    return out


def upsert_conversation_summary(
    conversation_id: str,
    summary: str,
    title: str = "",
    project_id: Optional[str] = None,
):
    clean = " ".join((summary or "").strip().split())
    if not clean:
        return
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO conversation_summaries (conversation_id, project_id, title, summary, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
                project_id = COALESCE(excluded.project_id, conversation_summaries.project_id),
                title = CASE WHEN excluded.title != '' THEN excluded.title ELSE conversation_summaries.title END,
                summary = excluded.summary,
                updated_at = excluded.updated_at
            """,
            (conversation_id, project_id, title or "", clean, now),
        )
        conn.commit()


def list_recent_conversation_summaries(
    exclude_conv_id: Optional[str] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.cursor()
        sql = """
            SELECT cs.conversation_id, cs.project_id, COALESCE(p.name, '') AS project_name,
                   COALESCE(NULLIF(cs.title, ''), c.title, 'Chat') AS title,
                   cs.summary, cs.updated_at
            FROM conversation_summaries cs
            LEFT JOIN conversations c ON cs.conversation_id = c.id
            LEFT JOIN projects p ON cs.project_id = p.id
            WHERE cs.summary != ''
        """
        params: List[Any] = []
        if exclude_conv_id:
            sql += " AND cs.conversation_id != ?"
            params.append(exclude_conv_id)
        sql += " ORDER BY cs.updated_at DESC LIMIT ?"
        params.append(limit)
        cursor.execute(sql, params)
        return [dict(r) for r in cursor.fetchall()]


# --- Fase 6: agenti personalizzati -------------------------------------------

def _hydrate_custom_agent(d: Dict[str, Any]) -> Dict[str, Any]:
    try:
        d["tasks"] = json.loads(d.get("tasks") or "[]")
    except Exception:
        d["tasks"] = []
    if "local_only" in d:
        d["local_only"] = bool(d.get("local_only"))
    try:
        import personas as _personas_mod
        d["runtime"] = _personas_mod.normalize_runtime_config(d.get("runtime_config"))
    except Exception:
        d["runtime"] = {"execution_mode": "auto", "runtime_model": "", "cli_preset": "agy", "cli_command": ""}
    return d


def list_custom_agents() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM custom_agents ORDER BY created_at").fetchall()
        unread_rows = conn.execute(
            """
            SELECT m.agent_id, COUNT(*) AS cnt
            FROM agent_messages m
            JOIN custom_agents a ON a.id = m.agent_id
            WHERE m.role = 'assistant'
              AND m.created_at > COALESCE(a.last_read_at, '')
            GROUP BY m.agent_id
            """
        ).fetchall()
        unread_map = {str(r["agent_id"]): int(r["cnt"]) for r in unread_rows}
        out = []
        for r in rows:
            d = _hydrate_custom_agent(dict(r))
            d["unread_count"] = unread_map.get(str(d["id"]), 0)
            out.append(d)
        return out


def get_custom_agent(agent_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        r = conn.execute("SELECT * FROM custom_agents WHERE id = ?", (agent_id,)).fetchone()
        if not r:
            return None
        d = _hydrate_custom_agent(dict(r))
        cnt_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM agent_messages
            WHERE agent_id = ? AND role = 'assistant' AND created_at > ?
            """,
            (agent_id, d.get("last_read_at") or ""),
        ).fetchone()
        d["unread_count"] = int(cnt_row["cnt"]) if cnt_row else 0
        return d


def create_custom_agent(name: str, purpose: str, tasks: List[str], schedule: str,
                        schedule_time: str, schedule_day: int, access_level: str,
                        voice: str = "", auto_approve: bool = False,
                        runtime_config: str = "", local_only: bool = False) -> Dict[str, Any]:
    agent_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO custom_agents (id, name, purpose, tasks, schedule, schedule_time,
                                       schedule_day, enabled, access_level, voice, auto_approve, runtime_config, local_only, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
            """,
            (agent_id, name, purpose, json.dumps(tasks or [], ensure_ascii=False),
             schedule, schedule_time, int(schedule_day), access_level,
             (voice or "").strip(), 1 if auto_approve else 0, (runtime_config or "").strip(),
             1 if local_only else 0, now),
        )
        conn.commit()
    return get_custom_agent(agent_id) or {}


def update_custom_agent(agent_id: str, fields: Dict[str, Any]) -> bool:
    allowed = {"name", "purpose", "tasks", "schedule", "schedule_time", "schedule_day",
               "enabled", "access_level", "last_run_at", "last_read_at", "voice", "auto_approve", "runtime_config", "local_only"}
    sets, params = [], []
    for k, v in fields.items():
        if k not in allowed:
            continue
        if k == "tasks":
            v = json.dumps(v or [], ensure_ascii=False)
        if k in ("enabled", "auto_approve", "local_only"):
            v = 1 if str(v) in ("1", "on", "true", "True") else 0
        sets.append(f"{k} = ?")
        params.append(v)
    if not sets:
        return False
    params.append(agent_id)
    with get_connection() as conn:
        cur = conn.execute(f"UPDATE custom_agents SET {', '.join(sets)} WHERE id = ?", params)
        conn.commit()
        return cur.rowcount > 0


def delete_custom_agent(agent_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM custom_agents WHERE id = ?", (agent_id,))
        conn.commit()
        return cur.rowcount > 0


def start_agent_run(agent_id: str, trigger: str) -> str:
    run_id = str(uuid.uuid4())
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO agent_runs (id, agent_id, status, trigger, started_at) VALUES (?, ?, 'running', ?, ?)",
            (run_id, agent_id, trigger, datetime.now().isoformat()),
        )
        conn.commit()
    return run_id


def finish_agent_run(run_id: str, status: str, output: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE agent_runs SET status = ?, finished_at = ?, output = ? WHERE id = ?",
            (status, datetime.now().isoformat(), (output or "")[:8000], run_id),
        )
        conn.commit()


def delete_agent_run(run_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM agent_runs WHERE id = ?", (run_id,))
        conn.commit()
        return cur.rowcount > 0


def clear_agent_runs(agent_id: Optional[str] = None) -> int:
    with get_connection() as conn:
        if agent_id:
            cur = conn.execute("DELETE FROM agent_runs WHERE agent_id = ?", (agent_id,))
        else:
            cur = conn.execute("DELETE FROM agent_runs")
        conn.commit()
        return int(cur.rowcount or 0)


def list_agent_runs(agent_id: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT * FROM agent_runs WHERE agent_id = ? ORDER BY started_at DESC LIMIT ?",
                (agent_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Fase 6b: chat personale di ogni agente
# ---------------------------------------------------------------------------

def add_agent_message(agent_id: str, role: str, content: str) -> Dict[str, Any]:
    msg_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO agent_messages (id, agent_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
            (msg_id, agent_id, role, content or "", now),
        )
        conn.commit()
    return {"id": msg_id, "agent_id": agent_id, "role": role, "content": content or "", "created_at": now}


def list_agent_messages(agent_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Ultimi `limit` messaggi in ordine cronologico (dal più vecchio)."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_messages WHERE agent_id = ? ORDER BY created_at DESC LIMIT ?",
            (agent_id, limit),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def clear_agent_messages(agent_id: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM agent_messages WHERE agent_id = ?", (agent_id,))
        conn.commit()


def mark_agent_read(agent_id: str) -> None:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute("UPDATE custom_agents SET last_read_at = ? WHERE id = ?", (now, agent_id))
        conn.commit()


def fail_stale_agent_runs(max_age_minutes: int = 15) -> int:
    """Chiude eventuali run rimasti in stato 'running' dopo un riavvio del server."""
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(minutes=max(1, int(max_age_minutes)))).isoformat()
    now = datetime.now().isoformat()
    with get_connection() as conn:
        cur = conn.execute(
            """
            UPDATE agent_runs
            SET status = 'error',
                finished_at = ?,
                output = CASE WHEN COALESCE(output, '') = '' THEN 'Esecuzione interrotta (riavvio server o timeout).' ELSE output END
            WHERE status = 'running' AND started_at < ?
            """,
            (now, cutoff),
        )
        conn.commit()
        return int(cur.rowcount or 0)


# ---------------------------------------------------------------------------
# Fase 6c: conversazioni tra agenti (storico consultazioni ask_agent)
# ---------------------------------------------------------------------------

def log_agent_interaction(from_agent: str, to_agent: str, message: str, reply: str) -> Dict[str, Any]:
    inter_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO agent_interactions (id, from_agent, to_agent, message, reply, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (inter_id, from_agent, to_agent, message or "", reply or "", now),
        )
        conn.commit()
    return {
        "id": inter_id,
        "from_agent": from_agent,
        "to_agent": to_agent,
        "message": message or "",
        "reply": reply or "",
        "created_at": now,
    }


def list_agent_interactions(agent_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    """Consultazioni più recenti (coinvolte una delle direzioni se agent_id è dato)."""
    with get_connection() as conn:
        if agent_id:
            rows = conn.execute(
                """
                SELECT * FROM agent_interactions
                WHERE from_agent = ? OR to_agent = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (agent_id, agent_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_interactions ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Personal AI OS: override profili agente / dominio modificabili da UI
# ---------------------------------------------------------------------------

def list_persona_overrides() -> Dict[str, Dict[str, Any]]:
    """Restituisce gli override salvati per ciascuna persona/dominio indicizzati per id."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT id, label, description, prompt, local_only, color, voice, avatar_url, voice_style, auto_approve, runtime_config, updated_at FROM persona_profiles"
            ).fetchall()
            out: Dict[str, Dict[str, Any]] = {}
            for r in rows:
                d = dict(r)
                if d.get("local_only") is not None:
                    d["local_only"] = bool(d["local_only"])
                d["auto_approve"] = bool(d.get("auto_approve"))
                d["voice"] = str(d.get("voice") or "")
                d["avatar_url"] = str(d.get("avatar_url") or "")
                d["voice_style"] = str(d.get("voice_style") or "")
                d["runtime_config"] = str(d.get("runtime_config") or "")
                out[str(d["id"])] = d
            return out
    except Exception:
        return {}


def upsert_persona_override(
    persona_id: str,
    *,
    label: Optional[str] = None,
    description: Optional[str] = None,
    prompt: Optional[str] = None,
    local_only: Optional[bool] = None,
    color: Optional[str] = None,
    voice: Optional[str] = None,
    avatar_url: Optional[str] = None,
    voice_style: Optional[str] = None,
    auto_approve: Optional[bool] = None,
    runtime_config: Optional[str] = None,
) -> Dict[str, Any]:
    """Salva o aggiorna la configurazione personalizzata di un profilo agente."""
    pid = (persona_id or "default").strip().lower()
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        existing_row = conn.execute(
            "SELECT id, label, description, prompt, local_only, color, voice, avatar_url, voice_style, auto_approve, runtime_config FROM persona_profiles WHERE id = ?",
            (pid,),
        ).fetchone()
        cur = dict(existing_row) if existing_row else {}
        next_label = label if label is not None else cur.get("label")
        next_desc = description if description is not None else cur.get("description")
        next_prompt = prompt if prompt is not None else cur.get("prompt")
        next_local = (
            (1 if local_only else 0)
            if local_only is not None
            else cur.get("local_only")
        )
        next_color = color if color is not None else cur.get("color")
        next_voice = voice if voice is not None else (cur.get("voice") or "")
        next_avatar = avatar_url if avatar_url is not None else (cur.get("avatar_url") or "")
        next_vstyle = voice_style if voice_style is not None else (cur.get("voice_style") or "")
        next_auto = (1 if auto_approve else 0) if auto_approve is not None else int(cur.get("auto_approve") or 0)
        next_runtime = runtime_config if runtime_config is not None else (cur.get("runtime_config") or "")
        conn.execute(
            """
            INSERT INTO persona_profiles (id, label, description, prompt, local_only, color, voice, avatar_url, voice_style, auto_approve, runtime_config, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                label = excluded.label,
                description = excluded.description,
                prompt = excluded.prompt,
                local_only = excluded.local_only,
                color = excluded.color,
                voice = excluded.voice,
                avatar_url = excluded.avatar_url,
                voice_style = excluded.voice_style,
                auto_approve = excluded.auto_approve,
                runtime_config = excluded.runtime_config,
                updated_at = excluded.updated_at
            """,
            (pid, next_label, next_desc, next_prompt, next_local, next_color, next_voice, next_avatar, next_vstyle, next_auto, next_runtime, now),
        )
        conn.commit()
    return {
        "id": pid,
        "label": next_label,
        "description": next_desc,
        "prompt": next_prompt,
        "local_only": bool(next_local) if next_local is not None else None,
        "color": next_color,
        "voice": next_voice,
        "avatar_url": next_avatar,
        "voice_style": next_vstyle,
        "auto_approve": bool(next_auto),
        "runtime_config": next_runtime,
        "updated_at": now,
    }


def delete_persona_override(persona_id: str) -> bool:
    """Ripristina un profilo agente alle impostazioni predefinite."""
    pid = (persona_id or "").strip().lower()
    if not pid:
        return False
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM persona_profiles WHERE id = ?", (pid,))
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Personal AI OS Fase 3-4: Email (IMAP/SMTP), MCP Servers & Health Data
# ---------------------------------------------------------------------------

def list_email_accounts(owner_id: str = "default") -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM email_accounts WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id or "default",),
        ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["imap_ssl"] = bool(d.get("imap_ssl", 1))
            d["smtp_ssl"] = bool(d.get("smtp_ssl", 1))
            d["enabled"] = bool(d.get("enabled", 1))
            out.append(d)
        return out


def get_email_account(account_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM email_accounts WHERE id = ?", (account_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["imap_ssl"] = bool(d.get("imap_ssl", 1))
        d["smtp_ssl"] = bool(d.get("smtp_ssl", 1))
        d["enabled"] = bool(d.get("enabled", 1))
        return d


def upsert_email_account(record: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    aid = (record.get("id") or str(uuid.uuid4())[:12]).strip()
    existing = get_email_account(aid)
    created_at = existing["created_at"] if existing else now
    pw_enc = record.get("password_enc")
    if pw_enc is None and existing:
        pw_enc = existing.get("password_enc", "")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO email_accounts (
                id, owner_id, label, provider, email_address,
                imap_host, imap_port, imap_ssl,
                smtp_host, smtp_port, smtp_ssl,
                username, password_enc, enabled,
                last_sync_at, last_error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                label = excluded.label,
                provider = excluded.provider,
                email_address = excluded.email_address,
                imap_host = excluded.imap_host,
                imap_port = excluded.imap_port,
                imap_ssl = excluded.imap_ssl,
                smtp_host = excluded.smtp_host,
                smtp_port = excluded.smtp_port,
                smtp_ssl = excluded.smtp_ssl,
                username = excluded.username,
                password_enc = excluded.password_enc,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (
                aid,
                record.get("owner_id") or "default",
                record.get("label") or record.get("email_address") or "",
                record.get("provider") or "custom",
                record.get("email_address") or "",
                record.get("imap_host") or "",
                int(record.get("imap_port") or 993),
                1 if record.get("imap_ssl", True) else 0,
                record.get("smtp_host") or "",
                int(record.get("smtp_port") or 465),
                1 if record.get("smtp_ssl", True) else 0,
                record.get("username") or record.get("email_address") or "",
                pw_enc or "",
                1 if record.get("enabled", True) else 0,
                record.get("last_sync_at") or (existing.get("last_sync_at") if existing else None),
                record.get("last_error") or "",
                created_at,
                now,
            ),
        )
        conn.commit()
    return get_email_account(aid) or {"id": aid}


def update_email_account_status(account_id: str, *, last_sync_at: Optional[str] = None, last_error: Optional[str] = None, enabled: Optional[bool] = None) -> bool:
    existing = get_email_account(account_id)
    if not existing:
        return False
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE email_accounts
            SET last_sync_at = COALESCE(?, last_sync_at),
                last_error = COALESCE(?, last_error),
                enabled = COALESCE(?, enabled),
                updated_at = ?
            WHERE id = ?
            """,
            (last_sync_at, last_error, (1 if enabled else 0) if enabled is not None else None, now, account_id),
        )
        conn.commit()
    return True


def delete_email_account(account_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM email_accounts WHERE id = ?", (account_id,))
        conn.commit()
        return cur.rowcount > 0


def list_mcp_servers(owner_id: str = "default") -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM mcp_servers WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id or "default",),
        ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["enabled"] = bool(d.get("enabled", 1))
            d["read_only"] = bool(d.get("read_only", 1))
            for jf, target in (("args_json", "args"), ("allowed_domains_json", "allowed_domains"), ("tools_cache_json", "tools")):
                try:
                    d[target] = json.loads(d.get(jf) or "[]")
                except Exception:
                    d[target] = []
            out.append(d)
        return out


def get_mcp_server(server_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["enabled"] = bool(d.get("enabled", 1))
        d["read_only"] = bool(d.get("read_only", 1))
        for jf, target in (("args_json", "args"), ("allowed_domains_json", "allowed_domains"), ("tools_cache_json", "tools")):
            try:
                d[target] = json.loads(d.get(jf) or "[]")
            except Exception:
                d[target] = []
        return d


def upsert_mcp_server(record: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    sid = (record.get("id") or str(uuid.uuid4())[:12]).strip()
    existing = get_mcp_server(sid)
    created_at = existing["created_at"] if existing else now
    env_enc = record.get("env_enc")
    if env_enc is None and existing:
        env_enc = existing.get("env_enc", "")
    headers_enc = record.get("headers_enc")
    if headers_enc is None and existing:
        headers_enc = existing.get("headers_enc", "")
    tools_cache_json = (
        json.dumps(record["tools"], ensure_ascii=False)
        if "tools" in record and isinstance(record["tools"], list)
        else (existing.get("tools_cache_json", "[]") if existing else "[]")
    )
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO mcp_servers (
                id, owner_id, name, transport, command, args_json, url,
                env_enc, headers_enc, allowed_domains_json, enabled, read_only,
                tools_cache_json, last_status, last_error, last_sync_at,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                transport = excluded.transport,
                command = excluded.command,
                args_json = excluded.args_json,
                url = excluded.url,
                env_enc = excluded.env_enc,
                headers_enc = excluded.headers_enc,
                allowed_domains_json = excluded.allowed_domains_json,
                enabled = excluded.enabled,
                read_only = excluded.read_only,
                updated_at = excluded.updated_at
            """,
            (
                sid,
                record.get("owner_id") or "default",
                record.get("name") or "MCP Server",
                record.get("transport") or "stdio",
                record.get("command") or "",
                json.dumps(record.get("args") or [], ensure_ascii=False),
                record.get("url") or "",
                env_enc or "",
                headers_enc or "",
                json.dumps(record.get("allowed_domains") or ["*"], ensure_ascii=False),
                1 if record.get("enabled", True) else 0,
                1 if record.get("read_only", True) else 0,
                tools_cache_json,
                record.get("last_status") or (existing.get("last_status") if existing else "idle"),
                record.get("last_error") or "",
                record.get("last_sync_at") or (existing.get("last_sync_at") if existing else None),
                created_at,
                now,
            ),
        )
        conn.commit()
    return get_mcp_server(sid) or {"id": sid}


def update_mcp_server_sync(
    server_id: str,
    *,
    tools: Optional[List[Dict[str, Any]]] = None,
    last_status: Optional[str] = None,
    last_error: Optional[str] = None,
    last_sync_at: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> bool:
    if not get_mcp_server(server_id):
        return False
    now = datetime.utcnow().isoformat()
    tools_json = json.dumps(tools, ensure_ascii=False) if tools is not None else None
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE mcp_servers
            SET tools_cache_json = COALESCE(?, tools_cache_json),
                last_status = COALESCE(?, last_status),
                last_error = COALESCE(?, last_error),
                last_sync_at = COALESCE(?, last_sync_at),
                enabled = COALESCE(?, enabled),
                updated_at = ?
            WHERE id = ?
            """,
            (
                tools_json,
                last_status,
                last_error,
                last_sync_at,
                (1 if enabled else 0) if enabled is not None else None,
                now,
                server_id,
            ),
        )
        conn.commit()
    return True


def delete_mcp_server(server_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
        conn.commit()
        return cur.rowcount > 0


def bulk_upsert_health_records(
    records: List[Dict[str, Any]],
    *,
    owner_id: str = "default",
    source: str = "samsung_export",
    summary: Optional[Dict[str, Any]] = None,
) -> int:
    if not records:
        return 0
    now = datetime.utcnow().isoformat()
    oid = owner_id or "default"
    inserted = 0
    with get_connection() as conn:
        for rec in records:
            mtype = str(rec.get("metric_type") or "other").strip().lower()
            rec_at = str(rec.get("recorded_at") or "").strip()
            if not rec_at:
                continue
            rid = str(rec.get("id") or uuid.uuid4().hex[:16])
            suid = str(rec.get("source_uid") or "")
            val_num = rec.get("value_num")
            if val_num is not None:
                try:
                    val_num = float(val_num)
                except (TypeError, ValueError):
                    val_num = None
            cur = conn.execute(
                """
                INSERT INTO health_records (
                    id, owner_id, source, metric_type, recorded_at, end_at,
                    value_num, value_text, unit, meta_json, source_uid, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(owner_id, source, metric_type, recorded_at, source_uid) DO UPDATE SET
                    end_at = excluded.end_at,
                    value_num = excluded.value_num,
                    value_text = excluded.value_text,
                    unit = excluded.unit,
                    meta_json = excluded.meta_json
                """,
                (
                    rid,
                    oid,
                    str(rec.get("source") or source),
                    mtype,
                    rec_at,
                    str(rec.get("end_at") or ""),
                    val_num,
                    str(rec.get("value_text") or ""),
                    str(rec.get("unit") or ""),
                    json.dumps(rec.get("meta") or {}, ensure_ascii=False),
                    suid,
                    now,
                ),
            )
            if cur.rowcount > 0:
                inserted += 1
        conn.execute(
            "INSERT INTO health_sync_logs (id, owner_id, source, records_imported, summary_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex[:12], oid, source, inserted, json.dumps(summary or {}, ensure_ascii=False), now),
        )
        conn.commit()
    return inserted


def query_health_records(
    *,
    owner_id: str = "default",
    metric_type: Optional[str] = None,
    since_iso: Optional[str] = None,
    limit: int = 120,
) -> List[Dict[str, Any]]:
    oid = owner_id or "default"
    clauses = ["owner_id = ?"]
    params: List[Any] = [oid]
    if metric_type:
        clauses.append("metric_type = ?")
        params.append(metric_type.strip().lower())
    if since_iso:
        clauses.append("recorded_at >= ?")
        params.append(since_iso)
    sql = f"SELECT * FROM health_records WHERE {' AND '.join(clauses)} ORDER BY recorded_at DESC LIMIT ?"
    params.append(max(1, min(int(limit or 120), 10000)))
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            try:
                d["meta"] = json.loads(d.pop("meta_json", "{}") or "{}")
            except Exception:
                d["meta"] = {}
            out.append(d)
        return out


def get_last_health_sync_at(owner_id: str = "default") -> Optional[str]:
    oid = owner_id or "default"
    with get_connection() as conn:
        row = conn.execute(
            "SELECT created_at FROM health_sync_logs WHERE owner_id = ? ORDER BY created_at DESC LIMIT 1",
            (oid,),
        ).fetchone()
        if row and row["created_at"]:
            ts = str(row["created_at"])
            return ts if ts.endswith("Z") or "+" in ts else ts + "Z"
        row2 = conn.execute(
            "SELECT created_at FROM health_records WHERE owner_id = ? ORDER BY created_at DESC LIMIT 1",
            (oid,),
        ).fetchone()
        if row2 and row2["created_at"]:
            ts = str(row2["created_at"])
            return ts if ts.endswith("Z") or "+" in ts else ts + "Z"
    return None


def clear_health_records(owner_id: str = "default", source: Optional[str] = None) -> int:
    with get_connection() as conn:
        if source:
            cur = conn.execute("DELETE FROM health_records WHERE owner_id = ? AND source = ?", (owner_id or "default", source))
        else:
            cur = conn.execute("DELETE FROM health_records WHERE owner_id = ?", (owner_id or "default",))
        conn.commit()
        return cur.rowcount


# ---------------------------------------------------------------------------
# Google OAuth2 (Gmail + Calendar)
# ---------------------------------------------------------------------------

def get_google_oauth_client(owner_id: str = "default") -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM google_oauth_clients WHERE owner_id = ?",
            (owner_id or "default",),
        ).fetchone()
        return dict(row) if row else None


def save_google_oauth_client(
    *,
    owner_id: str = "default",
    client_id: str,
    client_secret_enc: str,
    redirect_uri: str = "",
) -> None:
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO google_oauth_clients (owner_id, client_id, client_secret_enc, redirect_uri, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(owner_id) DO UPDATE SET
                client_id = excluded.client_id,
                client_secret_enc = excluded.client_secret_enc,
                redirect_uri = excluded.redirect_uri,
                updated_at = excluded.updated_at
            """,
            (owner_id or "default", client_id, client_secret_enc, redirect_uri, now),
        )
        conn.commit()


def list_google_accounts(owner_id: str = "default") -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM google_accounts WHERE owner_id = ? ORDER BY updated_at DESC",
            (owner_id or "default",),
        ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["enabled"] = bool(d.get("enabled", 1))
            try:
                d["scopes"] = json.loads(d.get("scopes_json") or "[]")
            except Exception:
                d["scopes"] = []
            out.append(d)
        return out


def get_google_account(account_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM google_accounts WHERE id = ?", (account_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["enabled"] = bool(d.get("enabled", 1))
        try:
            d["scopes"] = json.loads(d.get("scopes_json") or "[]")
        except Exception:
            d["scopes"] = []
        return d


def upsert_google_account(record: Dict[str, Any]) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    oid = (record.get("owner_id") or "default").strip() or "default"
    email_addr = (record.get("email") or "").strip().lower()
    with get_connection() as conn:
        existing_row = conn.execute(
            "SELECT * FROM google_accounts WHERE owner_id = ? AND LOWER(email) = ?",
            (oid, email_addr),
        ).fetchone()
        existing = dict(existing_row) if existing_row else None
        gid = existing["id"] if existing else (record.get("id") or str(uuid.uuid4())[:12]).strip()
        created_at = existing["created_at"] if existing else now
        rt_enc = record.get("refresh_token_enc") or (existing.get("refresh_token_enc") if existing else "") or ""
        cs_enc = record.get("client_secret_enc") or (existing.get("client_secret_enc") if existing else "") or ""
        cid = record.get("client_id") or (existing.get("client_id") if existing else "") or ""
        conn.execute(
            """
            INSERT INTO google_accounts (
                id, owner_id, email, name, picture, client_id, client_secret_enc,
                access_token_enc, refresh_token_enc, token_expires_at, scopes_json,
                enabled, last_sync_at, last_error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(owner_id, email) DO UPDATE SET
                name = excluded.name,
                picture = excluded.picture,
                client_id = excluded.client_id,
                client_secret_enc = excluded.client_secret_enc,
                access_token_enc = excluded.access_token_enc,
                refresh_token_enc = excluded.refresh_token_enc,
                token_expires_at = excluded.token_expires_at,
                scopes_json = excluded.scopes_json,
                enabled = excluded.enabled,
                last_sync_at = excluded.last_sync_at,
                last_error = excluded.last_error,
                updated_at = excluded.updated_at
            """,
            (
                gid,
                oid,
                email_addr,
                record.get("name") or "",
                record.get("picture") or "",
                cid,
                cs_enc,
                record.get("access_token_enc") or "",
                rt_enc,
                record.get("token_expires_at") or "",
                json.dumps(record.get("scopes") or [], ensure_ascii=False),
                1 if record.get("enabled", True) else 0,
                record.get("last_sync_at") or now,
                record.get("last_error") or "",
                created_at,
                now,
            ),
        )
        conn.commit()
    return get_google_account(gid) or {"id": gid, "email": email_addr}


def update_google_account_tokens(
    account_id: str,
    *,
    access_token_enc: Optional[str] = None,
    token_expires_at: Optional[str] = None,
    last_sync_at: Optional[str] = None,
    last_error: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> bool:
    if not get_google_account(account_id):
        return False
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE google_accounts
            SET access_token_enc = COALESCE(?, access_token_enc),
                token_expires_at = COALESCE(?, token_expires_at),
                last_sync_at = COALESCE(?, last_sync_at),
                last_error = COALESCE(?, last_error),
                enabled = COALESCE(?, enabled),
                updated_at = ?
            WHERE id = ?
            """,
            (
                access_token_enc,
                token_expires_at,
                last_sync_at,
                last_error,
                (1 if enabled else 0) if enabled is not None else None,
                now,
                account_id,
            ),
        )
        conn.commit()
    return True


def delete_google_account(account_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM google_accounts WHERE id = ?", (account_id,))
        conn.commit()
        return cur.rowcount > 0

