"""WP-01: Intent Submission Ledger integration through the ExecutionPipeline.

Safety properties:
    same intent 鈫?at most one submission to the exchange adapter
    exchange timeout 鈫?UNKNOWN 鈫?no blind retry
    concurrent confirmations 鈫?at most one execution (ledger is the backstop)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.submission.ledger import (
    IntentSubmissionLedger,
    SubmissionState,
)
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.integration.spine_fixtures import make_limits


def _intent(intent_id: str, symbol: str = "BTC/USDT") -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _pipeline(tmp_path, *, ledger_on: bool = True) -> tuple[ExecutionPipeline, FakeExchange]:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "wp01.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
        mode="paper",
        trading_context=make_paper_trading_context(),
        submission_ledger_v0=ledger_on,
    )
    return pipe, ex


def _entry_calls(ex: FakeExchange) -> list[dict]:
    """Count entry-order submissions (excludes SL/TP protection orders)."""
    return [o for o in ex._orders.values() if o.get("side") == "buy"]


def test_same_intent_submitted_twice_only_one_exchange_call(tmp_path):
    """Test A (integration): second submission is rejected before OMS."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-wp01-a")
    ctx = pipe._context(intent)

    first = pipe._route_execution(intent, ctx, trace_id="t-a")
    assert first.success is True
    assert len(_entry_calls(ex)) == 1

    second = pipe._route_execution(intent, ctx, trace_id="t-a")
    assert second.success is False
    assert "[SINGLE_FLIGHT]" in second.message
    assert len(_entry_calls(ex)) == 1


def test_concurrent_claims_only_one_wins(tmp_path):
    """Test B: two independent ledger instances claim concurrently 鈫?one winner."""
    db = tmp_path / "ledger.db"
    intent = _intent("sig-wp01-b")

    def _claim() -> bool:
        return IntentSubmissionLedger(db).claim(intent)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _claim(), range(2)))
    assert sum(results) == 1


def test_exchange_timeout_marks_unknown_and_blocks_retry(tmp_path, monkeypatch):
    """Test D (integration): OMS raise 鈫?ledger UNKNOWN 鈫?retry refused."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-wp01-d")

    def _boom(*args, **kwargs):
        raise TimeoutError("exchange timeout")

    monkeypatch.setattr(ex, "create_entry_order", _boom)
    ctx = pipe._context(intent)
    result = pipe._route_execution(intent, ctx, trace_id="t-d")
    assert result.success is False

    entry = pipe.submission_ledger.get(intent.intent_id)
    assert entry is not None
    assert entry.state == SubmissionState.UNKNOWN

    # A later attempt (e.g. user retry before reconciliation) must be refused.
    monkeypatch.undo()
    retry = pipe._route_execution(intent, ctx, trace_id="t-d2")
    assert retry.success is False
    assert "[SINGLE_FLIGHT]" in retry.message


def test_unknown_reconciled_not_executed_allows_retry(tmp_path, monkeypatch):
    """Test E (integration): reconciliation no-exec 鈫?retry executes once."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-wp01-e")

    def _boom(*args, **kwargs):
        raise TimeoutError("exchange timeout")

    monkeypatch.setattr(ex, "create_entry_order", _boom)
    ctx = pipe._context(intent)
    result = pipe._route_execution(intent, ctx, trace_id="t-e")
    assert result.success is False

    # Reconciliation (venue query) says the order never reached the exchange.
    pipe.submission_ledger.resolve_unknown(intent.intent_id, executed=False)
    monkeypatch.undo()

    retry = pipe._route_execution(intent, ctx, trace_id="t-e2")
    assert retry.success is True
    assert len(_entry_calls(ex)) == 1


def test_unknown_reconciled_executed_forbids_retry(tmp_path, monkeypatch):
    """Test F (integration): reconciliation executed 鈫?retry forbidden."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-wp01-f")

    def _boom(*args, **kwargs):
        raise TimeoutError("exchange timeout")

    monkeypatch.setattr(ex, "create_entry_order", _boom)
    ctx = pipe._context(intent)
    result = pipe._route_execution(intent, ctx, trace_id="t-f")
    assert result.success is False

    pipe.submission_ledger.resolve_unknown(
        intent.intent_id, executed=True, exchange_order_id="ex-f"
    )
    monkeypatch.undo()

    retry = pipe._route_execution(intent, ctx, trace_id="t-f2")
    assert retry.success is False
    assert "[SINGLE_FLIGHT]" in retry.message


def test_different_intents_both_execute(tmp_path):
    """Test G (integration): independent intents are not blocked."""
    pipe, ex = _pipeline(tmp_path)
    ctx = pipe._context(_intent("sig-wp01-g1"))
    assert pipe._route_execution(_intent("sig-wp01-g1"), ctx).success is True
    assert pipe._route_execution(_intent("sig-wp01-g2"), ctx).success is True
    assert len(_entry_calls(ex)) == 2


def test_ledger_off_preserves_legacy_behavior(tmp_path):
    """When submission_ledger_v0 is off, duplicate route calls are not blocked."""
    pipe, ex = _pipeline(tmp_path, ledger_on=False)
    intent = _intent("sig-wp01-off")
    ctx = pipe._context(intent)
    assert pipe._route_execution(intent, ctx).success is True
    assert pipe._route_execution(intent, ctx).success is True
    assert len(_entry_calls(ex)) == 2
    assert pipe.submission_ledger is None


def test_default_profile_rejects_live():
    """Test H: default (analysis) profile must reject live execution."""
    from sigforge.application.factory import build_live_app

    with pytest.raises(ValueError, match="LIVE BLOCKED"):
        build_live_app(
            config_dir="config",
            data_dir="data/test_wp01_live_block",
            env=None,
        )


def test_soak_profile_allows_live_build_configuration():
    """The dedicated trading profile is explicitly role=trading."""
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings("config/soak_testnet")
    assert settings.profile_role == "trading"
