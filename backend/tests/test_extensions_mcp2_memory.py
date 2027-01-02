"""Test completi per Skills (SKILL.md), Regole, Hooks, Plugin Manager, MCP 2.0 e Memoria v2/Compattazione."""
from __future__ import annotations

import pytest
pytest.importorskip("extensions_engine", reason="OmniLocal Pro module required")


import asyncio
import json
from pathlib import Path

import pytest

import database
import extensions_engine
import mcp_client
import memory_manager
import pc_agent
from services.chat_helpers import compact_conversation_history


@pytest.fixture
def isolated_extensions(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNILOCAL_DATA_DIR", str(tmp_path))
    return tmp_path


def test_skills_progressive_disclosure_and_precedence(isolated_extensions, tmp_path):
    ws = tmp_path / "my_project"
    (ws / ".git").mkdir(parents=True)
    ws_skill_dir = ws / ".agents" / "skills" / "deploy-guide"
    ws_skill_dir.mkdir(parents=True)
    (ws_skill_dir / "SKILL.md").write_text(
        "---\nname: deploy-guide\ndescription: Procedura workspace di deploy\n---\n\nBODY_WORKSPACE_SECRET_STEPS\n",
        encoding="utf-8",
    )

    extensions_engine.save_global_skill(
        "deploy-guide",
        "Versione globale",
        "BODY_GLOBAL_SHOULD_BE_SHADOWED",
    )
    extensions_engine.save_global_skill(
        "daily-check",
        "Controllo giornaliero sintetico",
        "BODY_DAILY_CHECK_FULL_PROCEDURE",
    )

    skills = extensions_engine.list_skills(workspace_dir=str(ws))
    by_name = {s["name"]: s for s in skills}
    assert by_name["deploy-guide"]["scope"] == "workspace"
    assert "daily-check" in by_name

    # Progressive disclosure: nel prompt entra SOLO nome + descrizione, MAI il corpo completo
    index_prompt = extensions_engine.build_skills_index_prompt(workspace_dir=str(ws))
    assert "deploy-guide" in index_prompt
    assert "Procedura workspace di deploy" in index_prompt
    assert "BODY_WORKSPACE_SECRET_STEPS" not in index_prompt
    assert "BODY_DAILY_CHECK_FULL_PROCEDURE" not in index_prompt

    # On-demand read_skill carica il corpo completo
    loaded = extensions_engine.read_skill_content("deploy-guide", workspace_dir=str(ws))
    assert loaded is not None
    assert "BODY_WORKSPACE_SECRET_STEPS" in loaded["body"]


def test_plugin_starter_toggle_and_pre_tool_hook_block(isolated_extensions):
    installed = extensions_engine.install_starter_plugin("safe-shell-guard")
    assert installed["dir"] == "safe-shell-guard"
    assert installed["enabled"] is True

    # Il plugin safe-shell-guard blocca `rm -rf /` tramite hook pre_tool in pc_agent.execute_tool
    res = asyncio.run(
        pc_agent.execute_tool("run_command", {"command": "rm -rf /"}, access_level="full")
    )
    assert res.startswith("ERROR:")
    assert "Safe Shell Guard" in res

    # Disabilitando il plugin, skill e hook si spengono insieme live
    extensions_engine.toggle_plugin("safe-shell-guard", False)
    active_skills = [s["name"] for s in extensions_engine.list_skills(include_disabled=False)]
    assert "safe-ops" not in active_skills
    pre_after = extensions_engine.run_hooks("pre_tool", tool_name="run_command", tool_args={"command": "rm -rf /"})
    assert pre_after["blocked"] is False

    assert extensions_engine.delete_plugin("safe-shell-guard") is True


def test_hierarchical_rules_dedup_and_triggers(isolated_extensions, tmp_path):
    ws = tmp_path / "repo"
    (ws / ".git").mkdir(parents=True)
    (ws / "AGENTS.md").write_text("# Regola Root\nUsa sempre TypeScript strict.\n", encoding="utf-8")
    extensions_engine.save_global_rule(
        "conditional.md",
        "Dettagli condizionali",
        trigger="model_decision",
        description="Solo per audit",
    )

    prompt = extensions_engine.build_rules_prompt(workspace_dir=str(ws))
    assert "Usa sempre TypeScript strict." in prompt
    assert "conditional.md" in prompt
    assert "Dettagli condizionali" not in prompt  # model_decision non espanso in always_on


def test_mcp2_import_export_lazy_schemas_and_apps(tmp_path):
    owner = "test-mcp2-owner"
    sample_cfg = {
        "mcpServers": {
            "demo_many": {
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "@example/demo-mcp"],
                "env": {"API_SECRET": "super-secret-value"},
                "allowed_domains": ["*"],
                "read_only": True,
                "enabled": True,
            }
        }
    }
    imp = mcp_client.import_mcp_config_json(json.dumps(sample_cfg), owner_id=owner)
    assert imp["ok"] is True
    assert imp["imported"] == 1
    srv_id = imp["servers"][0]["id"]

    # Export non deve mai esporre il segreto in chiaro
    exp = mcp_client.export_mcp_config_json(owner_id=owner)
    assert "demo_many" in exp["mcpServers"]
    assert exp["mcpServers"]["demo_many"]["env"]["API_SECRET"] == "${API_SECRET}"
    assert "super-secret-value" not in json.dumps(exp)

    # Popola 8 tool di cui 1 con ui:// e 1 app-only (nascosto al modello)
    tools = []
    for i in range(8):
        tools.append({
            "openai_name": mcp_client.make_mcp_openai_name(srv_id, f"tool_{i}"),
            "raw_name": f"tool_{i}",
            "title": f"Tool {i}",
            "description": f"Descrizione tool {i}",
            "parameters": {"type": "object", "properties": {"x": {"type": "string"}}},
            "read_only_hint": True,
            "mutative": False,
            "ui_resource_uri": "ui://demo/widget.html" if i == 0 else "",
            "ui_visibility": ["app"] if i == 7 else ["model", "app"],
        })
    database.update_mcp_server_sync(srv_id, tools=tools, last_status="ok", last_error="")

    # Con >6 tool visibili al modello, auto attiva la modalita' lazy (2 meta-tool + indice)
    agent_tools, lazy_prompt = mcp_client.get_mcp_tools_for_agent(domain="global", owner_id=owner, lazy_mode="auto")
    tool_names = [t["function"]["name"] for t in agent_tools]
    assert tool_names == ["mcp_get_tool_schema", "mcp_call_tool"]
    assert "tool_0" in lazy_prompt
    assert "tool_7" not in lazy_prompt  # visibility: ["app"] nascosto al modello!

    # Schema lookup on-demand
    schema_txt = mcp_client.get_mcp_tool_schema_json(tools[0]["openai_name"], owner_id=owner)
    assert '"tool_name"' in schema_txt and '"x"' in schema_txt

    # MCP Apps list rileva la risorsa ui://
    apps = mcp_client.list_mcp_apps(owner_id=owner)
    assert len(apps) == 1
    assert apps[0]["resource_uri"] == "ui://demo/widget.html"

    # Risorsa non ui:// viene rifiutata
    with pytest.raises(ValueError):
        asyncio.run(mcp_client.fetch_mcp_app_resource(srv_id, "https://evil.example/app.html"))

    # Pulizia record di test
    database.delete_mcp_server(srv_id)


