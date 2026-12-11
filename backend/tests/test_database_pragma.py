"""Test Fase 2 — PRAGMA SQLite (WAL, FK, busy_timeout), cascade e pulizia orfani."""
import sqlite3
import time

import database


def test_pragmas_active(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "pragma_test.db")
    database.init_db()
    conn = database.get_connection()
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000
    finally:
        conn.close()


def _insert_conv_msg(conn, conv_id="conv-1", msg_id="msg-1"):
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT OR REPLACE INTO conversations (id, title, model, created_at, updated_at) VALUES (?,?,?,?,?)",
        (conv_id, "Test", "m", now, now),
    )
    conn.execute(
        "INSERT OR REPLACE INTO messages (id, conversation_id, role, content, created_at) VALUES (?,?,?,?,?)",
        (msg_id, conv_id, "user", "ciao", now),
    )
    conn.commit()


def test_fk_cascade_deletes_messages(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "cascade_test.db")
    database.init_db()
    conn = database.get_connection()
    try:
        _insert_conv_msg(conn)
        conn.execute("DELETE FROM conversations WHERE id = 'conv-1'")
        conn.commit()
        remaining = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        assert remaining == 0
    finally:
        conn.close()


def test_fk_blocks_orphan_insert(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "orphan_test.db")
    database.init_db()
    conn = database.get_connection()
    try:
        now = "2026-01-01T00:00:00"
        try:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content, created_at) VALUES (?,?,?,?,?)",
                ("msg-x", "conv-inesistente", "user", "ciao", now),
            )
            conn.commit()
            raised = False
        except sqlite3.IntegrityError:
            raised = True
        assert raised, "L'inserimento di un messaggio orfano deve essere bloccato dalle FK"
    finally:
        conn.close()


def test_init_db_cleans_legacy_orphans(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "legacy_test.db")
    database.init_db()
    conn = database.get_connection()
    try:
        # Simula orfani pre-migrazione: disattiva FK, inserisci, riattiva
        conn.execute("PRAGMA foreign_keys=OFF")
        now = "2026-01-01T00:00:00"
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, created_at) VALUES (?,?,?,?,?)",
            ("msg-orphan", "conv-ghost", "user", "ciao", now),
        )
        conn.commit()
        conn.close()
        database.init_db()  # la pulizia orfani gira dentro init_db
        conn2 = database.get_connection()
        try:
            count = conn2.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            assert count == 0
        finally:
            conn2.close()
    finally:
        try:
            conn.close()
        except Exception:
            pass