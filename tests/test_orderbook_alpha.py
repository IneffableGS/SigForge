# tests/test_orderbook_alpha.py
"""Tests for Orderbook Alpha governance loop integration."""
from __future__ import annotations

import pytest
from datetime import datetime, timezone

from sigforge.layer7_evolution.alpha.orderbook_alpha import (
    ORDERBOOK_HYPOTHESIS_ID,
    OrderbookAlphaEvaluator,
    OrderbookSignal,
    generate_orderbook_signal,
    record_orderbook_signal,
)
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.pruning import GateSnapshot, PruningConfig
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard


def _make_orderbook(*, bid_qty=1.0, ask_qty=1.0, best_bid=100.0, best_ask=101.0):
    """Create a minimal orderbook dict for testing."""
    return {
        "bids": [[best_bid, bid_qty]] * 10,
        "asks": [[best_ask, ask_qty]] * 10,
        "best_bid": best_bid,
        "best_ask": best_ask,
    }


class TestGenerateOrderbookSignal:
    def test_none_orderbook_returns_none(self):
        result = generate_orderbook_signal(None)
        assert result is None

    def test_empty_orderbook_returns_none(self):
        result = generate_orderbook_signal({})
        assert result is None

    def test_balanced_orderbook_is_neutral(self):
        ob = _make_orderbook(bid_qty=10.0, ask_qty=10.0)
        result = generate_orderbook_signal(ob, symbol="BTC/USDT")
        assert result is not None
        assert result.bias == "neutral"
        assert 0.0 <= result.confidence <= 1.0
        assert result.symbol == "BTC/USDT"
        assert result.hypothesis_id == ORDERBOOK_HYPOTHESIS_ID

    def test_bid_heavy_orderbook_is_long(self):
        ob = _make_orderbook(bid_qty=20.0, ask_qty=5.0)
        result = generate_orderbook_signal(ob)
        assert result is not None
        assert result.bias == "long"
        assert result.confidence > 0.0

    def test_ask_heavy_orderbook_is_short(self):
        ob = _make_orderbook(bid_qty=5.0, ask_qty=20.0)
        result = generate_orderbook_signal(ob)
        assert result is not None
        assert result.bias == "short"
        assert result.confidence > 0.0

    def test_factors_are_populated(self):
        ob = _make_orderbook(bid_qty=15.0, ask_qty=8.0)
        result = generate_orderbook_signal(ob)
        assert result is not None
        assert "ob_imbalance" in result.factors
        assert "ob_spread_bps" in result.factors
        assert "ob_microprice_dev" in result.factors

    def test_composite_score_is_weighted(self):
        ob = _make_orderbook(bid_qty=15.0, ask_qty=8.0)
        result = generate_orderbook_signal(ob)
        assert result is not None
        assert isinstance(result.composite_score, float)


class TestOrderbookAlphaEvaluator:
    def test_evaluate_with_sufficient_data(self):
        evaluator = OrderbookAlphaEvaluator()
        ics = [0.05, 0.04, 0.06, 0.03, 0.05] * 50
        returns = [0.01, 0.02, 0.015, 0.01, 0.02] * 50

        card, verdict = evaluator.evaluate(
            ics=ics,
            window_returns=returns,
            is_oos="OOS",
        )

        assert isinstance(card, AlphaScorecard)
        assert isinstance(verdict, GateVerdict)
        assert verdict.status in ["passed", "killed", "backlog"]
        assert card.sample_n == 250

    def test_evaluate_with_insufficient_data_returns_backlog(self):
        evaluator = OrderbookAlphaEvaluator()
        ics = [0.05, 0.04]
        returns = [0.01, 0.02]

        card, verdict = evaluator.evaluate(
            ics=ics,
            window_returns=returns,
            min_sample_n=200,
        )

        assert verdict.status == "backlog"
        assert "sample_n" in verdict.failed_checks

    def test_evaluate_with_negative_ic_returns_killed(self):
        evaluator = OrderbookAlphaEvaluator()
        ics = [-0.05] * 250
        returns = [-0.02] * 250

        card, verdict = evaluator.evaluate(
            ics=ics,
            window_returns=returns,
            min_sample_n=200,
        )

        assert verdict.status == "killed"

    def test_evaluate_pruning_no_snapshots(self):
        evaluator = OrderbookAlphaEvaluator()
        result = evaluator.evaluate_pruning([])
        assert result.should_downgrade is False
        assert result.hypothesis_id == ORDERBOOK_HYPOTHESIS_ID

    def test_evaluate_pruning_with_kills(self):
        evaluator = OrderbookAlphaEvaluator(
            pruning_config=PruningConfig(window=10, min_kill_count=6, kill_ratio=0.6)
        )
        now = datetime.now(timezone.utc).isoformat()
        snapshots = [
            GateSnapshot(
                hypothesis_id=ORDERBOOK_HYPOTHESIS_ID,
                status="killed",
                created_at=now,
            )
        ] * 8

        result = evaluator.evaluate_pruning(snapshots)
        assert result.should_downgrade is True
        assert result.kill_count == 8

    def test_snapshot_from_verdict(self):
        evaluator = OrderbookAlphaEvaluator()
        verdict = GateVerdict(status="passed")
        now = datetime.now(timezone.utc).isoformat()

        snapshot = evaluator.snapshot_from_verdict(verdict, created_at=now)
        assert snapshot.hypothesis_id == ORDERBOOK_HYPOTHESIS_ID
        assert snapshot.status == "passed"
        assert snapshot.created_at == now


