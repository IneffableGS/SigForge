"""CLI binding for the canonical production path (CORE-CONVERGENCE decision→intent adapter entry).

The live/testnet trade path resolves its TradeIntent only from a persisted
canonical StrategyDecision. The CLI therefore takes an explicit id: no default,
no inference, no legacy fallback.
"""

from __future__ import annotations

import argparse
import asyncio
from types import SimpleNamespace

import pytest

from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    CanonicalTradeIntentError,
    StrategyDecisionToTradeIntentAdapter,
)
from sigforge.application.trade_service import resolve_canonical_production_intent
from sigforge.cli import trade as cli_trade

DECISION_ID = "b" * 64


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    cli_trade.register_parsers(sub)
    return parser


class _FakeResult:
    snapshot = None
    decision = None
    intent = None
    order = None
    proposal = None
    message = "fake trade result"
    event_count = 0
    reasoning_steps = 0
    trace_id = "trace-cli"
    symbol = "BTC/USDT"
    regime = ""


def test_trade_parser_exposes_optional_strategy_decision_id() -> None:
    assert _parser().parse_args(["trade", "BTC/USDT"]).strategy_decision_id is None
    args = _parser().parse_args(
        ["trade", "BTC/USDT", "--strategy-decision-id", DECISION_ID]
    )
    assert args.strategy_decision_id == DECISION_ID


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_strategy_decision_id_fails_closed(value) -> None:
    with pytest.raises(
        CanonicalTradeIntentError, match="STRATEGY_DECISION_ID_REQUIRED"
    ):
        resolve_canonical_production_intent(
            None,
            strategy_decision_id=value,
            symbol="BTC/USDT",
            correlation_id=None,
        )


def test_unknown_strategy_decision_id_fails_closed(tmp_path) -> None:
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=StrategyDecisionStore(
            tmp_path / "strategy_decisions.jsonl"
        ),
        foundation_provenance_resolver=None,
        strategy_definition_registry=None,
    )
    app = SimpleNamespace(strategy_decision_adapter=adapter)
    with pytest.raises(CanonicalTradeIntentError, match="STRATEGY_DECISION_NOT_FOUND"):
        resolve_canonical_production_intent(
            app,
            strategy_decision_id=DECISION_ID,
            symbol="BTC/USDT",
            correlation_id=None,
        )


def test_cli_trade_forwards_strategy_decision_id(monkeypatch) -> None:
    captured: dict = {}

    class FakeService:
        def __init__(self, app) -> None:
            self._app = app

        async def trade(self, symbol, **kwargs):
            captured["symbol"] = symbol
            captured.update(kwargs)
            return _FakeResult()

    monkeypatch.setattr(
        "sigforge.application.factory.build_app",
        lambda *args, **kwargs: SimpleNamespace(mode="paper", settings=None),
    )
    monkeypatch.setattr("sigforge.application.trade_service.TradeService", FakeService)
    monkeypatch.setattr(
        "sigforge.application.production_evidence.build_production_evidence_provider",
        lambda app, horizon=6: None,
    )

    args = _parser().parse_args(
        ["trade", "BTC/USDT", "--paper", "--json", "--strategy-decision-id", DECISION_ID]
    )
    assert asyncio.run(cli_trade.cmd_trade(args)) == 0
    assert captured["symbol"] == "BTC/USDT"
    assert captured["strategy_decision_id"] == DECISION_ID
