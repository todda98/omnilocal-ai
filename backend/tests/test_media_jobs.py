"""Test di regressione OL-06: identita' job_id, isolamento A/B, annullamento, timeout, n=2, retention."""

import pytest
pytest.importorskip("media_engine", reason="OmniLocal Pro module required")

import asyncio
import base64
import time

import media_engine
import routers.openai_gateway as gw


def _reset_media_state():
    media_engine.current_job = {
        "job_id": None,
        "status": "idle",
        "progress_pct": 0,
        "message": "",
        "model_id": None,
        "model_name": None,
        "prompt": "",
        "result": None,
        "error": None,
        "started_at": None,
        "logs": [],
        "download_info": None,
        "step_info": None,
    }
    media_engine._active_async_task = None
    media_engine._active_subprocess = None
    if hasattr(media_engine, "_job_registry"):
        media_engine._job_registry.clear()
    if hasattr(media_engine, "_active_job_id"):
        media_engine._active_job_id = None


def test_ol06_a_completed_then_b_started_never_returns_b_data(client, auth, monkeypatch, tmp_path):
    """Scenario 1: A completa, ma B parte prima della lettura finale di A -> A riceve solo i dati di A."""
    _reset_media_state()
    img_a = b"\x89PNG\r\n\x1a\nIMAGE_A_DATA"
    img_b = b"\x89PNG\r\n\x1a\nIMAGE_B_DATA"
    (tmp_path / "a.png").write_bytes(img_a)
    (tmp_path / "b.png").write_bytes(img_b)

    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)

    async def fake_run_task(**kwargs):
        job_id = kwargs.get("job_id")
        prompt = kwargs["prompt"]
        if prompt == "PROMPT_A":
            await asyncio.sleep(0.02)
            media_engine._complete_job_for_test(
                job_id,
                {"filename": "a.png", "url": "/api/media/file/a.png"},
            )
            # Subito dopo il completamento di A, parte B e sovrascrive current_job prima che A legga.
            await media_engine.start_image_generation(prompt="PROMPT_B", model_id="FLUX.2-klein-9B")
        else:
            media_engine._complete_job_for_test(
                job_id,
                {"filename": "b.png", "url": "/api/media/file/b.png"},
            )

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_task)

    r = client.post(
        "/v1/images/generations",
        json={"prompt": "PROMPT_A"},
        headers=auth,
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["data"]) == 1
    assert base64.b64decode(body["data"][0]["b64_json"]) == img_a


def test_ol06_a_cancelled_then_b_completed_returns_cancelled_quickly(client, auth, monkeypatch, tmp_path):
    """Scenario 2: A viene annullato e B completa subito dopo -> A chiude subito come annullato e non riceve B."""
    _reset_media_state()
    img_b = b"\x89PNG\r\n\x1a\nIMAGE_B_ONLY"
    (tmp_path / "b2.png").write_bytes(img_b)
    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)

    async def fake_run_task(**kwargs):
        job_id = kwargs.get("job_id")
        prompt = kwargs["prompt"]
        if prompt == "PROMPT_A_CANCEL":
            await asyncio.sleep(0.02)
            media_engine.cancel_media_job(job_id=job_id)
            await media_engine.start_image_generation(prompt="PROMPT_B_AFTER_CANCEL", model_id="FLUX.2-klein-9B")
        else:
            media_engine._complete_job_for_test(
                job_id,
                {"filename": "b2.png", "url": "/api/media/file/b2.png"},
            )

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_task)

    t0 = time.monotonic()
    r = client.post(
        "/v1/images/generations",
        json={"prompt": "PROMPT_A_CANCEL"},
        headers=auth,
    )
    elapsed = time.monotonic() - t0
    assert elapsed < 5.0, f"L'annullamento non deve attendere il timeout (impiegati {elapsed:.2f}s)"
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "media_cancelled"


def test_ol06_n2_success_and_error_on_second_item(client, auth, monkeypatch, tmp_path):
    """n=2: successo con 2 immagini distinte; errore sul secondo elemento propagato senza dati parziali finti."""
    _reset_media_state()
    img1 = b"\x89PNG\r\n\x1a\nFIRST"
    img2 = b"\x89PNG\r\n\x1a\nSECOND"
    (tmp_path / "n1.png").write_bytes(img1)
    (tmp_path / "n2.png").write_bytes(img2)
    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)

    call_no = {"n": 0}

    async def fake_run_ok(**kwargs):
        call_no["n"] += 1
        fname = "n1.png" if call_no["n"] == 1 else "n2.png"
        media_engine._complete_job_for_test(
            kwargs["job_id"],
            {"filename": fname, "url": f"/api/media/file/{fname}"},
        )

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_ok)
    r_ok = client.post(
        "/v1/images/generations",
        json={"prompt": "due gatti", "n": 2},
        headers=auth,
    )
    assert r_ok.status_code == 200
    items = r_ok.json()["data"]
    assert len(items) == 2
    assert base64.b64decode(items[0]["b64_json"]) == img1
    assert base64.b64decode(items[1]["b64_json"]) == img2

    # Errore sul secondo elemento di n=2
    _reset_media_state()
    call_no["n"] = 0

    async def fake_run_second_fails(**kwargs):
        call_no["n"] += 1
        if call_no["n"] == 1:
            media_engine._complete_job_for_test(
                kwargs["job_id"],
                {"filename": "n1.png", "url": "/api/media/file/n1.png"},
            )
        else:
            media_engine._fail_job_for_test(kwargs["job_id"], "OOM simulato sul secondo elemento")

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_second_fails)
    r_err = client.post(
        "/v1/images/generations",
        json={"prompt": "due gatti", "n": 2},
        headers=auth,
    )
    assert r_err.status_code == 502
    assert "OOM simulato" in r_err.json()["error"]["message"]