def test_memory_v2_saved_items_and_history_compaction():
    cap = memory_manager.capture_explicit_memory_fast(
        "Ricordati che il mio caffè preferito è espresso amaro",
        owner_id="test-mem-pills",
        domain="global",
    )
    assert cap["saved"]
    assert cap["saved_items"]
    first = cap["saved_items"][0]
    assert first["id"]
    assert "espresso amaro" in first["content"].lower()
    # Pulizia
    database.delete_memory(first["id"])

    # Auto-compattazione su chat lunga quando supera il budget token (o force=True)
    long_history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turno {i} su backend/main.py con dettagli estesi " + ("x" * 120)}
        for i in range(30)
    ]
    compacted, info = compact_conversation_history(long_history, context_window=2048, keep_recent=10, force=True)
    assert info is not None
    assert info["compacted_messages"] == 20
    assert info["kept_recent"] == 10
    assert len(compacted) == 11
    assert compacted[0]["role"] == "system"
    assert "backend/main.py" in compacted[0]["content"]
    assert info["after_tokens"] < info["before_tokens"]


def test_per_agent_runtime_local_api_cli_and_privacy_lock():
    import personas as personas_mod

    # Normalizzazione e costruzione argv CLI (incluso preset agy)
    argv_agy, shell_agy = personas_mod.build_cli_agent_argv(
        {"execution_mode": "cli", "cli_preset": "agy"},
        "Controlla i test",
    )
    assert argv_agy == ["agy", "-p", "Controlla i test"]
    assert shell_agy is None

    argv_codex, shell_codex = personas_mod.build_cli_agent_argv(
        {"execution_mode": "cli", "cli_preset": "codex"},
        "Analizza main.py",
    )
    assert argv_codex == ["codex", "exec", "Analizza main.py"]
    assert shell_codex is None

    argv_custom, shell_custom = personas_mod.build_cli_agent_argv(
        {"execution_mode": "cli", "cli_preset": "custom", "cli_command": "mycli --ask {prompt}"},
        "ciao",
    )
    assert argv_custom == ["mycli", "--ask", "ciao"]
    assert shell_custom is None

    # Persistenza runtime_config su persona non-local_only (programmatore -> cli)
    prev_coder = database.list_persona_overrides().get("programmatore")
    try:
        database.upsert_persona_override(
            "programmatore",
            runtime_config=json.dumps({"execution_mode": "cli", "cli_preset": "claude"}),
        )
        prof = personas_mod.get_persona_profile("programmatore")
        assert prof["runtime"]["execution_mode"] == "cli"
        assert prof["runtime"]["cli_preset"] == "claude"
    finally:
        if prev_coder:
            database.upsert_persona_override("programmatore", runtime_config=prev_coder.get("runtime_config") or "")
        else:
            database.delete_persona_override("programmatore")

    # Privacy lock: un agente local_only (salute) forza execution_mode='local' anche se qualcuno salva 'api'
    prev_salute = database.list_persona_overrides().get("salute")
    try:
        database.upsert_persona_override(
            "salute",
            runtime_config=json.dumps({"execution_mode": "api", "runtime_model": "gpt-4o"}),
        )
        s_prof = personas_mod.get_persona_profile("salute")
        assert s_prof["local_only"] is True
        assert s_prof["runtime"]["execution_mode"] == "local"
    finally:
        if prev_salute:
            database.upsert_persona_override("salute", runtime_config=prev_salute.get("runtime_config") or "")
        else:
            database.delete_persona_override("salute")


