"""Test offline per i miglioramenti di computer_control:
safety gate, fast-path L0 e streaming dei comandi compatti.
Nessun test esegue mouse/tastiera reali ne' chiama modelli esterni."""

import pytest
pytest.importorskip("pc_action_gate", reason="OmniLocal Pro module required")

import inspect
import json

import pytest

import pc_action_gate
import pc_agent
import pc_computer_agent


@pytest.fixture(autouse=True)
def _isolated_stop_state(monkeypatch, tmp_path):
    """Isola i test dallo stato STOP locale (file scratch o evento in memoria)."""
    pc_computer_agent._STOP_EVENT.clear()
    monkeypatch.setattr(pc_computer_agent, "STOP_FILE", tmp_path / "STOP")
    yield
    pc_computer_agent._STOP_EVENT.clear()


# --------------------------------------------------------------- safety gate

def test_gate_allows_safe_actions():
    safe_actions = [
        {"action": "move", "x": 10, "y": 20},
        {"action": "scroll", "amount": -5},
        {"action": "draw", "points": [[1, 2], [3, 4]]},
        {"action": "wait", "seconds": 0.2},
        {"action": "launch", "app": "notepad"},
        {"action": "key", "keys": ["ctrl", "s"]},
        {"action": "type", "text": "ciao mondo"},
        {"action": "click", "x": 10, "y": 10},
    ]
    for act in safe_actions:
        assert pc_action_gate.evaluate_action(act).decision == "allow", act


def test_gate_confirms_risky_keys():
    for keys in (
        ["alt", "f4"],
        "Ctrl+W",
        ["shift", "delete"],
        ["ctrl", "enter"],
        ["win", "l"],
    ):
        dec = pc_action_gate.evaluate_action({"action": "key", "keys": keys})
        assert dec.decision == "confirm", keys
        assert dec.rule == "risky_key_combo"


def test_gate_denies_blocked_keys_and_unknown_actions():
    assert pc_action_gate.evaluate_action({"action": "key", "keys": ["win", "r"]}).decision == "deny"
    assert pc_action_gate.evaluate_action({"action": "key", "keys": "Win+R"}).decision == "deny"
    assert pc_action_gate.evaluate_action({"action": "exec", "cmd": "calc"}).decision == "deny"
    assert pc_action_gate.evaluate_action("click").decision == "deny"


def test_gate_denies_launch_not_in_allowlist():
    assert pc_action_gate.evaluate_action({"action": "launch", "app": "cmd"}).decision == "deny"
    assert pc_action_gate.evaluate_action({"action": "launch", "app": "calc"}).decision == "allow"


def test_gate_confirms_newline_and_credentials_in_type():
    assert pc_action_gate.evaluate_action({"action": "type", "text": "ciao\n"}).decision == "confirm"
    assert pc_action_gate.evaluate_action({"action": "type", "text": "la mia password è xyz"}).decision == "confirm"
    assert pc_action_gate.evaluate_action({"action": "type", "text": "4111 1111 1111 1111"}).decision == "confirm"
    assert pc_action_gate.evaluate_action({"action": "type", "text": "testo normale"}).decision == "allow"


def test_gate_confirms_click_on_risky_target_near_click():
    targets = [("Send", 100.0, 100.0), ("Cancel", 400.0, 100.0)]
    # Il click (5,5) in coordinate modello con sx=sy=20 cade su (100,100): Send.
    dec = pc_action_gate.evaluate_action(
        {"action": "click", "x": 5, "y": 5},
        targets=targets,
        sx=20.0,
        sy=20.0,
    )
    assert dec.decision == "confirm"
    assert dec.rule == "risky_target"
    assert "Send" in dec.reason

    # Click lontano dal controllo rischioso: consentito.
    dec2 = pc_action_gate.evaluate_action(
        {"action": "click", "x": 20, "y": 20},
        targets=targets,
        sx=20.0,
        sy=20.0,
    )
    assert dec2.decision == "allow"


# --------------------------------------------------------------- fast path L0

def test_l0_plan_expanded_commands():
    p = pc_computer_agent._l0_plan("scorri giù di 3")
    assert p and p["actions"] == [{"action": "scroll", "amount": -3}]
    p = pc_computer_agent._l0_plan("scorri su")
    assert p and p["actions"][0]["amount"] == 6
    p = pc_computer_agent._l0_plan("copia")
    assert p and p["actions"] == [{"action": "key", "keys": ["ctrl", "c"]}]
    p = pc_computer_agent._l0_plan("salva")
    assert p and p["actions"] == [{"action": "key", "keys": ["ctrl", "s"]}]
    p = pc_computer_agent._l0_plan("chiudi scheda")
    assert p and p["actions"] == [{"action": "key", "keys": ["ctrl", "w"]}]
    p = pc_computer_agent._l0_plan("clicca 120, 340")
    assert p and p["actions"] == [{"action": "click", "x": 120, "y": 340}]


