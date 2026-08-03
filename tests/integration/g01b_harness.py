"""G01-B v0 integration harness (WP-G01-B-0).

Assembles real Application → Bus → EventStore → LedgerProjector → Handler.
Intent must be published via AnalyzeService (not bus forge, not Ledger glue).

Paper/Test only — NOT G01-B Golden gate, NOT live trading readiness.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
from sigforge.application.factory import AnalyzeService, SigForgeApp, build_paper_app
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.persistence.event_store import EventQuery
from tests.integration.flags import ACCEPTANCE_NOT_LIVE_READY, PAPER_SPINE_ON
from tests.integration.spine_fixtures import make_intent, new_correlation_id


@dataclass(frozen=True, slots=True)
class G01BHarness:
    """Handles for G01-B-0 path exercises (not the Golden assertion suite)."""

    app: SigForgeApp
    analyze: AnalyzeService
    correlation_id: str
    disclaimer: str = ACCEPTANCE_NOT_LIVE_READY


def align_correlation(intent: TradeIntent, correlation_id: str) -> TradeIntent:
    """Force intent.correlation_id == Event.trace_id key used by ensure/Ledger."""
    return intent.model_copy(update={"correlation_id": correlation_id})


def build_g01b_harness(
    tmp_path: Path,
    *,
    correlation_id: str | None = None,
    balance_usdt: Decimal = Decimal("10000"),
    price: Decimal = Decimal("160"),
) -> G01BHarness:
    """Build paper SigForgeApp with Acceptance Profile A (incl. pew_v1 + projector)."""
    corr = correlation_id or new_correlation_id(prefix="g01b0")
    settings = PAPER_SPINE_ON.to_settings()
    assert settings.event.production_event_wiring_v1 is True
    assert settings.event.ledger_projector_v1 is True
    # Safety Gate treats pipeline without a bound TradingContext as a hard mode.
    # Paper acceptance harness must mirror production paper binding (paper soft gate).
    settings = settings.model_copy(
        update={
            "execution": settings.execution.model_copy(
                update={"mode_runtime_v0": True}
            )
        }
    )

    data_dir = tmp_path / "g01b0_data"
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        balance_usdt=balance_usdt,
        prices={"BTC/USDT": price},
        settings=settings,
    )
    if app.intent_handler is None or app.pipeline is None:
        raise RuntimeError("G01-B harness requires intent_handler + pipeline")
    if app.decision_ledger is None:
        raise RuntimeError("G01-B harness requires decision_ledger")

    return G01BHarness(
        app=app,
        analyze=AnalyzeService(app),
        correlation_id=corr,
    )


async def publish_intent_via_analyze(
    harness: G01BHarness,
    intent: TradeIntent | None = None,
) -> TradeIntent:
    """Publish TRADE_INTENT only through AnalyzeService Intent surface.

    Side effect: ExecutionIntentHandler.propose runs on Bus delivery.
    """
    corr = harness.correlation_id
    intent = align_correlation(intent or make_intent(correlation_id=corr), corr)
    if intent.correlation_id != corr:
        raise AssertionError(
            f"correlation misaligned: intent={intent.correlation_id!r} corr={corr!r}"
        )

    block_key, block_reason = await harness.analyze._publish_trade_intent(corr, intent)
    if block_key:
        raise RuntimeError(f"AnalyzeService Intent publish blocked: {block_key}={block_reason}")

    return intent


async def confirm_via_application(
    harness: G01BHarness,
    approval_id: str,
) -> OrderResult:
    """Confirm through Application confirm_and_ensure_outcome (pew_v1 Outcome path)."""
    return await confirm_and_ensure_outcome(
        harness.app,
        approval_id,
        trace_id=harness.correlation_id,
    )


async def store_events(
    harness: G01BHarness,
    *,
    event_types: tuple[str, ...],
) -> list[Any]:
    return await harness.app.event_store.read(
        EventQuery(
            correlation_id=harness.correlation_id,
            event_types=event_types,
        )
    )


def ledger_stages(harness: G01BHarness) -> list[str]:
    chain = harness.app.decision_ledger.get_chain(harness.correlation_id)
    return [row["stage"] for row in chain]


__all__ = [
    "G01BHarness",
    "align_correlation",
    "build_g01b_harness",
    "confirm_via_application",
    "ledger_stages",
    "publish_intent_via_analyze",
    "store_events",
]
