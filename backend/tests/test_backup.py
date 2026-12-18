"""Test per gli endpoint di backup/restore (/api/backup/*)."""
import io
import json
import sqlite3
import zipfile

import config as config_module
import database


def _make_zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_valid_db_bytes(path) -> bytes:
    """Crea un minimo DB SQLite valido con la tabella conversations e lo restituisce in bytes."""
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, "
        "model TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO conversations VALUES ('conv-1','Recuperata','m','2026-01-01T00:00:00','2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()
    return path.read_bytes()


def test_export_requires_auth(client):
    r = client.get("/api/backup/export")
    assert r.status_code == 401


def test_export_zip_structure(client, auth):
    r = client.get("/api/backup/export", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert r.content[:2] == b"PK"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "app_data.db" in names
    assert "manifest.json" in names
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["v"] == 1
    assert manifest["app"] == "omnilocal-ai"


def _post_restore(client, auth, z: bytes):
    return client.post(
        "/api/backup/restore",
        content=z,
        headers={**auth, "Content-Type": "application/zip"},
    )


def test_restore_rejects_zip_without_db(client, auth):
    z = _make_zip({"manifest.json": "{}"})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400
    assert "app_data.db" in r.json()["detail"]


def test_restore_rejects_path_traversal(client, auth):
    z = _make_zip({"app_data.db": b"x" * 512, "../evil.txt": "bad"})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400


def test_restore_rejects_corrupt_db(client, auth):
    z = _make_zip({"app_data.db": b"not a sqlite file at all " * 32})
    r = _post_restore(client, auth, z)
    assert r.status_code == 400
    assert "corrotto" in r.json()["detail"]


def test_restore_roundtrip(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "backup_target.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src.db")
    z = _make_zip({"app_data.db": src_bytes})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["restored_db"] is True
    # Il db precedente non esisteva -> nessun backup di sicurezza, db_backup None.
    assert body["db_backup"] is None

    with database.get_connection() as conn:
        rows = conn.execute("SELECT title FROM conversations WHERE id='conv-1'").fetchall()
    assert rows and rows[0]["title"] == "Recuperata"


def test_restore_creates_safety_backup(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "target.db"
    db_file.write_bytes(b"old content")  # file esistente: verra' messo in .bak prima dello swap
    monkeypatch.setattr(database, "DB_PATH", db_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src2.db")
    z = _make_zip({"app_data.db": src_bytes})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["db_backup"] is not None
    baks = list(tmp_path.glob("target.db.bak-*"))
    assert baks, "backup di sicurezza non creato"
    assert baks[0].read_bytes() == b"old content"
    with database.get_connection() as conn:
        rows = conn.execute("SELECT title FROM conversations WHERE id='conv-1'").fetchall()
    assert rows and rows[0]["title"] == "Recuperata"


def test_restore_config_optional(client, auth, monkeypatch, tmp_path):
    db_file = tmp_path / "t.db"
    monkeypatch.setattr(database, "DB_PATH", db_file)
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(config_module, "CONFIG_FILE", cfg_file)
    src_bytes = _make_valid_db_bytes(tmp_path / "src3.db")
    cfg_payload = json.dumps({"api_token": "nuovo-token"})
    z = _make_zip({"app_data.db": src_bytes, "config.json": cfg_payload})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["restored_config"] is True
    assert "warning" in body
    assert cfg_file.read_text(encoding="utf-8") == cfg_payload


# ── OL-03: Backup SQLite coerenti durante l'uso (WAL, concorrenza, errori) ──


def _init_wal_db(db_path):
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute(
        "CREATE TABLE conversations ("
        "id TEXT PRIMARY KEY, title TEXT NOT NULL, model TEXT NOT NULL, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO schema_migrations VALUES ('006_app_state_revision', '2026-12-18T00:00:00+00:00')"
    )
    conn.execute(
        "INSERT INTO conversations VALUES ('c0','Initial','m','2026-01-01','2026-01-01')"
    )
    conn.commit()
    conn.close()


def test_export_wal_coherent_with_open_reader_and_committed_wal(client, auth, monkeypatch, tmp_path):
    db_path = tmp_path / "wal_live.db"
    _init_wal_db(db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)

    # Lettore aperto che impedisce al checkpoint WAL di troncare i frame successivi.
    reader = sqlite3.connect(str(db_path))
    reader.execute("BEGIN")
    assert reader.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 1

    # Transazione confermata prima dello snapshot: resta nel file -wal.
    writer = sqlite3.connect(str(db_path))
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute(
        "INSERT INTO conversations VALUES ('c1','CommittedInWAL','m','2026-01-01','2026-01-01')"
    )
    writer.commit()
    writer.close()

    try:
        r = client.get("/api/backup/export", headers=auth)
        assert r.status_code == 200
    finally:
        reader.close()

    # Estrazione su un DB separato e verifica integrita' + completezza dati.
    out_db = tmp_path / "extracted_wal.db"
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        out_db.write_bytes(zf.read("app_data.db"))
        manifest = json.loads(zf.read("manifest.json"))

    assert manifest["snapshot_method"] == "sqlite3_backup"
    assert manifest["schema"]["integrity_check"] == "ok"
    assert "006_app_state_revision" in manifest["schema"]["migrations"]
    assert any("media" in item.lower() for item in manifest["excluded"])

    chk = sqlite3.connect(str(out_db))
    try:
        assert chk.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        ids = {r[0] for r in chk.execute("SELECT id FROM conversations").fetchall()}
    finally:
        chk.close()
    assert {"c0", "c1"}.issubset(ids)


def test_export_wal_concurrent_writer_never_exposes_half_transaction(client, auth, monkeypatch, tmp_path):
    import threading

    db_path = tmp_path / "wal_concurrent.db"
    _init_wal_db(db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)

    # Transazione multi-riga NON ancora confermata + writer concorrente sincronizzato con Event.
    started = threading.Event()
    stop = threading.Event()
    errors: list[Exception] = []

    def _writer_loop():
        conn = sqlite3.connect(str(db_path), timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        i = 0
        try:
            started.set()
            while not stop.is_set() and i < 40:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "INSERT INTO conversations VALUES (?, 'pair-a', 'm', '2026-01-01', '2026-01-01')",
                    (f"tx-{i}-a",),
                )
                conn.execute(
                    "INSERT INTO conversations VALUES (?, 'pair-b', 'm', '2026-01-01', '2026-01-01')",
                    (f"tx-{i}-b",),
                )
                conn.commit()
                i += 1
        except Exception as exc:
            errors.append(exc)
        finally:
            conn.close()

    t = threading.Thread(target=_writer_loop)
    t.start()
    assert started.wait(timeout=2.0)
    try:
        r = client.get("/api/backup/export", headers=auth)
        assert r.status_code == 200
    finally:
        stop.set()
        t.join(timeout=5.0)

    assert not errors, f"Writer concorrente fallito: {errors}"

    out_db = tmp_path / "extracted_concurrent.db"
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        out_db.write_bytes(zf.read("app_data.db"))

    chk = sqlite3.connect(str(out_db))
    try:
        assert chk.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        ids = {r[0] for r in chk.execute("SELECT id FROM conversations").fetchall()}
    finally:
        chk.close()

    assert "c0" in ids
    # Nessuna transazione a meta': per ogni coppia tx-N, o ci sono entrambi -a e -b o nessuno.
    for i in range(40):
        has_a = f"tx-{i}-a" in ids
        has_b = f"tx-{i}-b" in ids
        assert has_a == has_b, f"Transazione a meta' rilevata per tx-{i}: a={has_a}, b={has_b}"


def test_export_disk_full_returns_507_no_false_success(client, auth, monkeypatch, tmp_path):
    import shutil
    from collections import namedtuple
    from routers import backup as backup_router

    db_path = tmp_path / "diskfull.db"
    _init_wal_db(db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)

    Usage = namedtuple("usage", ["total", "used", "free"])
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: Usage(1000, 1000, 0))

    r = client.get("/api/backup/export", headers=auth)
    assert r.status_code == 507
    assert "spazio" in r.json()["detail"].lower()

    # Simula anche ENOSPC durante la scrittura dopo il pre-check.
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: Usage(10**9, 0, 10**9))
    import errno as errno_mod

    def _raise_enospc(*_args, **_kwargs):
        raise OSError(errno_mod.ENOSPC, "No space left on device")

    monkeypatch.setattr(backup_router, "_create_sqlite_snapshot", _raise_enospc)
    r2 = client.get("/api/backup/export", headers=auth)
    assert r2.status_code == 507


def test_export_busy_timeout_returns_503(client, auth, monkeypatch, tmp_path):
    from routers import backup as backup_router

    # 1) DB bloccato in modo esclusivo (journal DELETE) -> SQLITE_BUSY -> 503.
    db_path = tmp_path / "locked.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute(
        "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, "
        "model TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(database, "DB_PATH", db_path)
    monkeypatch.setattr(backup_router, "BACKUP_TIMEOUT_SECONDS", 0.05)

    locker = sqlite3.connect(str(db_path))
    locker.execute("BEGIN EXCLUSIVE")
    try:
        r = client.get("/api/backup/export", headers=auth)
        assert r.status_code == 503
        assert "occupato" in r.json()["detail"].lower()
    finally:
        locker.rollback()
        locker.close()

    # 2) DB WAL con deadline superata durante backup() (orologio simulato) -> 503.
    wal_db = tmp_path / "wal_timeout.db"
    _init_wal_db(wal_db)
    monkeypatch.setattr(database, "DB_PATH", wal_db)
    monkeypatch.setattr(backup_router, "BACKUP_PAGES_PER_STEP", 1)

    ticks = iter([100.0, 200.0, 200.0])
    monkeypatch.setattr(backup_router, "_monotonic", lambda: next(ticks, 200.0))

    r2 = client.get("/api/backup/export", headers=auth)
    assert r2.status_code == 503
    assert "occupato" in r2.json()["detail"].lower()


def test_restore_safety_backup_preserves_wal_committed_data(client, auth, monkeypatch, tmp_path):
    db_path = tmp_path / "live_before_restore.db"
    _init_wal_db(db_path)
    # Scrivi un record confermato solo nel WAL (autocheckpoint disattivato).
    w = sqlite3.connect(str(db_path))
    w.execute("PRAGMA wal_autocheckpoint=0")
    w.execute(
        "INSERT INTO conversations VALUES ('c_wal','OnlyInWal','m','2026-01-01','2026-01-01')"
    )
    w.commit()
    w.close()

    monkeypatch.setattr(database, "DB_PATH", db_path)
    src_bytes = _make_valid_db_bytes(tmp_path / "incoming.db")
    # Legacy ZIP senza nuovi campi manifest (retrocompatibilita').
    legacy_zip = _make_zip({
        "app_data.db": src_bytes,
        "manifest.json": json.dumps({"v": 1, "app": "omnilocal-ai", "files": []}),
    })

    r = _post_restore(client, auth, legacy_zip)
    assert r.status_code == 200
    body = r.json()
    assert body["db_backup"] is not None

    bak_path = tmp_path / body["db_backup"]
    assert bak_path.is_file()
    chk = sqlite3.connect(str(bak_path))
    try:
        assert chk.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        ids = {row[0] for row in chk.execute("SELECT id FROM conversations").fetchall()}
    finally:
        chk.close()
    assert "c_wal" in ids, "Il backup pre-ripristino deve includere i dati confermati nel WAL"


def test_export_then_restore_on_temporary_copy(client, auth, monkeypatch, tmp_path):
    src_db = tmp_path / "source_wal.db"
    _init_wal_db(src_db)
    w = sqlite3.connect(str(src_db))
    w.execute("PRAGMA wal_autocheckpoint=0")
    w.execute(
        "INSERT INTO conversations VALUES ('c_roundtrip','RoundtripWAL','m','2026-01-01','2026-01-01')"
    )
    w.commit()
    w.close()

    monkeypatch.setattr(database, "DB_PATH", src_db)
    exp = client.get("/api/backup/export", headers=auth)
    assert exp.status_code == 200

    # Ripristino su una copia temporanea separata.
    restored_db = tmp_path / "restored_copy.db"
    monkeypatch.setattr(database, "DB_PATH", restored_db)
    res = _post_restore(client, auth, exp.content)
    assert res.status_code == 200
    assert res.json()["success"] is True

    with database.get_connection() as conn:
        assert [r[0] for r in conn.execute("PRAGMA integrity_check").fetchall()] == ["ok"]
        ids = {r["id"] for r in conn.execute("SELECT id FROM conversations").fetchall()}
    assert {"c0", "c_roundtrip"}.issubset(ids)


# ── OL-04: Ripristino recuperabile e migrazioni osservabili ──


def _init_live_full_db(db_path, conv_id: str = "live-1", title: str = "LiveOriginal"):
    database.init_db(db_path=db_path, record_migration_status=True, strict_migrations=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "INSERT INTO conversations (id, title, model, created_at, updated_at) "
        "VALUES (?, ?, 'm', '2026-01-01', '2026-01-01')",
        (conv_id, title),
    )
    conn.commit()
    conn.close()


def _post_restore_mode(client, auth, z: bytes, mode: str | None = None):
    url = "/api/backup/restore" if mode is None else f"/api/backup/restore?mode={mode}"
    return client.post(
        url,
        content=z,
        headers={**auth, "Content-Type": "application/zip"},
    )


def test_ol04_restore_old_backup_applies_supported_migrations(client, auth, monkeypatch, tmp_path):
    import migrations as migrations_module

    live_db = tmp_path / "live.db"
    _init_live_full_db(live_db)
    monkeypatch.setattr(database, "DB_PATH", live_db)

    old_bytes = _make_valid_db_bytes(tmp_path / "old_legacy.db")
    z = _make_zip({"app_data.db": old_bytes})

    r = _post_restore(client, auth, z)
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["restore_mode"] == "data_only"
    assert body["restored_config"] is False
    expected_migs = migrations_module.get_supported_migrations()
    assert body["migrations_applied"] == expected_migs
    assert body["migrations"]["ok"] is True
    assert body["migrations"]["unavailable_modules"] == []

    # Verifica che /api/status funzioni subito sul DB migrato e riporti lo stato migrazioni.
    st = client.get("/api/status")
    assert st.status_code == 200
    st_body = st.json()
    assert st_body["status"] == "online"
    assert st_body["migrations"]["ok"] is True
    assert st_body["unavailable_modules"] == []
    assert st_body["maintenance"]["active"] is False


def test_ol04_restore_blocks_future_schema_version(client, auth, monkeypatch, tmp_path):
    live_db = tmp_path / "live_future.db"
    _init_live_full_db(live_db)
    monkeypatch.setattr(database, "DB_PATH", live_db)

    # 1) Migrazione futura in schema_migrations -> 409
    fut_db = tmp_path / "future_mig.db"
    c = sqlite3.connect(str(fut_db))
    c.execute(
        "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, "
        "model TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    c.execute("CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    c.execute("INSERT INTO schema_migrations VALUES ('099_future_feature', '2027-01-01T00:00:00+00:00')")
    c.commit()
    c.close()

    r1 = _post_restore(client, auth, _make_zip({"app_data.db": fut_db.read_bytes()}))
    assert r1.status_code == 409
    assert "099_future_feature" in r1.json()["detail"]

    # 2) PRAGMA user_version futuro -> 409
    uv_db = tmp_path / "future_uv.db"
    uv_db.write_bytes(_make_valid_db_bytes(tmp_path / "uv_src.db"))
    c = sqlite3.connect(str(uv_db))
    c.execute("PRAGMA user_version = 99")
    c.commit()
    c.close()
    r2 = _post_restore(client, auth, _make_zip({"app_data.db": uv_db.read_bytes()}))
    assert r2.status_code == 409

    # 3) manifest.json versione futura -> 409
    r3 = _post_restore(
        client,
        auth,
        _make_zip({
            "app_data.db": _make_valid_db_bytes(tmp_path / "m_src.db"),
            "manifest.json": json.dumps({"v": 99, "app": "omnilocal-ai"}),
        }),
    )
    assert r3.status_code == 409

    # Il vecchio DB live deve essere rimasto intatto.
    with database.get_connection() as conn:
        ids = {row["id"] for row in conn.execute("SELECT id FROM conversations").fetchall()}
    assert ids == {"live-1"}


def test_ol04_restore_rejects_incomplete_schema(client, auth, monkeypatch, tmp_path):
    live_db = tmp_path / "live_incomp.db"
    _init_live_full_db(live_db)
    monkeypatch.setattr(database, "DB_PATH", live_db)

    # conversations presente ma senza colonne obbligatorie
    bad1 = tmp_path / "bad_conv.db"
    c = sqlite3.connect(str(bad1))
    c.execute("CREATE TABLE conversations (foo INTEGER)")
    c.commit()
    c.close()
    r1 = _post_restore(client, auth, _make_zip({"app_data.db": bad1.read_bytes()}))
    assert r1.status_code == 400
    assert "incompleto" in r1.json()["detail"].lower()

    # messages presente ma con colonne mancanti
    bad2 = tmp_path / "bad_msg.db"
    bad2.write_bytes(_make_valid_db_bytes(tmp_path / "bad_msg_src.db"))
    c = sqlite3.connect(str(bad2))
    c.execute("CREATE TABLE messages (id TEXT PRIMARY KEY)")
    c.commit()
    c.close()
    r2 = _post_restore(client, auth, _make_zip({"app_data.db": bad2.read_bytes()}))
    assert r2.status_code == 400
    assert "messages" in r2.json()["detail"].lower()

    with database.get_connection() as conn:
        ids = {row["id"] for row in conn.execute("SELECT id FROM conversations").fetchall()}
    assert ids == {"live-1"}


def test_ol04_restore_rejects_failed_migration_and_preserves_live_db(client, auth, monkeypatch, tmp_path):
    import migrations as migrations_module

    live_db = tmp_path / "live_migfail.db"
    _init_live_full_db(live_db)
    monkeypatch.setattr(database, "DB_PATH", live_db)

    def _boom(_conn, *, record_status=True):
        raise sqlite3.OperationalError("simulated migration syntax error")

    monkeypatch.setattr(migrations_module, "apply_migrations", _boom)

    r = _post_restore(client, auth, _make_zip({"app_data.db": _make_valid_db_bytes(tmp_path / "mfail.db")}))
    assert r.status_code == 422
    assert "migrazione" in r.json()["detail"].lower()

    # Servizio live e stato migrazioni live non contaminati.
    with database.get_connection() as conn:
        ids = {row["id"] for row in conn.execute("SELECT id FROM conversations").fetchall()}
    assert ids == {"live-1"}
    assert migrations_module.get_migration_status()["ok"] is True


def test_ol04_init_db_failed_migration_exposes_unavailable_modules_in_status(client, monkeypatch, tmp_path):
    import migrations as migrations_module

    mig_dir = tmp_path / "migs"
    mig_dir.mkdir()
    (mig_dir / "001_personal_os.sql").write_text(
        "CREATE TABLE IF NOT EXISTS ok_table (id INTEGER PRIMARY KEY);",
        encoding="utf-8",
    )
    (mig_dir / "002_finance_ai.sql").write_text(
        "THIS IS NOT VALID SQL;",
        encoding="utf-8",
    )
    (mig_dir / "004_app_states.sql").write_text(
        "CREATE TABLE IF NOT EXISTS app_states (id INTEGER PRIMARY KEY);",
        encoding="utf-8",
    )

    test_db = tmp_path / "broken_mig_startup.db"
    monkeypatch.setattr(database, "DB_PATH", test_db)
    monkeypatch.setattr(migrations_module, "MIGRATIONS_DIR", mig_dir)

    try:
        # init_db non deve bloccare l'avvio, ma deve registrare il fallimento e i moduli indisponibili.
        database.init_db()
        st = client.get("/api/status")
        assert st.status_code == 200
        body = st.json()
        assert body["migrations"]["ok"] is False
        assert any(f["version"] == "002_finance_ai" for f in body["migrations"]["failed"])
        assert "finance" in body["unavailable_modules"]
        assert "apps" in body["unavailable_modules"]
    finally:
        # Ripristina stato migrazioni pulito per gli altri test della sessione.
        monkeypatch.undo()
        clean_db = tmp_path / "clean_after.db"
        database.init_db(db_path=clean_db, record_migration_status=True, strict_migrations=True)


def test_ol04_restore_config_validation_and_modes(client, auth, monkeypatch, tmp_path):
    live_db = tmp_path / "live_cfg.db"
    _init_live_full_db(live_db)
    live_cfg = tmp_path / "config.json"
    original_cfg = json.dumps({"api_token": "old-token", "server_port": 8000})
    live_cfg.write_text(original_cfg, encoding="utf-8")

    monkeypatch.setattr(database, "DB_PATH", live_db)
    monkeypatch.setattr(config_module, "CONFIG_FILE", live_cfg)

    incoming_bytes = _make_valid_db_bytes(tmp_path / "inc_cfg.db")

    # 1) Config JSON rotto in mode=auto -> 400 PRIMA dello swap, nessun successo parziale.
    r_bad = _post_restore_mode(
        client, auth, _make_zip({"app_data.db": incoming_bytes, "config.json": "{broken"}), "auto"
    )
    assert r_bad.status_code == 400
    assert live_cfg.read_text(encoding="utf-8") == original_cfg
    with database.get_connection() as conn:
        assert {row["id"] for row in conn.execute("SELECT id FROM conversations").fetchall()} == {"live-1"}

    # 2) Config con server_port non valido in mode=data_and_config -> 400 PRIMA dello swap.
    r_bad_port = _post_restore_mode(
        client,
        auth,
        _make_zip({"app_data.db": incoming_bytes, "config.json": json.dumps({"server_port": "not-an-int"})}),
        "data_and_config",
    )
    assert r_bad_port.status_code == 400
    assert live_cfg.read_text(encoding="utf-8") == original_cfg

    # 3) mode=data_and_config senza config.json nello zip -> 400.
    r_missing = _post_restore_mode(client, auth, _make_zip({"app_data.db": incoming_bytes}), "data_and_config")
    assert r_missing.status_code == 400

    # 4) mode=data_only ignora config.json (anche se presente/non valida) e ripristina solo i dati.
    r_data_only = _post_restore_mode(
        client,
        auth,
        _make_zip({"app_data.db": incoming_bytes, "config.json": "{ignored"}),
        "data_only",
    )
    assert r_data_only.status_code == 200
    assert r_data_only.json()["restore_mode"] == "data_only"
    assert r_data_only.json()["restored_config"] is False
    assert live_cfg.read_text(encoding="utf-8") == original_cfg

    # 5) mode=data_and_config con config valida -> ripristina entrambi.
    new_cfg = json.dumps({"api_token": "new-token", "server_port": 8080})
    r_both = _post_restore_mode(
        client,
        auth,
        _make_zip({"app_data.db": incoming_bytes, "config.json": new_cfg}),
        "data_and_config",
    )
    assert r_both.status_code == 200
    assert r_both.json()["restore_mode"] == "data_and_config"
    assert r_both.json()["restored_config"] is True
    assert live_cfg.read_text(encoding="utf-8") == new_cfg


def test_ol04_restore_busy_db_recommends_restart_and_preserves_wal(client, auth, monkeypatch, tmp_path):
    from routers import backup as backup_router

    live_db = tmp_path / "live_busy.db"
    _init_live_full_db(live_db)
    monkeypatch.setattr(database, "DB_PATH", live_db)
    monkeypatch.setattr(backup_router, "RESTORE_LOCK_TIMEOUT_SECONDS", 0.05)

    # Apri un lettore esterno con transazione attiva in WAL: SQLite impedisce il cambio
    # journal_mode=DELETE e il file -wal resta attivo (non deve mai essere cancellato a mano).
    wal_path = tmp_path / "live_busy.db-wal"
    reader = sqlite3.connect(str(live_db))
    reader.execute("BEGIN")
    assert reader.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 1

    writer = sqlite3.connect(str(live_db))
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute(
        "INSERT INTO conversations (id, title, model, created_at, updated_at) "
        "VALUES ('live-wal', 'InWal', 'm', '2026-01-01', '2026-01-01')"
    )
    writer.commit()
    writer.close()
    assert wal_path.is_file()

    try:
        r = _post_restore(client, auth, _make_zip({"app_data.db": _make_valid_db_bytes(tmp_path / "inc_busy.db")}))
        assert r.status_code == 409
        detail = r.json()["detail"].lower()
        assert "occupato" in detail
        assert "riavvio" in detail
        assert wal_path.is_file(), "Il file WAL attivo non deve mai essere cancellato manualmente"
        assert database.is_maintenance_mode() is False
    finally:
        reader.close()

    # Il vecchio DB e' completamente integro e leggibile.
    with database.get_connection() as conn:
        ids = {row["id"] for row in conn.execute("SELECT id FROM conversations").fetchall()}
    assert {"live-1", "live-wal"}.issubset(ids)


def test_ol04_maintenance_mode_suspends_api_writes_and_reports_in_status(client, auth):
    database.enter_maintenance("restore")
    try:
        r_blocked = client.get("/api/conversations", headers=auth)
        assert r_blocked.status_code == 503
        assert r_blocked.json()["maintenance"]["active"] is True

        r_status = client.get("/api/status")
        assert r_status.status_code == 200
        assert r_status.json()["status"] == "maintenance"
        assert r_status.json()["maintenance"]["active"] is True
    finally:
        database.exit_maintenance()


def test_ol04_restore_failure_after_swap_rolls_back_db_and_config(client, auth, monkeypatch, tmp_path):
    from routers import backup as backup_router

    live_db = tmp_path / "live_rollback.db"
    _init_live_full_db(live_db, conv_id="orig-1", title="OriginalService")
    live_cfg = tmp_path / "config.json"
    orig_cfg = json.dumps({"api_token": "orig-token", "server_port": 8000})
    live_cfg.write_text(orig_cfg, encoding="utf-8")

    monkeypatch.setattr(database, "DB_PATH", live_db)
    monkeypatch.setattr(config_module, "CONFIG_FILE", live_cfg)

    incoming_bytes = _make_valid_db_bytes(tmp_path / "inc_rb.db")
    new_cfg = json.dumps({"api_token": "new-token", "server_port": 9090})
    z = _make_zip({"app_data.db": incoming_bytes, "config.json": new_cfg})

    # Simula un'interruzione/errore subito DOPO lo scambio di DB e config.
    real_verify = backup_router._verify_restored_live_db
    calls = {"n": 0}

    def _fail_first_verify():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("interruzione simulata dopo lo scambio")
        return real_verify()

    monkeypatch.setattr(backup_router, "_verify_restored_live_db", _fail_first_verify)

    r = _post_restore_mode(client, auth, z, "data_and_config")
    assert r.status_code == 500
    assert "recuperata automaticamente" in r.json()["detail"].lower()
    assert database.is_maintenance_mode() is False

    # Verifica recupero completo del servizio precedente (sia DB che config.json).
    assert live_cfg.read_text(encoding="utf-8") == orig_cfg
    with database.get_connection() as conn:
        rows = conn.execute("SELECT id, title FROM conversations").fetchall()
    assert [(row["id"], row["title"]) for row in rows] == [("orig-1", "OriginalService")]