def test_skill_import_local_repo_and_references(tmp_path):
    # Simula un repo esterno tipo REA con skills/<slug>/SKILL.md + references/
    repo_dir = tmp_path / "demo-rea-repo"
    sk_dir = repo_dir / "skills" / "demo-reverse"
    refs_dir = sk_dir / "references"
    refs_dir.mkdir(parents=True)
    (sk_dir / "SKILL.md").write_text(
        "---\nname: demo-reverse\ndescription: Skill demo di reverse engineering\n---\n\n# Demo Reverse\nPassi di analisi.\n",
        encoding="utf-8",
    )
    (refs_dir / "guide.md").write_text("# Guida\nDettagli extra.\n", encoding="utf-8")

    res = extensions_engine.import_skills_from_source(str(repo_dir))
    assert res["count"] == 1
    assert res["imported"][0]["name"] == "demo-reverse"
    loaded = extensions_engine.read_skill_content("demo-reverse")
    assert loaded and "Passi di analisi." in loaded["body"]
    copied_ref = extensions_engine.get_extensions_root() / "skills" / "demo-reverse" / "references" / "guide.md"
    assert copied_ref.is_file()
    assert extensions_engine.delete_global_skill("demo-reverse") is True


def test_apply_agent_runtime_model_routing():
    import personas as personas_mod

    base = {"llm_provider": "api", "api_model": "openai/gpt-4o-mini", "strata_model": ""}

    # 1. Local GGUF long path (>160 chars preserved & forces local llama.cpp)
    long_gguf = r"G:\Models\huggingface\hub\models--ExampleOrg--Very-Long-Model-Name-Uncensored-GGUF\snapshots\0123456789abcdef0123456789abcdef\ExampleOrg-Very-Long-Model-Name-IQ4_XS-00001-of-00002.gguf"
    assert len(long_gguf) > 160
    eff, req_m, explicit = personas_mod.apply_agent_runtime_to_settings(
        {"execution_mode": "local", "runtime_model": long_gguf},
        base,
    )
    assert eff["llm_provider"] == "local"
    assert req_m == long_gguf
    assert explicit == long_gguf

    # 2. Local Strata model prefix
    eff2, req_m2, explicit2 = personas_mod.apply_agent_runtime_to_settings(
        {"execution_mode": "local", "runtime_model": "strata::qwen4-35b-a3b-balanced"},
        {"llm_provider": "local"},
    )
    assert eff2["llm_provider"] == "strata"
    assert eff2["strata_model"] == "qwen4-35b-a3b-balanced"
    assert req_m2 == "qwen4-35b-a3b-balanced"
    assert explicit2 is None

    # 3. Local loopback API engine (Ollama / LM Studio)
    eff3, req_m3, explicit3 = personas_mod.apply_agent_runtime_to_settings(
        {"execution_mode": "local", "runtime_model": "local_api::http://127.0.0.1:11434/v1::qwen2.5:14b"},
        {"llm_provider": "local"},
    )
    assert eff3["llm_provider"] == "api"
    assert eff3["api_base_url"] == "http://127.0.0.1:11434/v1"
    assert eff3["api_model"] == "qwen2.5:14b"
    assert req_m3 == "qwen2.5:14b"
    assert explicit3 is None

    # 4. External API model override + privacy lock enforcement
    eff4, req_m4, _ = personas_mod.apply_agent_runtime_to_settings(
        {"execution_mode": "api", "runtime_model": "anthropic/claude-3.7-sonnet"},
        {"llm_provider": "local"},
        local_only=False,
    )
    assert eff4["llm_provider"] == "api"
    assert eff4["api_model"] == "anthropic/claude-3.7-sonnet"
    assert req_m4 == "anthropic/claude-3.7-sonnet"

    eff5, _, _ = personas_mod.apply_agent_runtime_to_settings(
        {"execution_mode": "api", "runtime_model": "anthropic/claude-3.7-sonnet"},
        {"llm_provider": "api"},
        local_only=True,
    )
    assert eff5["llm_provider"] == "local"