def test_ol06_timeout_marks_timed_out_and_releases_active_slot(client, auth, monkeypatch, tmp_path):
    """Scadenza: ritorna 504 rapidamente e libera il job attivo per nuove richieste."""
    _reset_media_state()
    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)
    monkeypatch.setattr(gw, "IMAGE_JOB_TIMEOUT_SEC", 0.1)

    started_ids = []

    async def fake_run_hang(**kwargs):
        started_ids.append(kwargs["job_id"])
        await asyncio.sleep(30)

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_hang)

    r = client.post(
        "/v1/images/generations",
        json={"prompt": "lento"},
        headers=auth,
    )
    assert r.status_code == 504
    assert r.json()["error"]["code"] == "media_timeout"

    # Lo stato del job scaduto e' consultabile per ID e separato da 'error'/'cancelled'.
    assert len(started_ids) == 1
    r_job = client.get(f"/api/media/jobs/{started_ids[0]}", headers=auth)
    assert r_job.status_code == 200
    assert r_job.json()["status"] == "timed_out"

    # Lo slot GPU attivo e' stato liberato (status globale non bloccato in generating).
    assert media_engine.get_job_status()["status"] == "idle"


def test_ol06_disconnect_cancels_active_job(monkeypatch):
    """Disconnessione client: wait_for_image_job annulla il job attivo e libera le risorse."""
    _reset_media_state()

    async def _scenario():
        async def fake_run_hang(**kwargs):
            await asyncio.sleep(30)

        monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_hang)
        res = await media_engine.start_image_generation(prompt="disconnect test", model_id="FLUX.2-klein-9B")
        assert res["success"] is True
        jid = res["job_id"]

        checks = {"n": 0}

        async def _is_disconnected():
            checks["n"] += 1
            return checks["n"] >= 2

        state = await media_engine.wait_for_image_job(
            jid,
            timeout=5.0,
            on_disconnect=_is_disconnected,
            poll_disconnect_sec=0.02,
        )
        assert state["status"] == "cancelled"
        assert state.get("disconnected") is True
        assert media_engine.get_job_status()["status"] == "idle"
        # Il record per ID conserva lo stato cancelled.
        assert media_engine.get_job_by_id(jid)["status"] == "cancelled"

    asyncio.run(_scenario())


def test_ol06_late_callback_ignored_and_retention_bounded(client, auth, monkeypatch):
    """Callback tardive di un job chiuso non sporcano B; il registro ha retention limitata."""
    _reset_media_state()
    monkeypatch.setattr(media_engine, "JOB_HISTORY_MAX_ITEMS", 5)

    async def _scenario():
        async def fake_run_noop(**kwargs):
            media_engine._complete_job_for_test(
                kwargs["job_id"],
                {"filename": f"{kwargs['job_id']}.png", "url": f"/api/media/file/{kwargs['job_id']}.png"},
            )

        monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_noop)

        ids = []
        for idx in range(8):
            res = await media_engine.start_image_generation(prompt=f"p-{idx}", model_id="FLUX.2-klein-9B")
            assert res["success"] is True
            jid = res["job_id"]
            ids.append(jid)
            await media_engine.wait_for_image_job(jid, timeout=2.0)

        # Callback tardiva sul primo job non deve modificare lo stato dell'ultimo.
        media_engine.log_job_event("late log from old job", job_id=ids[0])
        media_engine._update_job_fields(ids[0], status="error", error="late error")

        latest = media_engine.get_job_by_id(ids[-1])
        assert latest is not None
        assert latest["status"] == "done"

        # Retention limitata: massimo 5 voci nel registro, i piu' vecchi sono stati rimossi.
        assert len(media_engine._job_registry) <= 5
        assert media_engine.get_job_by_id(ids[0]) is None

    asyncio.run(_scenario())

    # Endpoint /api/media/jobs/{job_id} per ID sconosciuto -> 404.
    r404 = client.get("/api/media/jobs/non-existent-id", headers=auth)
    assert r404.status_code == 404


# ── OL-08: Non sostituire silenziosamente il modello richiesto ──


