"""I comandi CLI degli agenti non passano da una shell e non accettano metacaratteri."""
import pytest

import personas

pytestmark = pytest.mark.security


def _runtime(command: str) -> dict:
    return {
        "execution_mode": "cli",
        "cli_preset": "custom",
        "cli_command": command,
    }


def test_custom_command_with_shell_metacharacters_is_rejected():
    for command in (
        "echo ciao && calc",
        "echo ciao; rm -rf /",
        "tool | more",
        "tool > output.txt",
        "tool `whoami`",
    ):
        argv, shell_cmd = personas.build_cli_agent_argv(_runtime(command), "ciao")
        assert argv is None, command
        assert shell_cmd is None, command


def test_hostile_prompt_stays_a_single_argument():
    argv, shell_cmd = personas.build_cli_agent_argv(
        {"execution_mode": "cli", "cli_preset": "claude"},
        "ciao & calc",
    )
    assert argv == ["claude", "-p", "ciao & calc"]
    assert shell_cmd is None

    argv_custom, shell_custom = personas.build_cli_agent_argv(
        _runtime("mycli --ask {prompt}"),
        "x; rm -rf /",
    )
    assert argv_custom == ["mycli", "--ask", "x; rm -rf /"]
    assert shell_custom is None


def test_custom_command_without_placeholder_appends_prompt():
    argv, shell_cmd = personas.build_cli_agent_argv(_runtime("mycli --ask"), "ciao")
    assert argv == ["mycli", "--ask", "ciao"]
    assert shell_cmd is None


def test_presets_still_work():
    for preset, expected in (
        ("claude", ["claude", "-p", "ciao"]),
        ("codex", ["codex", "exec", "ciao"]),
        ("agy", ["agy", "-p", "ciao"]),
    ):
        argv, shell_cmd = personas.build_cli_agent_argv(
            {"execution_mode": "cli", "cli_preset": preset}, "ciao"
        )
        assert argv == expected
        assert shell_cmd is None
