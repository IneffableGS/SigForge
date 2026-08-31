"""Live/testnet confirm path binds ExecutionQuote when execution_quote_v0 ON."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.exchange.execution_quotes import fetch_execution_quote
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-live-quote-1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            risk_budget_pct=Decimal("0.0015"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=1,
    )


def _trading_context(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("50000")
        ),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.1,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.05,
        max_open_positions=3,
        approval_timeout_sec=3600,
        price_drift_pct=0.01,
        max_leverage=5,
    )


def _pipeline(
    tmp_path: Path,
    *,
    execution_quote_v0: bool = True,
    trading_context: TradingContext | None = None,
    max_age_ms: int = 5000,
) -> tuple[ExecutionPipeline, FakeExchange]:
    from tests.conftest import seed_execution_truth_ok, seed_safety_normal

    ex = FakeExchange(
        balance=Decimal("300"),
        prices={"BTC/USDT": Decimal("100")},
    )
    repo = Repository(tmp_path / "qf.db")
    # Testnet is a hard Safety Gate mode — persist Truth + Safety NORMAL so the
    # open-permission gate allows the exercise (test focus is quote binding).
    seed_execution_truth_ok(repo)
    seed_safety_normal(repo)
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        risk_guard_v0=True,
        policy_spine_v1=True,
        kill_switch_v0=True,
        execution_quote_v0=execution_quote_v0,
        execution_quote_max_age_ms=max_age_ms,
        trading_context=trading_context or _trading_context(),
        mode="testnet",
        auto_close_reduce=True,
    )
    return pipe, ex


def test_wrong_venue_quote_hard_rejects_open_when_flag_on() -> None:
    guard = RiskGuard(
        RiskEngine(_limits()),
        kill_switch_v0=False,
        execution_quote_v0=True,
    )
    quote = ExecutionQuote(
        quote_id="q-wrong-venue",
        symbol="BTC/USDT",
        venue="fake",
        price=Decimal("100"),
        ts=datetime.now(timezone.utc),
        source="test",
        stale=False,
    )
    result = guard.post(
        _intent(),
        RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100")),
        confirm_price=Decimal("100"),
        trading_context=_trading_context(venue="binance_testnet"),
        execution_quote=quote,
    )
    assert result.passed is False
    assert any("VENUE" in r.upper() for r in result.reasons)


def test_confirm_binds_fresh_quote_when_flag_on(tmp_path: Path) -> None:
    pipe, _ex = _pipeline(tmp_path, execution_quote_v0=True)
    assert pipe.execution_quote is None

    proposal = pipe.propose(_intent())
    assert proposal.approval is not None
    order = pipe.confirm_and_execute(proposal.approval.approval_id)

    assert order.success is True
    assert pipe.execution_quote is not None
    assert pipe.execution_quote.venue == "binance_testnet"
    assert pipe.execution_quote.stale is False
    assert pipe.execution_quote.quote_id
    assert pipe._last_sizing is not None
    assert pipe._last_sizing.quote_id == pipe.execution_quote.quote_id


def test_confirm_rejects_stale_quote_when_flag_on(
    tmp_path: Path, monkeypatch
) -> None:
    pipe, _ex = _pipeline(tmp_path, execution_quote_v0=True, max_age_ms=5000)

    stale = ExecutionQuote(
        quote_id="q-stale-bound",
        symbol="BTC/USDT",
        venue="binance_testnet",
        price=Decimal("100"),
        ts=datetime.now(timezone.utc) - timedelta(seconds=30),
        source="test",
        stale=True,
    )

    def _stale_fetch(*_a, **_kw):
        return stale

    monkeypatch.setattr(
        "sigforge.layer5_execution.pipeline.fetch_execution_quote",
        _stale_fetch,
    )

    proposal = pipe.propose(_intent())
    assert proposal.approval is not None
    order = pipe.confirm_and_execute(proposal.approval.approval_id)

    assert order.success is False
    assert "STALE" in (order.message or "").upper()


def test_confirm_skips_quote_bind_when_flag_off(tmp_path: Path) -> None:
    pipe, _ex = _pipeline(tmp_path, execution_quote_v0=False)
    proposal = pipe.propose(_intent())
    assert proposal.approval is not None
    order = pipe.confirm_and_execute(proposal.approval.approval_id)

    assert order.success is True
    assert pipe.execution_quote is None


def test_fetch_execution_quote_respects_max_age_for_bind() -> None:
    """Sanity: fetch path used by pipeline applies max_age_ms staleness."""
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    old_ts = datetime.now(timezone.utc) - timedelta(seconds=10)
    quote = fetch_execution_quote(
        ex,
        symbol="BTC/USDT",
        venue="binance_testnet",
        max_age_ms=5000,
        ticker_ts=old_ts,
    )
    assert quote.stale is True
    assert quote.venue == "binance_testnet"
