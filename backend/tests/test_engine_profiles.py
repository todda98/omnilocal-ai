"""Test profili hardware llama.cpp, layout PLE Qwen4, preset ninfer/vLLM e catalogo multi-shard."""

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest

from config import scan_discovered_models
from llama_bootstrap import LLM_GGUF_CATALOG, _expand_gguf_download_files
from llama_manager import LlamaServerManager
import llm_providers


def test_qwen4_ple_layout_and_offload_args(tmp_path):
    s1 = tmp_path / "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf"
    s2 = tmp_path / "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf"
    lora = tmp_path / "Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf"
    ngram = tmp_path / "Qwen4-35B-A3B-ngram-BF16.gguf"

    # 20 MB shard 1, 10 MB shard 2 (with PLE tensor marker)
    s1.write_bytes(b"GGUF" + b"\x00" * (20 * 1024 * 1024))
    s2.write_bytes(b"GGUF\x00\x00per_layer_token_embd.weight\x00" + b"\x00" * (10 * 1024 * 1024))
    lora.write_bytes(b"GGUF" + b"\x00" * 1024)
    ngram.write_bytes(b"GGUF" + b"\x00" * 1024)

    layout = LlamaServerManager._inspect_gguf_ple_layout(str(s1))
    assert layout["shard2_is_ple"] is True
    assert layout["is_qwen4"] is True
    assert layout["ple_shard_path"] == str(s2)
    assert layout["ngram_path"] == str(ngram)
    assert layout["repair_lora_path"] == str(lora)
    # vram_model_mb excludes shard-2 PLE table
    assert 19 <= layout["vram_model_mb"] <= 21
    assert layout["total_disk_mb"] >= 29

    # Fit check on 32GB V100: 21GB trunk fits without heavy offload, sets lazy-mode=on for PLE
    args_fit = LlamaServerManager._build_memory_offload_args(
        str(s1),
        model_size_mb=21000,
        vram_free_mb=30900,
        ctx_size=32768,
        requested_ngl=99,
        shard2_is_ple=True,
    )
    assert args_fit[:2] == ["-ngl", "99"]
    assert "--lazy-mode" in args_fit
    assert args_fit[args_fit.index("--lazy-mode") + 1] == "on"

    # When VRAM is tighter (e.g. 22GB free on 32GB card), -fitc allows 32768 instead of dropping to 8192
    args_offload = LlamaServerManager._build_memory_offload_args(
        str(s1),
        model_size_mb=21500,
        vram_free_mb=22000,
        ctx_size=32768,
        requested_ngl=99,
        shard2_is_ple=True,
    )
    assert "-fitc" in args_offload
    assert args_offload[args_offload.index("-fitc") + 1] == "32768"


def test_v100_auto_runtime_flags_and_user_overrides():
    supported = {
        "-fa", "-ctk", "-ctv", "--ple", "--lora",
        "--spec-type", "--spec-draft-n-max", "--fit", "-fitc", "--lazy-mode",
    }
    layout = {
        "is_qwen4": True,
        "shard2_is_ple": True,
        "ngram_path": "/models/Qwen4-ngram-BF16.gguf",
        "repair_lora_path": "/models/Qwen4-Repair-LoRA.gguf",
    }
    telemetry_v100 = {"backend": "cuda", "compute_cap": "7.0", "gpu_name": "Tesla V100-PCIE-32GB"}

    args, meta = LlamaServerManager._build_hardware_runtime_args(
        ctx_size=32768,
        free_mb=30900,
        vram_model_mb=21500,
        telemetry=telemetry_v100,
        supported_flags=supported,
        layout_info=layout,
        settings_dict={"llama_flash_attn": "auto", "llama_kv_cache": "auto", "llama_ple_mtp": "auto"},
    )
    assert "-fa" in args and args[args.index("-fa") + 1] == "on"
    assert "-ctk" in args and args[args.index("-ctk") + 1] == "q8_0"
    assert "-ctv" in args and args[args.index("-ctv") + 1] == "q8_0"
    assert "--ple" in args and "--lora" in args
    assert "--spec-type" in args and args[args.index("--spec-type") + 1] == "draft-mtp"
    assert meta["flash_attn"] == "on"
    assert meta["kv_cache"] == "q8_0"
    assert meta["spec_mtp"] is True

    # Override off + extra args with dangerous shell token dropped
    args_off, meta_off = LlamaServerManager._build_hardware_runtime_args(
        ctx_size=8192,
        free_mb=30900,
        vram_model_mb=8000,
        telemetry=telemetry_v100,
        supported_flags=supported,
        layout_info=layout,
        settings_dict={
            "llama_flash_attn": "off",
            "llama_kv_cache": "f16",
            "llama_ple_mtp": "off",
            "llama_extra_args": "--batch-size 2048 ;badtoken",
        },
    )
    assert args_off[args_off.index("-fa") + 1] == "off"
    assert "-ctk" not in args_off
    assert "--ple" not in args_off
    assert "--spec-type" not in args_off
    assert "--batch-size" in args_off and "2048" in args_off
    assert ";badtoken" not in args_off
    assert meta_off["spec_mtp"] is False


