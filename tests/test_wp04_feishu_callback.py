"""WP-04: Feishu callback adapter (auth / replay / approval-only chain)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import ExecutionSettings, SigForgeSettings
from sigforge.notifications.feishu_callback import (
    CallbackResult,
    FeishuCallbackAdapter,
    FeishuCallbackConfig,
    compute_lark_signature,
    verify_lark_signature,
)

ENCRYPT_KEY = "0123456789abcdef0123456789abcdef"


def _config(**overrides) -> FeishuCallbackConfig:
    base = {
        "verification_token": "test-verification-token",
        "encrypt_key": "0123456789abcdef0123456789abcdef",
    }
    base.update(overrides)
    return FeishuCallbackConfig(**base)


def _headers(timestamp: str, nonce: str, body: bytes, encrypt_key: str) -> dict[str, str]:
    sig = compute_lark_signature(timestamp, nonce, body, encrypt_key)
    return {
        "x-lark-request-timestamp": timestamp,
        "x-lark-request-nonce": nonce,
        "x-lark-signature": sig,
    }


def test_url_verification_returns_challenge():
    adapter = FeishuCallbackAdapter(_config())
    payload = {"challenge": "abc123", "token": "test-verification-token", "type": "url_verification"}
    result = adapter.handle(payload, {})
    assert result.status == "ok"
    assert result.response == {"challenge": "abc123"}


def test_url_verification_rejects_bad_token():
    adapter = FeishuCallbackAdapter(_config())
    payload = {"challenge": "abc123", "token": "wrong-token", "type": "url_verification"}
    result = adapter.handle(payload, {})
    assert result.status == "rejected"


def test_signature_verify_ok_and_tamper_rejected():
    body = json.dumps({"approval_id": "appr-1", "action": "confirm"}).encode()
    hdrs = _headers("1000", "nonce1", body, "0123456789abcdef0123456789abcdef")
    assert verify_lark_signature(body, hdrs, "0123456789abcdef0123456789abcdef") is True

    tampered = json.dumps({"approval_id": "appr-1", "action": "reject"}).encode()
    assert verify_lark_signature(tampered, hdrs, "0123456789abcdef0123456789abcdef") is False


def test_signature_missing_headers_rejected():
    body = json.dumps({"approval_id": "appr-1", "action": "confirm"}).encode()
    assert verify_lark_signature(body, {}, "0123456789abcdef0123456789abcdef") is False


def test_handle_raw_requires_valid_signature():
    adapter = FeishuCallbackAdapter(_config())
    body = json.dumps({"approval_id": "appr-1", "action": "confirm"}).encode()
    # No signature headers -> must be rejected (fail-closed).
    result = adapter.handle_raw(body, {})
    assert result.status == "rejected"


def test_business_confirm_calls_existing_chain():
    calls: list[tuple] = []

    def _confirm(approval_id: str, actor: str | None = None):
        calls.append((approval_id, actor))
        return {"ok": True}

    adapter = FeishuCallbackAdapter(_config(), confirm_action=_confirm)
    body = json.dumps(
        {"approval_id": "appr-1", "action": "confirm", "actor": "user-1"}
    ).encode()
    result = adapter.handle_raw(body, _headers("1000", "n1", body, _config().encrypt_key))
    assert result.status == "ok"
    assert calls == [("appr-1", "user-1")]


def test_business_reject_calls_existing_chain():
    calls: list[tuple] = []

    def _reject(approval_id: str, actor: str | None = None, reason: str = "feishu"):
        calls.append((approval_id, actor, reason))
        return {"ok": True}

    adapter = FeishuCallbackAdapter(_config(), reject_action=_reject)
    body = json.dumps(
        {"approval_id": "appr-2", "action": "reject", "actor": "user-2"}
    ).encode()
    result = adapter.handle_raw(body, _headers("1000", "n1", body, _config().encrypt_key))
    assert result.status == "ok"
    assert calls == [("appr-2", "user-2", "feishu")]


def test_replay_event_processed_once():
    """Same event replayed N times -> confirm action invoked once."""
    calls: list[str] = []
    seen: set[str] = set()

    def _idempotency(event_key: str) -> bool:
        if event_key in seen:
            return False
        seen.add(event_key)
        return True

    def _confirm(approval_id: str, actor: str | None = None):
        calls.append(approval_id)
        return {"ok": True}

    adapter = FeishuCallbackAdapter(
        _config(),
        confirm_action=_confirm,
        idempotency_check=_idempotency,
    )
    payload = {"approval_id": "appr-3", "action": "confirm", "event_id": "evt-1"}
    body = json.dumps(payload).encode()
    for _ in range(3):
        result = adapter.handle_raw(body, _headers("1000", "n1", body, _config().encrypt_key))
        assert result.status in {"ok", "ignored"}
    assert calls == ["appr-3"]


def test_unknown_action_rejected():
    adapter = FeishuCallbackAdapter(_config(), confirm_action=lambda *a: None)
    body = json.dumps({"approval_id": "appr-1", "action": "flatten"}).encode()
    result = adapter.handle_raw(body, _headers("1000", "n1", body, _config().encrypt_key))
    assert result.status == "rejected"


def test_missing_fields_rejected():
    adapter = FeishuCallbackAdapter(_config(), confirm_action=lambda *a: None)
    body = json.dumps({"action": "confirm"}).encode()
    result = adapter.handle_raw(body, _headers("1000", "n1", body, _config().encrypt_key))
    assert result.status == "rejected"


def test_callback_not_configured_fails_closed():
    adapter = FeishuCallbackAdapter(
        FeishuCallbackConfig(verification_token="", encrypt_key="")
    )
    body = json.dumps({"approval_id": "appr-1", "action": "confirm"}).encode()
    result = adapter.handle_raw(body, {})
    assert result.status == "rejected"


def test_card_callback_value_extraction():
    """Feishu card button callback: action.value carries approval_id/action."""
    calls: list[tuple] = []

    def _confirm(approval_id: str, actor: str | None = None):
        calls.append((approval_id, actor))
        return {"ok": True}

    adapter = FeishuCallbackAdapter(_config(), confirm_action=_confirm)
    payload = {
        "action": {"value": {"approval_id": "appr-card", "action": "confirm"}},
        "operator": {"open_id": "ou_123"},
    }
    result = adapter.handle(payload, {})
    assert result.status == "ok"
    assert calls == [("appr-card", "ou_123")]


def test_notification_failure_is_logged(caplog):
    """R10: outbound notification failures must not be silent."""
    from sigforge.notifications.feishu import FeishuNotifier

    with caplog.at_level(logging.ERROR):
        notifier = FeishuNotifier(app_client=None)
        notifier._app = type(
            "Broken",
            (),
            {
                "configured": True,
                "send_text": lambda self, text: (_ for _ in ()).throw(RuntimeError("boom")),
            },
        )()
        notifier._url = ""
        result = notifier.send_text("hello")
    assert result.get("ok") is False
    assert any("feishu" in r.message.lower() or "boom" in r.message for r in caplog.records)


def _intent(intent_id: str) -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp04-route",
    )


def _route_client(tmp_path, *, with_execution: bool):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    qf_app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=with_execution,
        static_data=True,
        settings=SigForgeSettings(
            execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True)
        ),
    )
    return qf_app, TestClient(create_app(qf_app))


def _enable_callback_env(monkeypatch) -> None:
    monkeypatch.setenv("FEISHU_VERIFICATION_TOKEN", "test-verification-token")
    monkeypatch.setenv("FEISHU_ENCRYPT_KEY", ENCRYPT_KEY)


def _init_runtime_state(qf_app) -> None:
    """Simulate the WP-02 post-startup-recovery precondition: Truth verified
    and Safety NORMAL persisted, so the confirm path passes the real
    RiskGuard/SafetyGate instead of fail-closing on uninitialized state."""

    from types import SimpleNamespace

    from sigforge.layer5_execution.safety.state import SafetySnapshot, SafetyState
    from sigforge.layer5_execution.safety.store import save_safety_snapshot

    save_safety_snapshot(qf_app.repository, SafetySnapshot(state=SafetyState.NORMAL))
    qf_app.repository.save_execution_truth_state(
        SimpleNamespace(
            truth_verified=True,
            opens_blocked=False,
            recovery_state="none",
            reconciliation=SimpleNamespace(passed=True, sev1_count=0),
            recover_count=0,
            symbols_synced=(),
            error=None,
        )
    )


def test_http_url_verification_public_and_challenge(tmp_path, monkeypatch):
    """URL verification works without the SigForge API key (signature/token is auth)."""

    _enable_callback_env(monkeypatch)
    _qf, client = _route_client(tmp_path, with_execution=False)
    resp = client.post(
        "/feishu/callback",
        json={
            "type": "url_verification",
            "token": "test-verification-token",
            "challenge": "abc123",
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"challenge": "abc123"}


def test_http_invalid_signature_rejected(tmp_path, monkeypatch):
    _enable_callback_env(monkeypatch)
    _qf, client = _route_client(tmp_path, with_execution=False)
    resp = client.post(
        "/feishu/callback",
        json={"approval_id": "appr-x", "action": "confirm"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["reason"] == "invalid_signature"


def test_http_callback_not_configured_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("FEISHU_VERIFICATION_TOKEN", raising=False)
    monkeypatch.delenv("FEISHU_ENCRYPT_KEY", raising=False)
    _qf, client = _route_client(tmp_path, with_execution=False)
    resp = client.post(
        "/feishu/callback",
        json={"approval_id": "appr-x", "action": "confirm"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"
    assert resp.json()["reason"] == "callback_not_configured"


def test_http_confirm_via_callback_executes_once(tmp_path, monkeypatch):
    """Signed Feishu callback confirms a pending approval through the existing
    pipeline (RiskGuard -> Approval atomicity -> OMS); replay does not re-execute."""

    _enable_callback_env(monkeypatch)
    qf_app, client = _route_client(tmp_path, with_execution=True)
    _init_runtime_state(qf_app)
    proposal = qf_app.pipeline.propose(_intent("wp04-route-confirm"))
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    body = json.dumps(
        {
            "approval_id": approval_id,
            "action": "confirm",
            "actor": "ou_user_1",
            "event_id": "evt-route-confirm",
        }
    ).encode()
    headers = _headers("1000", "n1", body, ENCRYPT_KEY)

    first = client.post("/feishu/callback", content=body, headers=headers)
    assert first.status_code == 200
    assert first.json().get("success") is True

    second = client.post("/feishu/callback", content=body, headers=headers)
    assert second.status_code == 200
    assert second.json()["status"] == "ignored"

    buys = [
        o
        for o in qf_app.pipeline.exchange._orders.values()
        if o.get("side") == "buy"
    ]
    assert len(buys) == 1


def test_http_reject_via_callback_blocks_execution(tmp_path, monkeypatch):
    _enable_callback_env(monkeypatch)
    qf_app, client = _route_client(tmp_path, with_execution=True)
    _init_runtime_state(qf_app)
    proposal = qf_app.pipeline.propose(_intent("wp04-route-reject"))
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    body = json.dumps(
        {
            "approval_id": approval_id,
            "action": "reject",
            "actor": "ou_user_2",
            "event_id": "evt-route-reject",
        }
    ).encode()
    headers = _headers("1000", "n1", body, ENCRYPT_KEY)
    resp = client.post("/feishu/callback", content=body, headers=headers)
    assert resp.status_code == 200
    assert resp.json().get("ok") is True

    buys = [
        o
        for o in qf_app.pipeline.exchange._orders.values()
        if o.get("side") == "buy"
    ]
    assert len(buys) == 0
    assert qf_app.pipeline.approval_manager.store.get_pending(approval_id).status == "rejected"


def test_http_confirm_unknown_approval_returns_rejection(tmp_path, monkeypatch):
    """Unknown approval_id must surface as a structured rejection, not a 500
    retry storm for Feishu (the underlying chain still fails closed)."""

    _enable_callback_env(monkeypatch)
    qf_app, client = _route_client(tmp_path, with_execution=True)
    _init_runtime_state(qf_app)
    body = json.dumps(
        {
            "approval_id": "appr-does-not-exist",
            "action": "confirm",
            "event_id": "evt-route-unknown",
        }
    ).encode()
    headers = _headers("1000", "n1", body, ENCRYPT_KEY)
    resp = client.post("/feishu/callback", content=body, headers=headers)
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "rejected"
    assert "action_failed" in payload["reason"]
    assert qf_app.pipeline.exchange._orders == {}