def test_ol08_model_resolution_matrix_and_typo_rejection(client, auth, monkeypatch, tmp_path):
    """Matrice OL-08: ID vuoto (default), alias noto, ID valido, custom HF valido, refuso rifiutato."""
    _reset_media_state()
    img_ok = b"\x89PNG\r\n\x1a\nMODEL_OK"
    (tmp_path / "m_ok.png").write_bytes(img_ok)
    monkeypatch.setattr(gw, "MEDIA_DIR", tmp_path)

    launched_models: list[str] = []

    async def fake_run_task(**kwargs):
        launched_models.append(kwargs["model_cfg"]["id"])
        media_engine._complete_job_for_test(
            kwargs["job_id"],
            {
                "filename": "m_ok.png",
                "url": "/api/media/file/m_ok.png",
                "model_id": kwargs["model_cfg"]["id"],
                "model_name": kwargs["model_cfg"]["name"],
            },
        )

    monkeypatch.setattr(media_engine, "_run_generation_task", fake_run_task)

    # 1) ID vuoto/omesso su /api/media/generate -> usa il default previsto dal contratto.
    r_empty = client.post("/api/media/generate", json={"prompt": "tramonto", "model_id": ""}, headers=auth)
    assert r_empty.status_code == 200
    assert r_empty.json()["success"] is True
    assert r_empty.json()["job"]["model_id"] == media_engine.AVAILABLE_IMAGE_MODELS[0]["id"]

    # 2) Alias noto ("sd15") -> risolve al modello canonico e lo espone nello stato.
    r_alias = client.post("/api/media/generate", json={"prompt": "ritratto", "model_id": "sd15"}, headers=auth)
    assert r_alias.status_code == 200
    assert r_alias.json()["success"] is True
    assert r_alias.json()["job"]["model_id"] == "Realistic-Vision-V5.1"

    # 3) ID valido esatto
    r_valid = client.post("/api/media/generate", json={"prompt": "montagna", "model_id": "SDXL-Turbo"}, headers=auth)
    assert r_valid.status_code == 200
    assert r_valid.json()["success"] is True
    assert r_valid.json()["job"]["model_id"] == "SDXL-Turbo"

    # 4) Modello personalizzato HF valido ("org/custom-diffusion-v1")
    r_custom = client.post(
        "/api/media/generate",
        json={"prompt": "foresta", "model_id": "myorg/custom-diffusion-v1"},
        headers=auth,
    )
    assert r_custom.status_code == 200
    assert r_custom.json()["success"] is True
    assert r_custom.json()["job"]["model_id"] == "myorg/custom-diffusion-v1"

    # 5) Refuso / ID sconosciuto su /api/media/generate -> 400, nessuna generazione avviata, job attivo intatto.
    count_before = len(launched_models)
    job_snapshot_before = dict(media_engine.get_job_status())

    r_typo = client.post(
        "/api/media/generate",
        json={"prompt": "gatto", "model_id": "FLUX-refuso-inesistente"},
        headers=auth,
    )
    assert r_typo.status_code == 400
    assert "FLUX-refuso-inesistente" in r_typo.json()["detail"]
    assert len(launched_models) == count_before
    assert media_engine.get_job_status()["job_id"] == job_snapshot_before["job_id"]

    # 6) Repo HF malformato (troppi slash o traversal) -> 400
    r_bad_hf = client.post(
        "/api/media/generate",
        json={"prompt": "gatto", "model_id": "../evil/repo"},
        headers=auth,
    )
    assert r_bad_hf.status_code == 400
    assert len(launched_models) == count_before

    # 7) Refuso su gateway OpenAI /v1/images/generations -> 400 in formato errore OpenAI.
    r_v1_typo = client.post(
        "/v1/images/generations",
        json={"prompt": "gatto", "model": "modello-sbagliato"},
        headers=auth,
    )
    assert r_v1_typo.status_code == 400
    err_body = r_v1_typo.json()["error"]
    assert err_body["type"] == "invalid_request_error"
    assert err_body["code"] == "model_not_found"
    assert "modello-sbagliato" in err_body["message"]
    assert len(launched_models) == count_before


def test_ol08_typo_does_not_disturb_active_gpu_job(client, auth, monkeypatch):
    """Se un job GPU e' attivo, un refuso su model_id fallisce con 400 senza alterare il job attivo."""
    _reset_media_state()
    media_engine.current_job = {
        "job_id": "img_running_1",
        "status": "generating",
        "progress_pct": 55,
        "message": "Passo 10/20",
        "model_id": "FLUX.2-klein-9B",
    }

    r = client.post(
        "/api/media/generate",
        json={"prompt": "nuovo", "model_id": "modello-non-esistente"},
        headers=auth,
    )
    assert r.status_code == 400
    assert media_engine.current_job["job_id"] == "img_running_1"
    assert media_engine.current_job["status"] == "generating"
    assert media_engine.current_job["progress_pct"] == 55

