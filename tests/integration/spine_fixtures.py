"""Thin spine fixtures for M1–M5 integration tests (WP-IT.0).

Reuse shapes from M3 policy_sequence tests without changing production code.
Golden Chain assertions belong in later WPs — this module only builds handles.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository

from tests.conftest import make_paper_trading_context
from tests.integration.flags import (
    FLAGS_OFF,
    PAPER_SPINE_ON,
    ExecutionFlagProfile,
    IntegrationFlagProfile,
)


def new_correlation_id(*, prefix: str = "it") -> str:
    """Stable-enough id for Paper acceptance chains (fixture Intent, not Agent)."""
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


def make_limits(**overrides: Any) -> RiskLimits:
    base = dict(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    base.update(overrides)
    return RiskLimits(**base)


def make_intent(
    *,
    correlation_id: str | None = None,
    intent_id: str | None = None,
    size_pct: str = "0.05",
    intent_type: IntentType = IntentType.OPEN_LONG,
    symbol: str = "BTC/USDT",
) -> TradeIntent:
    """Construct a TradeIntent for integration tests — no Agent Runtime required."""
    corr = correlation_id or new_correlation_id()
    return TradeIntent(
        intent_id=intent_id or f"intent-{corr}",
        symbol=symbol,
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal(size_pct),
            risk_budget_pct=Decimal("0.02"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="integration-fixture",
        correlation_id=corr,
    )


def make_pipeline(
    tmp_path: Path,
    *,
    profile: IntegrationFlagProfile | ExecutionFlagProfile | None = None,
    balance: Decimal = Decimal("300"),
    prices: dict[str, Decimal] | None = None,
    ledger: DecisionLedger | None = None,
    with_ledger_projector: bool = False,
) -> tuple[ExecutionPipeline, FakeExchange, Repository]:
    """Paper ExecutionPipeline from an acceptance flag profile (constructor kwargs)."""
    if profile is None:
        exec_flags = PAPER_SPINE_ON.execution
    elif isinstance(profile, IntegrationFlagProfile):
        exec_flags = profile.execution
    else:
        exec_flags = profile

    projector = None
    if with_ledger_projector:
        ledger = ledger or make_ledger(tmp_path)
        projector = DecisionLedgerProjector(ledger)

    ex = FakeExchange(
        balance=balance,
        prices=prices or {"BTC/USDT": Decimal("100")},
    )
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        ledger_projector=projector,
        trading_context=make_paper_trading_context(),
        **exec_flags.as_pipeline_kwargs(),
    )
    return pipe, ex, repo


def make_ledger(tmp_path: Path, *, name: str = "decision_ledger.db") -> DecisionLedger:
    """Empty Decision Ledger handle for later WP assertions (append-only facts)."""
    return DecisionLedger(tmp_path / name)


def make_event_store(tmp_path: Path, *, name: str = "event_store.db") -> SQLiteEventStore:
    """Empty EventStore handle for Replay / projector glue in later WPs."""
    return SQLiteEventStore(tmp_path / name)


def assert_event_subsequence(events: list[str], expected: list[str]) -> None:
    """Assert expected event type names appear in order (extras allowed)."""
    idx = 0
    for item in expected:
        try:
            pos = events.index(item, idx)
        except ValueError as exc:
            raise AssertionError(f"missing {item!r} after index {idx} in {events}") from exc
        idx = pos + 1


__all__ = [
    "FLAGS_OFF",
    "PAPER_SPINE_ON",
    "assert_event_subsequence",
    "make_event_store",
    "make_intent",
    "make_ledger",
    "make_limits",
    "make_pipeline",
    "new_correlation_id",
]
