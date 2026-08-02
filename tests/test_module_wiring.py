"""Integration tests for module wiring: PortfolioAdvisor, ExecutionQualityObserver,
HypothesisRegistry, StrategySourceTag."""
from __future__ import annotations

import pytest
from pathlib import Path

from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvisor
from sigforge.layer7_evolution.alpha.orderbook_alpha import OrderbookAlphaEvaluator
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


class TestOrchestratorWiring:
    def test_orchestrator_has_portfolio_advisor_slot(self):
        orch = DecisionOrchestrator()
        assert hasattr(orch, '_portfolio_advisor')
        assert orch._portfolio_advisor is None  # Not set by default

    def test_orchestrator_can_set_portfolio_advisor(self):
        orch = DecisionOrchestrator()
        advisor = PortfolioAdvisor()
        orch._portfolio_advisor = advisor
        assert orch._portfolio_advisor is advisor


class TestEvaluatorExecutionQualityWiring:
    def test_evaluator_has_observer_slot(self):
        from sigforge.layer7_evolution.evaluator import TradeEvaluator
        ev = TradeEvaluator()
        assert hasattr(ev, '_execution_quality_observer')
        assert ev._execution_quality_observer is None

    def test_evaluator_with_observer_fills_quality(self, tmp_path):
        import sqlite3
        from sigforge.layer7_evolution.evaluator import TradeEvaluator
        from sigforge.layer7_evolution.alpha.execution_quality import ExecutionQualityObserver

        db_path = tmp_path / "test_fills.db"
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "CREATE TABLE fills (id INTEGER PRIMARY KEY, symbol TEXT, slippage_bps REAL)"
            )
            conn.executemany(
                "INSERT INTO fills (symbol, slippage_bps) VALUES (?, ?)",
                [("BTC/USDT", 2.0), ("BTC/USDT", 4.0)],
            )
            conn.commit()

        observer = ExecutionQualityObserver(bridge_path=db_path)
        ev = TradeEvaluator(execution_quality_observer=observer)
        quality = ev._resolve_execution_quality(None, "BTC/USDT")
        assert quality is not None
        assert 0.0 < quality <= 1.0

    def test_evaluator_without_observer_returns_none(self):
        from sigforge.layer7_evolution.evaluator import TradeEvaluator
        ev = TradeEvaluator()
        quality = ev._resolve_execution_quality(None, "BTC/USDT")
        assert quality is None


class TestHypothesisRegistryWiring:
    def test_orderbook_evaluator_has_registry(self):
        evaluator = OrderbookAlphaEvaluator()
        assert hasattr(evaluator, 'registry')
        assert isinstance(evaluator.registry, HypothesisRegistry)

    def test_gate_verdict_updates_registry_status(self):
        evaluator = OrderbookAlphaEvaluator()
        # Initial status should be backlog
        h = evaluator.registry.get(evaluator.hypothesis_id)
        assert h is not None
        assert h.status == "backlog"

        # Simulate a gate verdict by calling evaluate with good data
        ics = [0.05] * 250
        returns = [0.01] * 250
        card, verdict = evaluator.evaluate(
            ics=ics, window_returns=returns, is_oos="OOS"
        )

        # Registry should be updated based on verdict
        h_after = evaluator.registry.get(evaluator.hypothesis_id)
        assert h_after.status in ("passed", "validating", "killed")

    def test_killed_verdict_updates_registry(self):
        evaluator = OrderbookAlphaEvaluator()
        ics = [-0.05] * 250
        returns = [-0.02] * 250
        card, verdict = evaluator.evaluate(
            ics=ics, window_returns=returns, is_oos="OOS"
        )
        h = evaluator.registry.get(evaluator.hypothesis_id)
        assert h.status == "killed"


class TestStrategySourceWiring:
    def test_trade_intent_has_strategy_source_field(self):
        from sigforge.contracts.intent import TradeIntent, ExitSpec, IntentType
        from datetime import datetime, timedelta
        from decimal import Decimal

        intent = TradeIntent(
            intent_id="test-001",
            symbol="BTC/USDT",
            intent_type=IntentType.OPEN_LONG,
            confidence=0.7,
            exit=ExitSpec(
                stop_loss_pct=Decimal("0.02"),
                take_profit_pct=Decimal("0.06"),
            ),
            valid_until=datetime.now() + timedelta(seconds=300),
            agent_votes={},
            dissent=[],
            thesis_summary="test",
        )
        assert hasattr(intent, 'strategy_source')
        assert intent.strategy_source is None  # Default is None

    def test_intent_builder_populates_strategy_source(self):
        from sigforge.layer4_decision.intent_builder import TradeIntentBuilder
        from sigforge.layer4_decision.schema import TradeDecision
        from sigforge.contracts.intent_source import IntentSource
        from sigforge.layer1_data.models import MarketSnapshot

        decision = TradeDecision(
            symbol="BTC/USDT",
            action="open_long",
            confidence=0.7,
            position_size=0.05,
            stop_loss_pct=0.02,
            take_profit_pct=0.06,
            rationale="Bullish",
            reasoning_chain=[],
            leverage=1,
        )

        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            ohlcv=[OHLCVBar(timestamp=0, open=100, high=102, low=99, close=101, volume=1000)],
        )

        builder = TradeIntentBuilder()
        agent_votes = {
            "technical": {"bias": "long", "confidence": 0.7, "hypothesis_id": "H01"},
        }

        intent = builder.build(
            IntentSource.AI,
            decision,
            snapshot=snapshot,
            agent_votes=agent_votes,
        )

        assert intent is not None
        assert intent.strategy_source is not None
        assert intent.strategy_source["hypothesis_id"] == "H01"
        assert intent.strategy_source["agent_id"] == "technical"

    def test_intent_builder_no_strategy_source_without_hypothesis(self):
        from sigforge.layer4_decision.intent_builder import TradeIntentBuilder
        from sigforge.layer4_decision.schema import TradeDecision
        from sigforge.contracts.intent_source import IntentSource
        from sigforge.layer1_data.models import MarketSnapshot

        decision = TradeDecision(
            symbol="BTC/USDT",
            action="open_long",
            confidence=0.7,
            position_size=0.05,
            stop_loss_pct=0.02,
            take_profit_pct=0.06,
            rationale="Bullish",
            reasoning_chain=[],
            leverage=1,
        )

        snapshot = MarketSnapshot(
            symbol="BTC/USDT",
            ohlcv=[OHLCVBar(timestamp=0, open=100, high=102, low=99, close=101, volume=1000)],
        )

        builder = TradeIntentBuilder()
        agent_votes = {
            "technical": {"bias": "long", "confidence": 0.7},
        }

        intent = builder.build(
            IntentSource.AI,
            decision,
            snapshot=snapshot,
            agent_votes=agent_votes,
        )

        assert intent is not None
        assert intent.strategy_source is None


class TestConfigWiring:
    def test_regime_v2_enabled_in_config(self):
        from sigforge.core.config.center import ConfigCenter
        center = ConfigCenter("config")
        raw = center.load("sigforge")
        assert raw.get("forecast", {}).get("regime_v2_enabled") is True