def test_scan_discovered_models_skips_secondary_shards_and_lora(tmp_path):
    llm_dir = tmp_path / "llm"
    llm_dir.mkdir()
    (llm_dir / "Qwen4-AD-IQ4_XS-00001-of-00002.gguf").write_bytes(b"a" * 1024)
    (llm_dir / "Qwen4-AD-IQ4_XS-00002-of-00002.gguf").write_bytes(b"a" * 1024)
    (llm_dir / "Qwen4-Repair-LoRA.gguf").write_bytes(b"a" * 1024)
    (llm_dir / "Qwen4-ngram-BF16.gguf").write_bytes(b"a" * 1024)
    (llm_dir / "mmproj-Qwen4-BF16.gguf").write_bytes(b"a" * 1024)

    with patch("config.get_all_models_dirs", return_value=[llm_dir]):
        res = scan_discovered_models()
    names = [m["name"] for m in res["llm_models"]]
    assert "Qwen4-AD-IQ4_XS-00001-of-00002.gguf" in names
    assert "Qwen4-AD-IQ4_XS-00002-of-00002.gguf" not in names
    assert "Qwen4-Repair-LoRA.gguf" not in names
    assert "Qwen4-ngram-BF16.gguf" not in names


def test_catalog_contains_qwen4_uncensored_and_expands_files():
    entry = next((m for m in LLM_GGUF_CATALOG if m["id"] == "atomicchat-qwen4-35b-iq4-xs"), None)
    assert entry is not None
    assert entry["revision"] == "v6"
    files = _expand_gguf_download_files(entry)
    assert "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf" in files
    assert "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf" in files
    assert "mmproj-Qwen4-35B-A3B-BF16.gguf" in files
    assert "Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf" in files


def test_provider_presets_and_local_engine_discovery():
    preset_ids = {p["id"] for p in llm_providers.API_PROVIDER_PRESETS}
    assert "magnitude" in preset_ids
    assert "ninfer_v100" in preset_ids
    assert "vllm" in preset_ids

    async def fake_probe(v1_url, api_key="", timeout_s=0.45):
        if ":10100" in v1_url:
            return {"online": True, "models": [{"id": "qwen3.8-flash-next"}], "error": None}
        if ":8080" in v1_url:
            return {"online": True, "models": [{"id": "qwen4-35b-a3b"}], "error": None}
        return {"online": False, "models": [], "error": "down"}

    with patch.object(llm_providers, "detect_strata_instances", return_value=[]), \
         patch.object(llm_providers, "probe_provider_models", side_effect=fake_probe):
        engines = asyncio.run(llm_providers.detect_local_llm_servers())

    by_preset = {e["preset_id"]: e for e in engines}
    assert set(by_preset.keys()) == {"magnitude", "ninfer_v100"}
    assert by_preset["magnitude"]["models"] == ["qwen3.8-flash-next"]
    assert by_preset["ninfer_v100"]["models"] == ["qwen4-35b-a3b"]


def test_vram_warning_attached_when_other_engine_occupies_gpu():
    from types import SimpleNamespace

    mgr = LlamaServerManager()
    orig_proc = mgr.proc
    mgr.proc = None
    fake_res = SimpleNamespace(returncode=0, stdout="Tesla V100-PCIE-32GB, 32768, 22500, 10268, 25, 38, 45.2, 7.0\n", stderr="")
    try:
        with patch("llama_manager.subprocess.run", return_value=fake_res):
            tel = mgr.get_gpu_telemetry()
        assert tel["compute_cap"] == "7.0"
        assert "22.0 GB" in tel["vram_warning"]
    finally:
        mgr.proc = orig_proc


