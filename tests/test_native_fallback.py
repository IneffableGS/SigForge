from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.freqtrade_worker import read_freqtrade_heartbeat, write_freqtrade_heartbeat
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import NativeFallbackSettings
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.fallback.controller import NativeFallbackController
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _settings(**overrides) -> NativeFallbackSettings:
    return NativeFallbackSettings(**overrides)


def _intent(intent_type=IntentType.OPEN_LONG):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={"a1": {"bias": "long"}},
        dissent=[],
        thesis_summary="fallback test",
    )


def _limits():
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def test_evaluate_heartbeat_timeout_triggers_fallback():
    ctrl = NativeFallbackController(_settings(heartbeat_timeout_sec=60))
    decision = ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0)
    assert decision.should_fallback is True
    assert "heartbeat_timeout" in decision.reason


def test_evaluate_recent_heartbeat_no_timeout():
    ctrl = NativeFallbackController(_settings(heartbeat_timeout_sec=60))
    ctrl.record_freqtrade_heartbeat()
    decision = ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0)
    assert decision.should_fallback is False


def test_allow_intent_close_only_when_fallback_active():
    ctrl = NativeFallbackController(_settings(allow_open=False))
    decision = ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0)
    assert decision.should_fallback is True
    assert ctrl.allow_intent("open_long", decision) is False
    assert ctrl.allow_intent("close", decision) is True
    assert ctrl.allow_intent("force_reduce", decision) is True


def test_failure_window_triggers_fallback():
    ctrl = NativeFallbackController(_settings(max_failures_15min=3))
    ctrl.record_freqtrade_heartbeat()
    ctrl.record_freqtrade_failure()
    ctrl.record_freqtrade_failure()
    assert (
        ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0).should_fallback is False
    )
    ctrl.record_freqtrade_failure()
    decision = ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0)
    assert decision.should_fallback is True
    assert "failure_window" in decision.reason


def test_pending_backlog_triggers_fallback():
    ctrl = NativeFallbackController(_settings(max_pending_age_sec=120))
    ctrl.record_freqtrade_heartbeat()
    decision = ctrl.evaluate(pending_count=6, oldest_pending_age_sec=130.0)
    assert decision.should_fallback is True
    assert "pending_backlog" in decision.reason


def test_write_and_read_freqtrade_heartbeat(tmp_path):
    write_freqtrade_heartbeat(tmp_path)
    payload = read_freqtrade_heartbeat(tmp_path)
    assert payload is not None
    assert "timestamp" in payload
    assert payload["pid"] > 0


def test_controller_syncs_heartbeat_file(tmp_path):
    write_freqtrade_heartbeat(tmp_path)
    ctrl = NativeFallbackController(_settings(heartbeat_timeout_sec=60))
    ctrl.sync_heartbeat_file(tmp_path / "freqtrade_heartbeat.json")
    decision = ctrl.evaluate(pending_count=0, oldest_pending_age_sec=0.0)
    assert decision.should_fallback is False


def test_pipeline_routes_close_via_native_on_fallback(tmp_path, monkeypatch):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "fb.db")
    bridge = SignalBridge(tmp_path / "s.db")
    fallback = NativeFallbackController(_settings(allow_open=False))
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        native_fallback=fallback,
        data_dir=tmp_path,
        policy_spine_v1=True,
    )
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )
    executed: list[str] = []

    def _capture_execute(intent, context, **kwargs):
        executed.append(intent.intent_type.value)
        from sigforge.contracts.execution import OrderResult

        return OrderResult(success=True, message="native ok", fill_price=Decimal("100"), amount=Decimal("0.01"))

    monkeypatch.setattr(pipe.oms, "execute_intent", _capture_execute)

    result = pipe.propose(_intent(IntentType.CLOSE), trace_id="tr-fb-close")

    assert result.auto_result is not None
    assert result.auto_result.success is True
    assert executed == ["close"]
    assert bridge.list_pending() == []


def test_pipeline_rejects_open_on_fallback(tmp_path, monkeypatch):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "fb2.db")
    bridge = SignalBridge(tmp_path / "s.db")
    fallback = NativeFallbackController(_settings(allow_open=False))
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        native_fallback=fallback,
        data_dir=tmp_path,
        policy_spine_v1=True,
    )
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )

    def _boom(*args, **kwargs):
        raise AssertionError("oms should not run for rejected open")

    monkeypatch.setattr(pipe.oms, "execute_intent", _boom)

    result = pipe.propose(_intent(IntentType.OPEN_LONG), trace_id="tr-fb-open")

    assert result.auto_result is not None
    assert result.auto_result.success is False
    assert "close-only" in result.auto_result.message
    assert bridge.list_pending() == []


def test_pipeline_logs_alert_on_fallback_activation(tmp_path, monkeypatch):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "fb3.db")
    bridge = SignalBridge(tmp_path / "s.db")
    fallback = NativeFallbackController(_settings(allow_open=False))
    audit_dir = tmp_path / "audit"
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=audit_dir,
        execution_backend="freqtrade",
        signal_bridge=bridge,
        native_fallback=fallback,
        data_dir=tmp_path,
        policy_spine_v1=True,
    )
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )
    monkeypatch.setattr(
        pipe.oms,
        "execute_intent",
        lambda intent, context, **kwargs: __import__(
            "sigforge.contracts.execution", fromlist=["OrderResult"]
        ).OrderResult(success=True, message="native ok"),
    )

    pipe.propose(_intent(IntentType.CLOSE), trace_id="tr-alert")

    audit_files = list(audit_dir.glob("audit-*.jsonl"))
    assert audit_files
    lines = audit_files[0].read_text(encoding="utf-8").strip().splitlines()
    alert_lines = [json.loads(line) for line in lines if '"alert"' in line]
    assert alert_lines
    assert alert_lines[0]["alert_type"] == "native_fallback_active"
    assert alert_lines[0]["execution_engine"] == "native_fallback"
