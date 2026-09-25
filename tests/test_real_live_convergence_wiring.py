from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from sigforge.application.production_provenance_assembly import (
    build_production_provenance_assembly,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    CanonicalTradeIntentError,
    StrategyDecisionToTradeIntentAdapter,
)
from sigforge.contracts.intent import TradeIntent
from sigforge.application.trade_service import resolve_canonical_production_intent
from sigforge.application.trade_service import TradeService
import sigforge.application.trade_service as trade_service_module


def test_production_assembly_exposes_the_canonical_c06_adapter(tmp_path) -> None:
    assembly = build_production_provenance_assembly(
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )

    assert isinstance(
        assembly.strategy_decision_adapter,
        StrategyDecisionToTradeIntentAdapter,
    )


def test_production_caller_requires_explicit_strategy_decision_id() -> None:
    app = SimpleNamespace(strategy_decision_adapter=None)

    with pytest.raises(
        CanonicalTradeIntentError,
        match="STRATEGY_DECISION_ID_REQUIRED",
    ):
        resolve_canonical_production_intent(
            app,
            strategy_decision_id=None,
            symbol="BTC/USDT",
            correlation_id="trace-1",
        )


def test_production_caller_uses_c06_adapter_without_legacy_mapping() -> None:
    class Adapter:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, str | None]] = []

        def adapt(self, decision_id: str, *, symbol: str, correlation_id: str):
            self.calls.append((decision_id, symbol, correlation_id))
            return TradeIntent.model_construct(intent_id="canonical-intent")

    adapter = Adapter()
    app = SimpleNamespace(strategy_decision_adapter=adapter)

    intent = resolve_canonical_production_intent(
        app,
        strategy_decision_id="decision-1",
        symbol="BTC/USDT",
        correlation_id="trace-1",
    )

    assert intent.intent_id == "canonical-intent"
    assert adapter.calls == [("decision-1", "BTC/USDT", "trace-1")]


def test_trade_service_production_signature_and_branch_use_canonical_id() -> None:
    signature = inspect.signature(TradeService.trade)
    assert "strategy_decision_id" in signature.parameters
    source = inspect.getsource(TradeService.trade)
    assert "_trade_from_canonical_production_decision(" in source
    assert 'self._app.mode in {"live", "testnet"}' in source
    assert "resolve_canonical_production_intent(" in inspect.getsource(
        TradeService._trade_from_canonical_production_decision
    )


@pytest.mark.asyncio
async def test_production_trade_method_blocks_before_any_legacy_publication(
    monkeypatch,
) -> None:
    class Analyze:
        async def analyze(self, *args, **kwargs):
            return SimpleNamespace(
                trace_id="trace-1",
                snapshot=None,
                state={},
            )

    service = TradeService.__new__(TradeService)
    service._app = SimpleNamespace(
        mode="live",
        strategy_decision_adapter=None,
    )
    service._analyze = Analyze()
    monkeypatch.setattr(
        trade_service_module,
        "_as_trade_result",
        lambda result, **kwargs: kwargs,
    )

    outcome = await service._trade_from_canonical_production_decision(
        "BTC/USDT",
        strategy_decision_id=None,
        trace_id="trace-1",
        has_position=False,
        position_side=None,
        auto_confirm=False,
        dry_run=False,
        horizon=6,
        profile="live_credible",
        progress=None,
    )

    assert outcome["message"] == (
        "CANONICAL_PRODUCTION_BLOCKED: STRATEGY_DECISION_ID_REQUIRED"
    )
