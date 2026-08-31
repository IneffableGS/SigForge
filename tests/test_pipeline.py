from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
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


@pytest.fixture()
def pipeline(tmp_path):
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    return (
        ExecutionPipeline(
            ex,
            repo,
            _limits(),
            audit_dir=tmp_path / "audit",
            risk_guard_v0=True,
            policy_spine_v1=True,
            trading_context=make_paper_trading_context(),
        ),
        ex,
        repo,
    )


def test_propose_open_long_creates_pending(pipeline):
    pipe, ex, repo = pipeline
    result = pipe.propose(_intent())
    assert result.approval is not None
    assert result.risk_passed is True


def test_confirm_executes_and_opens_position(pipeline):
    pipe, ex, repo = pipeline
    result = pipe.propose(_intent())
    order = pipe.confirm_and_execute(result.approval.approval_id)
    assert order.success is True
    assert repo.count_open_positions() == 1


def test_risk_rejection_no_pending(pipeline):
    pipe, ex, repo = pipeline
    pipe.store.daily_pnl_pct = Decimal("-0.05")
    result = pipe.propose(_intent())
    assert result.risk_passed is False
    assert result.approval is None