def test_settings_persists_llama_hardware_fields(client, auth):
    orig = client.get("/api/settings", headers=auth).json()
    try:
        payload = {**orig, "llama_flash_attn": "on", "llama_kv_cache": "q8_0", "llama_ple_mtp": "on", "llama_extra_args": "--batch-size 2048"}
        r = client.post("/api/settings", json=payload, headers=auth)
        assert r.status_code == 200
        saved = r.json()["settings"]
        assert saved["llama_flash_attn"] == "on"
        assert saved["llama_kv_cache"] == "q8_0"
        assert saved["llama_ple_mtp"] == "on"
        assert saved["llama_extra_args"] == "--batch-size 2048"
    finally:
        client.post("/api/settings", json=orig, headers=auth)


def test_providers_status_and_discover_endpoints(client, auth):
    r1 = client.get("/api/providers/status", headers=auth)
    assert r1.status_code == 200
    d1 = r1.json()
    assert isinstance(d1.get("local_engines"), list)
    assert any(p.get("id") == "ninfer_v100" for p in d1.get("presets", []))

    r2 = client.get("/api/providers/discover", headers=auth)
    assert r2.status_code == 200
    assert isinstance(r2.json().get("local_engines"), list)


def test_collect_gguf_variants_handles_split_shards_and_lora():
    import model_hub

    siblings = [
        {"rfilename": "Qwen4-35B-A3B-Uncensored-LoRA.gguf"},
        {"rfilename": "Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf"},
        {"rfilename": "mmproj-Qwen4-35B-A3B-BF16.gguf"},
        {"rfilename": "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf"},
        {"rfilename": "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf"},
        {"rfilename": "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M-00001-of-00002.gguf"},
    ]
    res = model_hub._collect_gguf_variants(siblings)
    assert res["mmproj_file"] == "mmproj-Qwen4-35B-A3B-BF16.gguf"
    assert "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf" in res["available_files"]
    assert "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M-00001-of-00002.gguf" in res["available_files"]
    assert all("lora" not in f.lower() for f in res["available_files"])


def test_hub_files_endpoint_validates_and_returns(client, auth):
    r_bad = client.get("/api/models/hub/files", params={"repo_id": "invalidrepo"}, headers=auth)
    assert r_bad.status_code == 400

    with patch("routers.models.list_hf_repo_files", return_value={"repo_id": "a/b", "revision": "main", "variants": [{"filename": "m.gguf", "size_gb": 4.2}], "mmproj_file": None, "aux_files": []}):
        r_ok = client.get("/api/models/hub/files", params={"repo_id": "a/b"}, headers=auth)
    assert r_ok.status_code == 200
    assert r_ok.json()["variants"][0]["filename"] == "m.gguf"


def test_describe_quant_and_hub_detail_endpoint(client, auth):
    import model_hub

    q = model_hub._describe_quant("Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf")
    assert q["quant"] == "AD-IQ4_XS"
    assert "4.25 bpw" in q["note"]

    r_bad = client.get("/api/models/hub/detail", params={"repo_id": "badrepo"}, headers=auth)
    assert r_bad.status_code == 400

    mock_detail = {
        "repo_id": "a/b",
        "name": "b",
        "author": "a",
        "revision": "main",
        "branches": ["main"],
        "downloads": 100,
        "likes": 10,
        "tags": ["gguf"],
        "arch": "qwen4",
        "readme": "# Scheda",
        "variants": [{"filename": "m.gguf", "quant": "Q4_K_M", "quality": "Bilanciata", "note": "4.85 bpw"}],
        "mmproj_file": None,
        "aux_files": [],
    }
    with patch("routers.models.get_hf_repo_detail", return_value=mock_detail):
        r_ok = client.get("/api/models/hub/detail", params={"repo_id": "a/b"}, headers=auth)
    assert r_ok.status_code == 200
    assert r_ok.json()["readme"] == "# Scheda"


