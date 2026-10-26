from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import inspect
from types import SimpleNamespace

import pytest

from sigforge.application.production_canonical_gate import (
    ProductionCanonicalGateError,
    ProductionCanonicalTradeIntentGate,
)
from sigforge.application.factory import (
    AnalyzeService,
    _legacy_publish_allowed,
    build_live_app,
    build_testnet_app,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance


def _canonical_intent() -> TradeIntent:
    intent = TradeIntent(
        intent_id="pending",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.STRATEGY_DECISION,
        correlation_id="trace-c07",
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        valid_until=datetime(2026, 9, 22, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="canonical c07 test intent",
        decision_provenance=DecisionProvenance(
            version="2",
            strategy_decision_id="a" * 64,
            strategy_decision_fingerprint="b" * 64,
            authority_id="authority-1",
            candidate_id="candidate-1",
            certification_decision_ref="cert-1",
            certification_decision_fingerprint="c" * 64,
            strategy_identity="strategy.identity",
            strategy_version="v1",
        ),
        # Production authorization: a production TradeIntent must carry its ProductionExecutionAuthorization.
        authorization_id="d" * 64,
    )
    return intent.model_copy(update={"intent_id": intent.computed_intent_id})


class _Resolver:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[TradeIntent] = []

    def resolve(self, intent: TradeIntent) -> object:
        self.calls.append(intent)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(ok=True)


class _Bus:
    def __init__(self) -> None:
        self.events: list[object] = []

    async def publish(self, event: object) -> None:
        self.events.append(event)


def test_accepts_c06_intent_when_reverse_resolver_succeeds() -> None:
    intent = _canonical_intent()
    resolver = _Resolver()

    ProductionCanonicalTradeIntentGate(resolver).validate(intent)

    assert resolver.calls == [intent]


@pytest.mark.parametrize(
    "update",
    [
        {"intent_source": IntentSource.AI},
        {"decision_provenance": None},
        {"intent_id": "tampered"},
    ],
)
def test_rejects_non_canonical_or_tampered_intent(update: dict) -> None:
    intent = _canonical_intent().model_copy(update=update)

    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(_Resolver()).validate(intent)


def test_rejects_missing_resolver() -> None:
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(None).validate(_canonical_intent())


def test_rejects_reverse_resolution_failure() -> None:
    resolver = _Resolver(error=RuntimeError("foundation mismatch"))

    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(resolver).validate(_canonical_intent())


@pytest.mark.parametrize(
    ("mode", "handler_present", "expected"),
    [
        ("paper", False, True),
        ("dry_run", False, True),
        ("live", False, False),
        ("testnet", False, False),
        ("live", True, False),
    ],
)
def test_legacy_direct_publish_is_not_allowed_in_execution_modes(
    mode: str,
    handler_present: bool,
    expected: bool,
) -> None:
    assert _legacy_publish_allowed(mode, handler_present) is expected


def test_execution_factories_expose_explicit_c06_gate_injection() -> None:
    assert "production_canonical_gate" in inspect.signature(
        build_live_app
    ).parameters
    assert "production_canonical_gate" in inspect.signature(
        build_testnet_app
    ).parameters


@pytest.mark.asyncio
async def test_live_publication_rejects_non_canonical_intent(monkeypatch) -> None:
    from sigforge.application import cross_state_invariant

    monkeypatch.setattr(
        cross_state_invariant,
        "snapshot_from_app",
        lambda app: SimpleNamespace(),
    )
    monkeypatch.setattr(
        cross_state_invariant,
        "evaluate_cross_state_invariants",
        lambda snapshot: SimpleNamespace(ok=True, reasons=()),
    )
    bus = _Bus()
    app = SimpleNamespace(
        bus=bus,
        mode="live",
        settings=None,
        pipeline=None,
        evaluation_ledger=None,
        production_canonical_gate=ProductionCanonicalTradeIntentGate(_Resolver()),
    )
    intent = _canonical_intent().model_copy(
        update={"intent_source": IntentSource.AI}
    )

    result = await AnalyzeService(app)._publish_trade_intent("trace-live", intent)

    assert result[0] == "canonical_provenance_block"
    assert bus.events == []


@pytest.mark.asyncio
async def test_live_publication_accepts_reverse_resolvable_c06_intent(monkeypatch) -> None:
    from sigforge.application import cross_state_invariant

    monkeypatch.setattr(
        cross_state_invariant,
        "snapshot_from_app",
        lambda app: SimpleNamespace(),
    )
    monkeypatch.setattr(
        cross_state_invariant,
        "evaluate_cross_state_invariants",
        lambda snapshot: SimpleNamespace(ok=True, reasons=()),
    )
    bus = _Bus()
    app = SimpleNamespace(
        bus=bus,
        mode="live",
        settings=None,
        pipeline=None,
        evaluation_ledger=None,
        production_canonical_gate=ProductionCanonicalTradeIntentGate(_Resolver()),
    )

    result = await AnalyzeService(app)._publish_trade_intent(
        "trace-live-c06", _canonical_intent()
    )

    assert result == (None, None)
    assert len(bus.events) == 1


@pytest.mark.asyncio
async def test_paper_publication_keeps_non_canonical_scope() -> None:
    bus = _Bus()
    app = SimpleNamespace(
        bus=bus,
        mode="paper",
        settings=None,
        pipeline=None,
        evaluation_ledger=None,
    )
    intent = _canonical_intent().model_copy(
        update={"intent_source": IntentSource.AI}
    )

    result = await AnalyzeService(app)._publish_trade_intent("trace-paper", intent)

    assert result == (None, None)
    assert len(bus.events) == 1
