from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.adapters.policy_partial import build_policy_partial
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.order_command_factory import from_intent_and_partial
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits():
    return RiskLimits(
        max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03,
        max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005,
        max_leverage=3, liquidation_buffer_pct=0.2,
    )


def _intent(intent_type=IntentType.OPEN_LONG):
    return TradeIntent(
        intent_id="i1", symbol="BTC/USDT", intent_type=intent_type, confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={}, dissent=[], thesis_summary="t",
    )


def _pipeline(tmp_path, *, use_order_command: bool = False, live_trading: bool = False):
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        risk_guard_v0=True,
        policy_spine_v1=True,
        use_order_command=use_order_command,
        live_trading=live_trading,
        trading_context=make_paper_trading_context(),
    )
    return pipe, ex, repo


def test_spine_executes_via_command_regardless_of_flag(tmp_path, monkeypatch):
    """U2-R: use_order_command no longer routes; spine is the sole path."""
    pipe, ex, repo = _pipeline(tmp_path, use_order_command=False)

    calls: list[str] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms,
        "execute_command",
        lambda *a, **kw: (calls.append("execute_command"), original(*a, **kw))[1],
    )

    result = pipe.propose(_intent())
    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is True
    assert calls == ["execute_command"]
    assert repo.count_open_positions() == 1


def test_order_command_requires_real_risk_pass(tmp_path):
    pipe, ex, repo = _pipeline(tmp_path, use_order_command=True)

    result = pipe.propose(_intent())
    assert result.approval is not None

    # Risk state deteriorates after approval was created but before confirmation.
    pipe.store.daily_pnl_pct = Decimal("-0.05")

    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is False
    assert repo.count_open_positions() == 0


def test_order_command_has_requested_and_authorized_size():
    intent = _intent()
    risk = RiskCheckResult(passed=True, phase="pre")
    partial = build_policy_partial(intent.intent_id, risk, "confirmed")

    command = from_intent_and_partial(
        intent, partial, equity=Decimal("300"), price=Decimal("100")
    )

    assert command is not None
    assert command.requested_size_pct == intent.entry.size_pct_equity
    assert command.authorized_size_pct is not None or command.authorized_quantity is not None
    assert command.policy_verdict_ref == partial.partial_id


def test_order_command_factory_returns_none_when_partial_not_allowed():
    intent = _intent()
    risk = RiskCheckResult(passed=False, reasons=["blocked"], phase="pre")
    partial = build_policy_partial(intent.intent_id, risk, "confirmed")

    command = from_intent_and_partial(
        intent, partial, equity=Decimal("300"), price=Decimal("100")
    )

    assert command is None


def test_spine_path_succeeds_when_flag_true_and_risk_passes(tmp_path):
    pipe, ex, repo = _pipeline(tmp_path, use_order_command=True)

    result = pipe.propose(_intent())
    assert result.approval is not None

    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is True
    assert repo.count_open_positions() == 1


def test_live_trading_keeps_deprecated_flag_property_force_off(tmp_path):
    pipe, ex, repo = _pipeline(tmp_path, use_order_command=True, live_trading=True)

    assert pipe.use_order_command is False