@pytest.mark.windows
def test_download_dirs_validation_and_cancel_endpoint(client, auth, tmp_path):
    import os
    import config
    import pytest as _pt

    # Percorsi non validi su qualunque host: Windows di sistema, POSIX di sistema, traversal.
    with _pt.raises(ValueError):
        config.validate_download_dir("C:\\Windows\\System32")
    with _pt.raises(ValueError):
        config.validate_download_dir("/etc/models")
    with _pt.raises(ValueError):
        config.validate_download_dir("../outside")
    with _pt.raises(ValueError):
        config.validate_download_dir("..\\outside")

    # Percorsi nativi validi (assoluto in tmp_path e relativo sotto PROJECT_ROOT).
    native_abs = tmp_path / "models_dest"
    assert config.validate_download_dir(str(native_abs)) == native_abs.resolve()
    assert config.validate_download_dir("models/custom_llm") == (
        config.PROJECT_ROOT / "models" / "custom_llm"
    ).resolve()

    # Contratto cross-platform esplicito: sintassi di un altro SO rifiutata con errore chiaro.
    with patch.object(config, "_get_host_os", return_value="posix"):
        with _pt.raises(ValueError, match="Windows"):
            config.validate_download_dir("C:\\Windows\\System32")
        with _pt.raises(ValueError, match="Windows"):
            config.validate_download_dir("D:\\Modelli\\LLM")
        with _pt.raises(ValueError, match="Windows"):
            config.validate_download_dir("\\\\server\\share\\models")

    with patch.object(config, "_get_host_os", return_value="nt"):
        with _pt.raises(ValueError, match="POSIX"):
            config.validate_download_dir("/usr/local/models")

    # Su Windows reale, un percorso di sistema Windows viene rifiutato esplicitamente come tale.
    if os.name == "nt":
        with _pt.raises(ValueError, match="sistema"):
            config.validate_download_dir("C:\\Windows\\System32")

    r_dirs = client.get("/api/models/download/dirs", headers=auth)
    assert r_dirs.status_code == 200
    d_dirs = r_dirs.json()
    assert d_dirs["default_dir"]
    assert isinstance(d_dirs["candidates"], list)

    r_bad = client.post("/api/models/download/dirs", json={"dest_dir": "C:\\Windows"}, headers=auth)
    assert r_bad.status_code == 400

    r_cancel = client.post("/api/models/download/cancel", headers=auth)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["success"] is True

    # Test auto-detection of <Modelli>\LLM when extra_models_dirs has a Modelli root
    fake_cfg = {"primary_models_dir": str(tmp_path / "Modelli" / "Immagini"), "extra_models_dirs": [str(tmp_path / "Modelli")]}
    (tmp_path / "Modelli").mkdir(exist_ok=True)
    with patch("config.load_config", return_value=fake_cfg), \
         patch("config._extra_drive_model_dirs", return_value=[]):
        assert config.get_default_llm_download_dir() == (tmp_path / "Modelli" / "LLM")


def test_long_qwen4_model_name_is_not_aliased_to_qwen38(tmp_path):
    from unittest.mock import MagicMock

    mgr = LlamaServerManager()
    orig_proc = mgr.proc
    orig_info = mgr.current_model_info
    orig_status = mgr.status
    orig_msg = mgr.status_message

    m_file = tmp_path / "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf"
    m_file.write_bytes(b"GGUF" + b"\x00" * 1024)
    fake_bin = tmp_path / "llama-server.exe"
    fake_bin.write_bytes(b"stub")

    fake_proc = MagicMock()
    fake_proc.poll.return_value = 0
    fake_proc.stdout.readline.return_value = ""
    try:
        with patch.object(mgr, "stop_model"), \
             patch.object(mgr, "get_binary_path", return_value=str(fake_bin)), \
             patch.object(mgr, "_get_supported_flags", return_value={"-fa", "-ctk", "-ctv"}), \
             patch.object(mgr, "get_gpu_telemetry", return_value={"name": "Tesla V100", "vram_total_mb": 32768, "vram_free_mb": 30000, "backend": "cuda", "compute_cap": "7.0"}), \
             patch("llama_manager.subprocess.Popen", return_value=fake_proc):
            ok = mgr.start_model(model_path=str(m_file), ctx_size=32768)
        assert ok is True
        assert mgr.current_model_info["name"] == "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS"
        assert "Qwen 3.8" not in mgr.status_message
        assert mgr.get_status()["runtime_profile"] is not None
    finally:
        mgr.proc = orig_proc
        mgr.current_model_info = orig_info
        mgr.status = orig_status
        mgr.status_message = orig_msg