class TestRecordOrderbookSignal:
    def test_record_signal_to_store(self, tmp_path):
        from sigforge.persistence.signal_store import SignalStore

        store = SignalStore(tmp_path / "test_signals.db")
        ob = _make_orderbook(bid_qty=15.0, ask_qty=8.0)
        signal = generate_orderbook_signal(ob, symbol="BTC/USDT")

        signal_id = record_orderbook_signal(
            store,
            signal,
            trace_id="test-trace-001",
            price_at_signal=100.5,
        )

        assert signal_id > 0

    def test_recorded_signal_has_correct_bias(self, tmp_path):
        from sigforge.persistence.signal_store import SignalStore

        store = SignalStore(tmp_path / "test_signals.db")
        ob = _make_orderbook(bid_qty=20.0, ask_qty=5.0)
        signal = generate_orderbook_signal(ob, symbol="BTC/USDT")

        record_orderbook_signal(
            store,
            signal,
            trace_id="test-trace-002",
            price_at_signal=100.5,
        )

        pending = store.list_pending_outcomes()
        assert len(pending) >= 1
        assert pending[0].bias == signal.bias
        assert pending[0].symbol == "BTC/USDT"


class TestOrderbookAlphaGovernanceLoop:
    """End-to-end test: signal -> store -> evaluate -> gate -> pruning."""

    def test_full_governance_loop(self, tmp_path):
        from sigforge.persistence.signal_store import SignalStore

        store = SignalStore(tmp_path / "test_signals.db")
        evaluator = OrderbookAlphaEvaluator()

        # Step 1: Generate and record multiple signals
        for i in range(5):
            ob = _make_orderbook(bid_qty=15.0 + i, ask_qty=8.0)
            signal = generate_orderbook_signal(ob, symbol="BTC/USDT")
            assert signal is not None
            record_orderbook_signal(
                store,
                signal,
                trace_id=f"loop-trace-{i:03d}",
                price_at_signal=100.0 + i,
            )

        # Step 2: Evaluate with simulated IC series
        ics = [0.05, 0.04, 0.06, 0.03, 0.05] * 50
        returns = [0.01, 0.02, 0.015, 0.01, 0.02] * 50

        card, verdict = evaluator.evaluate(
            ics=ics,
            window_returns=returns,
            is_oos="OOS",
        )

        # Step 3: Convert verdict to snapshot and evaluate pruning
        now = datetime.now(timezone.utc).isoformat()
        snapshots = []
        for i in range(10):
            v = GateVerdict(status="killed" if i < 7 else "passed")
            snapshots.append(evaluator.snapshot_from_verdict(v, created_at=now))

        pruning_verdict = evaluator.evaluate_pruning(snapshots)

        # Verify the full loop executed
        assert card.sample_n == 250
        assert verdict.status in ["passed", "killed", "backlog"]
        assert pruning_verdict.hypothesis_id == ORDERBOOK_HYPOTHESIS_ID
        assert pruning_verdict.kill_count == 7
        assert pruning_verdict.should_downgrade is True