def test_l0_plan_preserves_existing_open_and_type():
    p = pc_computer_agent._l0_plan("apri notepad e scrivi ciao")
    assert p is not None
    acts = p["actions"]
    assert acts[0] == {"action": "launch", "app": "notepad"}
    assert acts[-1] == {"action": "type", "text": "ciao"}
    assert pc_computer_agent._l0_plan("fai una cosa strana") is None


class _FakeController:
    dry_run = True

    def execute(self, action, sx=1.0, sy=1.0, bounds=None):
        raise AssertionError("il test non deve eseguire azioni reali")


def test_l0_macro_uses_gate_callback_and_detects_block():
    seen = []

    def exec_ok(act, idx):
        seen.append(act)
        return "ok"

    res = pc_computer_agent._try_l0_macro("copia", _FakeController(), execute_action=exec_ok)
    assert res and not res.get("error")
    assert seen == [{"action": "key", "keys": ["ctrl", "c"]}]

    def exec_blocked(act, idx):
        return "BLOCCATO dal safety gate (blocked_key_combo): test"

    res2 = pc_computer_agent._try_l0_macro(
        "premi win+r", _FakeController(), execute_action=exec_blocked
    )
    assert res2 and res2.get("error") is True


# ----------------------------------------------------- streaming comandi DSL

