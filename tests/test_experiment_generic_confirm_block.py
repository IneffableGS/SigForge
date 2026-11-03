"""Experiment 0 minimum live fix — the generic confirm entry is not a bypass.

``sf trade-confirm --live`` must never be able to confirm an EXPERIMENTAL
PendingApproval: that would execute an Experiment 0 round trip without the
experiment's own consent + live preflight + admission/guard chain.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.confirm_outcome import (
    EXPERIMENTAL_CONFIRM_REFUSED,
    confirm_and_ensure_outcome,
)
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthorityError,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource


def _experimental_intent() -> TradeIntent:
    now = datetime.now(timezone.utc)
    return TradeIntent(
        intent_id="experiment0-exit-exp-0",
        symbol="SOLUSDT",
        intent_type=IntentType.CLOSE,
        intent_source=IntentSource.EXPERIMENTAL,
        confidence=1.0,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.005"), take_profit_pct=Decimal("0.01")),
        valid_until=now + timedelta(seconds=1800),
        agent_votes={},
        dissent=[],
        thesis_summary="experiment exit",
        leverage=5,
        strategy_source={"experiment_id": "exp-0"},
    )


class _ExplodingPipeline:
    """Any execution attempt fails the test."""

    def __init__(self, intent: TradeIntent | None) -> None:
        approval = SimpleNamespace(intent=intent) if intent is not None else None
        store = SimpleNamespace(get_pending=lambda approval_id: approval)
        self.approval_manager = SimpleNamespace(store=store)

    def confirm_and_execute(self, *args, **kwargs):  # pragma: no cover - guard test
        raise AssertionError("confirm_and_execute must not be reached")


@pytest.mark.asyncio
async def test_generic_confirm_refuses_experimental_intent() -> None:
    app = SimpleNamespace(
        pipeline=_ExplodingPipeline(_experimental_intent()),
        settings=None,
    )
    order = await confirm_and_ensure_outcome(app, "appr-experiment")
    assert order.success is False
    assert order.message == EXPERIMENTAL_CONFIRM_REFUSED


@pytest.mark.asyncio
async def test_generic_confirm_still_proceeds_for_non_experimental_intent() -> None:
    """The EXPERIMENTAL refusal is scoped: a non-EXPERIMENTAL approval still
    reaches the pipeline through the normal confirm authority."""
    intent = _experimental_intent().model_copy(
        update={"intent_id": "human-close-0", "intent_source": IntentSource.HUMAN}
    )
    pipeline = _ExplodingPipeline(intent)
    app = SimpleNamespace(pipeline=pipeline, settings=None)
    with pytest.raises(AssertionError, match="must not be reached"):
        await confirm_and_ensure_outcome(app, "appr-human")


@pytest.mark.asyncio
async def test_generic_confirm_fails_closed_when_no_intent_is_resolvable() -> None:
    """An unknown approval (no resolvable pending intent) is not refused as
    EXPERIMENTAL, but the execution authority fails closed before the pipeline."""
    pipeline = _ExplodingPipeline(None)
    app = SimpleNamespace(pipeline=pipeline, settings=None)
    with pytest.raises(ProductionExecutionAuthorityError):
        await confirm_and_ensure_outcome(app, "appr-unknown")
