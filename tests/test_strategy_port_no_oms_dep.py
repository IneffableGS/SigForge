"""WP-09: StrategyPort / Supervisor path must not depend on OMS or Exchange."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "sigforge"

# Strategy / supervisor surfaces scanned for OMS/Exchange leakage.
_STRATEGY_PATHS = (
    SRC / "contracts" / "strategy_port.py",
    SRC / "layer4_decision" / "agents" / "supervisor.py",
)

_BANNED_MODULES = frozenset(
    {
        "sigforge.layer5_execution.oms",
        "sigforge.layer5_execution.exchange",
        "sigforge.layer5_execution.exchange.base",
        "sigforge.layer5_execution.exchange.fake",
        "sigforge.layer5_execution.exchange.binance",
        "sigforge.layer5_execution.pipeline",
    }
)

_BANNED_NAMES = frozenset(
    {
        "OrderManagementSystem",
        "ExchangeClient",
        "FakeExchange",
        "BinanceExchange",
        "ExecutionPipeline",
    }
)


def _imported_modules(tree: ast.AST) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mods.add(node.module)
    return mods


def _imported_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[-1])
    return names


@pytest.mark.parametrize("path", _STRATEGY_PATHS, ids=lambda p: p.name)
def test_strategy_path_files_exist(path: Path) -> None:
    assert path.is_file(), f"missing strategy-path file: {path}"


@pytest.mark.parametrize("path", _STRATEGY_PATHS, ids=lambda p: p.name)
def test_strategy_path_has_no_oms_or_exchange_imports(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    mods = _imported_modules(tree)
    names = _imported_names(tree)

    banned_mod_hits = sorted(mods & _BANNED_MODULES)
    banned_name_hits = sorted(names & _BANNED_NAMES)
    assert not banned_mod_hits, f"{path.name} imports banned modules: {banned_mod_hits}"
    assert not banned_name_hits, f"{path.name} imports banned names: {banned_name_hits}"


def test_supervisor_is_strategy_port() -> None:
    from sigforge.contracts.strategy_port import StrategyPort
    from sigforge.layer4_decision.agents.supervisor import ExecutionSupervisorAgent

    assert issubclass(ExecutionSupervisorAgent, StrategyPort) or isinstance(
        ExecutionSupervisorAgent(
            decision_provider=lambda *_a, **_k: None,
        ),
        StrategyPort,
    )


def test_strategy_port_propose_emits_trade_intent_only() -> None:
    from datetime import datetime, timezone
    from decimal import Decimal

    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
        TradingMode,
    )
    from sigforge.contracts.trading_state import TradingState
    from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
    from sigforge.layer4_decision.agents.supervisor import ExecutionSupervisorAgent
    from sigforge.layer4_decision.schema import TradeDecision

    def _provider(snapshot: MarketSnapshot, context: TradingContext) -> TradeDecision:
        del context
        return TradeDecision(
            symbol=snapshot.symbol,
            action="open_long",
            confidence=0.8,
            position_size=0.05,
            stop_loss_pct=0.02,
            take_profit_pct=0.06,
            rationale="strategy-port-unit",
        )

    supervisor = ExecutionSupervisorAgent(decision_provider=_provider)
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[
            OHLCVBar(
                timestamp=1,
                open=100.0,
                high=101.0,
                low=99.0,
                close=100.0,
                volume=1.0,
            )
        ],
        captured_at=datetime.now(timezone.utc),
    )
    context = TradingContext(
        mode=TradingMode.PAPER,
        venue="fake",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="paper_default",
        approval_policy="paper_auto",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=False,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )

    intent = supervisor.propose(snapshot, context)
    assert intent is not None
    assert intent.symbol == "BTC/USDT"
    assert intent.intent_type.value == "open_long"