class _FakeResp:
    status_code = 200
    headers = {"content-type": "text/event-stream"}

    def __init__(self, lines):
        self._lines = list(lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        return None

    def iter_lines(self):
        for line in self._lines:
            yield line

    def read(self):
        return b""


class _FakeClient:
    def __init__(self, lines):
        self._lines = lines

    def stream(self, *args, **kwargs):
        return _FakeResp(self._lines)


def _sse(piece: str) -> str:
    return "data: " + json.dumps({"choices": [{"delta": {"content": piece}}]})


def test_streaming_executes_complete_compact_lines():
    lines = [
        _sse("click 10 20\nscr"),
        _sse("oll -3\n"),
        "data: [DONE]",
    ]
    seen = []

    def cb(raw_line):
        seen.append(raw_line)
        return False

    res = pc_computer_agent._call_model_streaming(
        _FakeClient(lines), "http://x/v1/chat/completions", {}, {}, on_compact_line=cb
    )
    assert seen == ["click 10 20", "scroll -3"]
    assert res.get("_stopped") is not True


def test_streaming_stops_early_when_callback_returns_true():
    lines = [
        _sse("click 10 20\n"),
        _sse("scroll -3\n"),
        "data: [DONE]",
    ]
    seen = []

    def cb(raw_line):
        seen.append(raw_line)
        return True

    res = pc_computer_agent._call_model_streaming(
        _FakeClient(lines), "http://x/v1/chat/completions", {}, {}, on_compact_line=cb
    )
    assert seen == ["click 10 20"]
    assert res.get("_early_stop") is True


def test_streaming_json_keeps_early_abort_and_skips_line_callback():
    lines = [
        _sse('{"action":'),
        _sse('"click","x":1,"y":2}'),
        "data: [DONE]",
    ]
    seen = []

    def cb(raw_line):
        seen.append(raw_line)
        return False

    res = pc_computer_agent._call_model_streaming(
        _FakeClient(lines), "http://x/v1/chat/completions", {}, {}, on_compact_line=cb
    )
    assert seen == []
    assert '"click"' in res.get("_content", "")


# ----------------------------------------------------- plumbing conferma

def test_confirm_action_plumbing_signatures():
    assert "confirm_action" in inspect.signature(pc_agent.execute_tool).parameters
    assert "confirm_action" in inspect.signature(pc_computer_agent.run_computer_task).parameters
    assert "confirm_action" in inspect.signature(
        pc_computer_agent.handle_computer_control
    ).parameters


# --------------------------- streaming + conferma senza input reali

def test_streaming_confirm_approve_and_deny_no_real_input(monkeypatch, tmp_path):
    """Percorso completo: modello finto in streaming -> gate -> confirm_action
    -> controller simulato. Nessun mouse/tastiera/schermo reale."""
    from PIL import Image
    import pc_agent_widget

    def _run_case(name, approve, scripts, max_steps):
        case_dir = tmp_path / name
        case_dir.mkdir()
        created = []
        confirm_calls = []
        progress = []

        class _RecordingController:
            def __init__(self, dry_run=False):
                self.dry_run = dry_run
                self.log = []
                created.append(self)

            def execute(self, action, sx=1.0, sy=1.0, bounds=None):
                self.log.append(action)
                return f"SIMULATO: {action.get('action')}"

        monkeypatch.setattr(pc_computer_agent, "IS_WINDOWS", True)
        monkeypatch.setattr(pc_agent_widget, "ensure_widget_running", lambda: False)
        monkeypatch.setattr(pc_computer_agent, "SCRATCH_DIR", case_dir)
        monkeypatch.setattr(pc_computer_agent, "STOP_FILE", case_dir / "STOP")
        monkeypatch.setattr(
            pc_computer_agent, "ACTIVE_RUN_FILE", case_dir / "ACTIVE_RUN.json"
        )
        monkeypatch.setattr(pc_computer_agent, "ComputerController", _RecordingController)
        monkeypatch.setattr(pc_computer_agent, "_looks_like_uia_available", lambda: False)
        monkeypatch.setattr(pc_computer_agent, "_foreground_window_title", lambda: "Test")
        monkeypatch.setattr(
            pc_computer_agent,
            "_resolve_llm_target",
            lambda: {
                "v1_url": "http://fake.invalid/v1",
                "headers": {},
                "model_id": "fake-model",
                "provider": "strata",
            },
        )

        def _fake_grab(all_screens=False):
            return Image.new("RGB", (320, 200), (30, 40, 50))

        monkeypatch.setattr(pc_computer_agent.ImageGrab, "grab", _fake_grab)

        def _no_settle(*args, **kwargs):
            raise RuntimeError("settle saltato nel test")

        monkeypatch.setattr(pc_computer_agent, "_wait_for_ui_settle", _no_settle)

        calls = {"n": 0}

        def _fake_stream(client, url, headers, payload, on_compact_line=None):
            idx = min(calls["n"], len(scripts) - 1)
            calls["n"] += 1
            lines = scripts[idx]
            for line in lines:
                if on_compact_line is not None and on_compact_line(line):
                    break
            return {"_content": "\n".join(lines)}

        monkeypatch.setattr(
            pc_computer_agent, "_call_model_streaming", _fake_stream
        )

        def _confirm(action, reason):
            confirm_calls.append((action, reason))
            return approve

        out = pc_computer_agent.run_computer_task(
            "esegui un test controllato",
            max_steps=max_steps,
            max_seconds=30,
            dry_run=False,
            on_progress=progress.append,
            confirm_action=_confirm,
        )
        safety_files = list(case_dir.glob("run_*/safety.jsonl"))
        safety = []
        if safety_files:
            safety = [
                json.loads(line)
                for line in safety_files[-1].read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        assert not out.startswith("ERROR:"), f"run_computer_task fallito inattesamente: {out}"
        assert len(created) == 1, f"ComputerController non creato (out={out!r})"
        return out, created[0], confirm_calls, progress, safety

    # Approvazione: scroll parte subito in streaming, alt+f4 chiede conferma
    # e viene eseguito solo dopo l'ok; al secondo step arriva "done".
    out_ok, ctrl_ok, confirms_ok, progress_ok, safety_ok = _run_case(
        "approve",
        True,
        [["scroll -2", "key alt+f4"], ["done riepilogo test"]],
        max_steps=2,
    )
    assert [a.get("action") for a in ctrl_ok.log] == ["scroll", "key"]
    assert len(confirms_ok) == 1
    assert "finestra" in confirms_ok[0][1].lower()
    assert any("azione in streaming" in str(p.get("message")) for p in progress_ok)
    assert any("conferma richiesta" in str(p.get("message")) for p in progress_ok)
    assert len(safety_ok) == 2
    assert safety_ok[0]["decision"] == "allow"
    assert safety_ok[1]["decision"] == "confirm"
    assert safety_ok[1]["approved"] is True
    assert "riepilogo test" in out_ok

    # Rifiuto: l'azione rischiosa non arriva al controller (fail-closed).
    out_no, ctrl_no, confirms_no, _prog_no, safety_no = _run_case(
        "deny",
        False,
        [["key alt+f4"]],
        max_steps=1,
    )
    assert ctrl_no.log == []
    assert len(confirms_no) == 1
    assert len(safety_no) == 1
    assert safety_no[0]["decision"] == "confirm"
    assert safety_no[0]["approved"] is False
    assert "NON ESEGUITO" in out_no


def test_run_computer_task_rejects_non_windows_platform(monkeypatch):
    """Comportamento reale su host non Windows: esce subito senza creare controller o usare periferiche."""
    created = []

    class _FailIfInstantiated:
        def __init__(self, *args, **kwargs):
            created.append(True)
            raise AssertionError("ComputerController non deve essere creato su non-Windows")

    monkeypatch.setattr(pc_computer_agent, "IS_WINDOWS", False)
    monkeypatch.setattr(pc_computer_agent, "ComputerController", _FailIfInstantiated)
    monkeypatch.setattr(
        pc_computer_agent.ImageGrab,
        "grab",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("ImageGrab non deve essere chiamato")),
    )

    out = pc_computer_agent.run_computer_task("apri calcolatrice", max_steps=1, max_seconds=10)
    assert out.startswith("ERROR:")
    assert "windows" in out.lower()
    assert created == []
