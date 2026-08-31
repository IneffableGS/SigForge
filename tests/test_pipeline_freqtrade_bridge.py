from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.application.factory import _build_execution_pipeline
from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.repository import Repository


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
        thesis_summary="bridge test",
    )


def _freqtrade_pipeline(tmp_path):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    bridge = SignalBridge(tmp_path / "s.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        policy_spine_v1=True,
    )
    return pipe, ex, repo, bridge


def _paper_pipeline(tmp_path):
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "paper.db")
    bridge = SignalBridge(tmp_path / "paper_signals.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="paper",
        signal_bridge=bridge,
        policy_spine_v1=True,
        trading_context=make_paper_trading_context(),
    )
    return pipe, ex, repo, bridge


def test_pipeline_freqtrade_queues_bridge_without_oms_execute(tmp_path, monkeypatch):
    pipe, _ex, _repo, bridge = _freqtrade_pipeline(tmp_path)

    def _boom(*args, **kwargs):
        raise AssertionError("oms.execute_intent should not be called")

    monkeypatch.setattr(pipe.oms, "execute_intent", _boom)
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )

    result = pipe.propose(_intent(), trace_id="tr-bridge-1")

    assert result.risk_passed is True
    assert result.approval is None
    assert result.auto_result is not None
    assert result.auto_result.success is True
    assert "queued for freqtrade" in result.auto_result.message
    pending = bridge.list_pending()
    assert len(pending) == 1
    assert pending[0]["intent_type"] == "open_long"
    assert pending[0]["side"] == "long"
    assert pending[0]["trace_id"] == "tr-bridge-1"
    assert pending[0]["engine_target"] == "freqtrade"
    assert pending[0]["size_pct_equity"] == pytest.approx(0.05)
    assert pending[0]["metadata"]["thesis_summary"] == "bridge test"


def test_pipeline_freqtrade_confirm_queues_bridge(tmp_path, monkeypatch):
    pipe, _ex, _repo, bridge = _freqtrade_pipeline(tmp_path)

    def _boom(*args, **kwargs):
        raise AssertionError("oms.execute_intent should not be called")

    monkeypatch.setattr(pipe.oms, "execute_intent", _boom)

    proposal = pipe.propose(_intent())
    assert proposal.approval is not None
    assert bridge.list_pending() == []

    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="tr-confirm")

    assert order.success is True
    assert "queued for freqtrade" in order.message
    pending = bridge.list_pending()
    assert len(pending) == 1
    assert pending[0]["trace_id"] == "tr-confirm"
    assert pending[0]["intent_type"] == "open_long"


def test_pipeline_paper_records_bridge_fill_after_oms_execute(tmp_path, monkeypatch):
    pipe, _ex, repo, bridge = _paper_pipeline(tmp_path)
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )
    monkeypatch.setattr(
        "sigforge.layer5_execution.oms.requires_approval",
        lambda _intent_type, **kwargs: False,
    )

    result = pipe.propose(_intent(), trace_id="tr-paper-1")

    assert result.auto_result is not None
    assert result.auto_result.success is True
    intents = bridge.list_pending(engine_target=EngineTarget.PAPER)
    assert intents == []
    intent = bridge.get_intent(1)
    assert intent is not None
    assert intent["trace_id"] == "tr-paper-1"
    assert intent["intent_type"] == "open_long"
    assert intent["engine_target"] == EngineTarget.PAPER
    assert intent["status"] == "consumed"
    assert intent["metadata"]["signal_price"] == pytest.approx(100.0)
    assert intent["metadata"]["expected_price"] == pytest.approx(100.0)
    fills = bridge.list_fills(trace_id="tr-paper-1")
    assert len(fills) == 1
    assert fills[0]["signal_intent_id"] == intent["id"]
    assert fills[0]["engine"] == FillEngine.PAPER
    assert fills[0]["fill_price"] == pytest.approx(100.0)
    assert fills[0]["amount"] == pytest.approx(0.15)
    assert repo.list_fills()[0]["trace_id"] == "tr-paper-1"


def test_pipeline_paper_auto_ingests_bridge_fill_when_ledger_attached(tmp_path, monkeypatch):
    pipe, _ex, _repo, bridge = _paper_pipeline(tmp_path)
    ledger = EvaluationLedger(tmp_path / "ledger.db")
    pipe.evaluation_ledger = ledger
    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.requires_approval",
        lambda _intent_type, **kwargs: False,
    )
    monkeypatch.setattr(
        "sigforge.layer5_execution.oms.requires_approval",
        lambda _intent_type, **kwargs: False,
    )

    result = pipe.propose(_intent(), trace_id="tr-paper-ledger")

    assert result.auto_result is not None
    assert result.auto_result.success is True
    assert bridge.list_fills(uningested=True) == []
    kinds = [row["kind"] for row in ledger.by_trace("tr-paper-ledger")]
    assert "paper_alpha" in kinds
    assert "execution_gap" in kinds


def test_build_execution_pipeline_attaches_bridge_for_paper_backend(tmp_path):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "factory_paper.db")

    pipe = _build_execution_pipeline(
        ex,
        repo,
        _limits(),
        SigForgeSettings(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
    )

    assert pipe.execution_backend == "paper"
    assert pipe.signal_bridge is not None
    assert pipe.signal_bridge.list_pending(engine_target=EngineTarget.PAPER) == []
