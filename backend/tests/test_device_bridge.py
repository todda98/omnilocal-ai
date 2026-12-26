"""Test di sicurezza e contratto per il Ponte MCP Telefono-Server (Fase 0-1)."""

import pytest
pytest.importorskip("device_bridge", reason="OmniLocal Pro module required")

import time

import pytest
from fastapi.testclient import TestClient

import device_bridge
import main


def _pair_test_device(name: str = "Galaxy S25 Ultra (Mock)"):
    started = device_bridge.start_pairing_session(device_name=name)
    assert len(started["sas"]) == 6
    done = device_bridge.complete_pairing_session(pairing_code=started["pairing_code"], device_name=name)
    assert all(v is False for v in done["scopes"].values()), "Tutti gli scope devono partire disattivati"
    return done


def test_bridge_fail_closed_disabled_and_wrong_scope():
    paired = _pair_test_device()
    dev = device_bridge.get_device(paired["device_id"])
    assert dev is not None

    # Strumento disattivato di default -> POLICY_DENIED
    ok, code, _ = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="device_status",
        arguments={},
        request_id="req_disabled_1",
        issued_at_ms=int(time.time() * 1000),
    )
    assert ok is False
    assert code == "POLICY_DENIED"

    # Abilita solo device:status:read e prova calendar_events -> POLICY_DENIED
    device_bridge.update_device_scopes(paired["device_id"], {"device:status:read": True})
    dev = device_bridge.get_device(paired["device_id"])
    ok2, code2, _ = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="calendar_events",
        arguments={"days": 3},
        request_id="req_wrong_scope_1",
        issued_at_ms=int(time.time() * 1000),
    )
    assert ok2 is False
    assert code2 == "POLICY_DENIED"


def test_bridge_replay_protection_and_clamping():
    paired = _pair_test_device()
    device_bridge.update_device_scopes(
        paired["device_id"],
        {"device:calendar:read": True, "device:contacts:read": True},
    )
    dev = device_bridge.get_device(paired["device_id"])
    now_ms = int(time.time() * 1000)

    # Clamping calendario days <= 14
    ok, code, clean = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="calendar_events",
        arguments={"days": 90, "limit": 50},
        request_id="req_clamp_1",
        issued_at_ms=now_ms,
    )
    assert ok is True
    assert code == ""
    assert clean["days"] == 14
    assert clean["limit"] == 20

    # Replay stesso request_id -> REPLAY_DUPLICATE
    ok_dup, code_dup, _ = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="calendar_events",
        arguments={"days": 3},
        request_id="req_clamp_1",
        issued_at_ms=now_ms,
    )
    assert ok_dup is False
    assert code_dup == "REPLAY_DUPLICATE"

    # Timestamp scaduto -> REPLAY_EXPIRED
    ok_old, code_old, _ = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="calendar_events",
        arguments={"days": 3},
        request_id="req_old_1",
        issued_at_ms=now_ms - 120_000,
    )
    assert ok_old is False
    assert code_old == "REPLAY_EXPIRED"

    # Contatti con query < 2 char -> POLICY_DENIED
    ok_q, code_q, _ = device_bridge.validate_replay_and_policy(
        device=dev,
        tool_name="contacts_search",
        arguments={"query": "a"},
        request_id="req_short_q",
        issued_at_ms=now_ms,
    )
    assert ok_q is False
    assert code_q == "POLICY_DENIED"


def test_bridge_revocation_and_ws_protocol_mismatch():
    paired = _pair_test_device()
    assert device_bridge.authenticate_device(paired["device_id"], paired["device_token"]) is not None
    assert device_bridge.revoke_device(paired["device_id"]) is True
    assert device_bridge.authenticate_device(paired["device_id"], paired["device_token"]) is None

    client = TestClient(main.app)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/device/bridge") as ws:
            ws.send_json({
                "bridge_protocol": "0.1-invalid",
                "device_id": paired["device_id"],
                "device_token": paired["device_token"],
            })
            ws.receive_json()


def test_bridge_audit_log_minimization():
    paired = _pair_test_device()
    device_bridge.record_audit(
        device_id=paired["device_id"],
        tool_name="device_status",
        outcome="ok",
        duration_ms=42,
        item_count=1,
    )
    logs = device_bridge.list_audit_logs(limit=10)
    assert any(l["device_id"] == paired["device_id"] and l["tool_name"] == "device_status" for l in logs)
    assert set(logs[0].keys()) <= {
        "id", "device_id", "tool_name", "outcome", "duration_ms", "item_count", "error_code", "created_at"
    }
