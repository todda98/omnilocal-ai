"""Unit test per pc_noca_layer (Semantic UI Tree, StepAssessor, Credential Isolation) e preset CLI NOCA."""

import pytest
pytest.importorskip("pc_noca_layer", reason="OmniLocal Pro module required")

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pc_noca_layer
import personas


def test_format_semantic_ui_tree_prioritizes_interactive_roles():
    els = [
        pc_noca_layer.UIElement(role="Text", name="Titolo statico", cx=200, cy=100),
        pc_noca_layer.UIElement(role="Button", name="Salva", cx=400, cy=300),
        pc_noca_layer.UIElement(role="Edit", name="Cerca", cx=600, cy=200),
    ]
    out = pc_noca_layer.format_semantic_ui_tree(els, orig_w=1000, orig_h=1000, mod_w=500, mod_h=500)
    assert out.startswith("[Button] Salva@(200,150)")
    assert "[Edit] Cerca@(300,100)" in out
    assert "[Text] Titolo statico@(100,50)" in out


def test_resolve_semantic_target_fuzzy_and_role():
    els = [
        pc_noca_layer.UIElement(role="Text", name="Salva come", cx=10, cy=10),
        pc_noca_layer.UIElement(role="Button", name="Salva", cx=120, cy=240),
        pc_noca_layer.UIElement(role="Button", name="Annulla", cx=220, cy=240),
    ]
    hit = pc_noca_layer.resolve_semantic_target("salva", els)
    assert hit is not None
    assert hit.name == "Salva"
    assert (hit.cx, hit.cy) == (120, 240)

    hit_prefix = pc_noca_layer.resolve_semantic_target("ann", els, role_hint="Button")
    assert hit_prefix is not None
    assert hit_prefix.name == "Annulla"


def test_step_assessor_detects_window_change_ui_change_and_no_effect_streak():
    assessor = pc_noca_layer.StepAssessor()
    el_a = [pc_noca_layer.UIElement(role="Button", name="Apri", cx=100, cy=100)]
    el_b = [pc_noca_layer.UIElement(role="Button", name="Salva", cx=150, cy=150)]

    r0 = assessor.assess(window_title="Blocco note", screen_changed=True, ui_elements=el_a)
    assert r0["status"] == "initial"

    r1 = assessor.assess(window_title="Blocco note", screen_changed=False, ui_elements=el_a, last_action_summary="click(10,10)")
    assert r1["status"] == "no_effect"
    assert r1["no_effect_streak"] == 1
    assert "[ASSESSOR]" in r1["note"]

    r2 = assessor.assess(window_title="Blocco note", screen_changed=False, ui_elements=el_a, last_action_summary="click(10,10)")
    assert r2["status"] == "no_effect"
    assert r2["no_effect_streak"] == 2
    assert "ATTENZIONE" in r2["note"]

    r3 = assessor.assess(window_title="Blocco note", screen_changed=False, ui_elements=el_b)
    assert r3["status"] == "ok_ui_changed"
    assert r3["no_effect_streak"] == 0

    r4 = assessor.assess(window_title="Salva con nome", screen_changed=True, ui_elements=el_b)
    assert r4["status"] == "ok_window_changed"
    assert "Salva con nome" in r4["note"]


def test_scrub_subprocess_env_removes_secrets_keeps_safe_vars():
    fake_env = {
        "PATH": "C:\\Windows\\System32",
        "USERNAME": "demo",
        "OPENAI_API_KEY": "sk-secret",
        "ANTHROPIC_API_KEY": "sk-ant-secret",
        "GEMINI_API_KEY": "AIza-secret",
        "OPENROUTER_API_KEY": "or-secret",
        "OMNILOCAL_API_TOKEN": "tok-secret",
        "GITHUB_TOKEN": "ghp_secret",
        "CUSTOM_SECRET": "xyz",
    }
    clean = pc_noca_layer.scrub_subprocess_env(fake_env)
    assert clean["PATH"] == "C:\\Windows\\System32"
    assert clean["USERNAME"] == "demo"
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "OMNILOCAL_API_TOKEN", "GITHUB_TOKEN", "CUSTOM_SECRET"):
        assert k not in clean


def test_noca_cli_preset_registered():
    assert "noca" in personas.VALID_CLI_PRESETS
    rt = personas.normalize_runtime_config({"execution_mode": "cli", "cli_preset": "noca"})
    assert rt["cli_preset"] == "noca"
    argv, shell_cmd = personas.build_cli_agent_argv(rt, "Apri Chrome")
    assert argv == ["noca", "run", "Apri Chrome"]
    assert shell_cmd is None
