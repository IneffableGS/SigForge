"""Tests for Portfolio Advisor (ADR-0304), Execution Quality (ADR-0306), and Hypothesis Registry."""
from __future__ import annotations

import pytest
from pathlib import Path

from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvisor, PortfolioAdvice
from sigforge.layer7_evolution.alpha.execution_quality import (
    ExecutionQualityObserver,
    ExecutionQualityObservation,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
    StrategySourceTag,
)


class TestPortfolioAdvisor:
    def _make_closes(self, n=30, base=100.0, symbols=("BTC/USDT", "ETH/USDT", "SOL/USDT")):
        closes = {}
        for i, sym in enumerate(symbols):
            prices = [base * (1 + i * 0.01) * (1 + j * 0.002) for j in range(n)]
            closes[sym] = prices
        return closes

    def test_single_symbol_returns_full_weight(self):
        advisor = PortfolioAdvisor()
        result = advisor.advise({"BTC/USDT": [100, 101, 102, 103, 104]})
        assert result.symbol_weights["BTC/USDT"] == 1.0
        assert "Single symbol" in result.rationale

    def test_multi_symbol_produces_weights(self):
        advisor = PortfolioAdvisor()
        closes = self._make_closes()
        result = advisor.advise(closes)
        assert len(result.symbol_weights) == 3
        assert abs(sum(result.symbol_weights.values()) - 1.0) < 0.01
        for w in result.symbol_weights.values():
            assert w > 0

    def test_high_correlation_warning(self):
        advisor = PortfolioAdvisor(correlation_threshold=0.3)
        # Highly correlated symbols
        closes = {
            "BTC/USDT": [100 + i * 0.5 for i in range(30)],
            "BTC2/USDT": [100 + i * 0.51 for i in range(30)],
        }
        result = advisor.advise(closes)
        assert result.correlation_warning is not None
        assert "High correlation" in result.correlation_warning

    def test_advice_is_advisory_only(self):
        advisor = PortfolioAdvisor()
        result = advisor.advise(self._make_closes())
        meta = result.to_metadata()
        assert meta["portfolio_advice"]["advisory_only"] is True

    def test_diversification_ratio(self):
        advisor = PortfolioAdvisor()
        closes = self._make_closes()
        current = {"BTC/USDT": 0.4, "ETH/USDT": 0.3, "SOL/USDT": 0.3}
        result = advisor.advise(closes, current_weights=current)
        assert result.diversification_ratio is not None


class TestExecutionQualityObserver:
    def test_no_bridge_file_returns_empty(self, tmp_path):
        observer = ExecutionQualityObserver(bridge_path=tmp_path / "nonexistent.db")
        result = observer.observe()
        assert result.sample_count == 0
        assert result.avg_slippage_bps == 0.0
        assert result.to_scorecard_value() == 0.0

    def test_observation_from_fills(self, tmp_path):
        import sqlite3
        db_path = tmp_path / "test_fills.db"
        with sqlite3.connect(db_path) as conn:
            conn.execute("CREATE TABLE fills (id INTEGER PRIMARY KEY, symbol TEXT, slippage_bps REAL)")
            conn.executemany(
                "INSERT INTO fills (symbol, slippage_bps) VALUES (?, ?)",
                [("BTC/USDT", 2.0), ("BTC/USDT", 4.0), ("BTC/USDT", 6.0), ("ETH/USDT", 3.0)],
            )
            conn.commit()

        observer = ExecutionQualityObserver(bridge_path=db_path)
        result = observer.observe()
        assert result.sample_count == 4
        assert result.avg_slippage_bps > 0
        assert result.median_slippage_bps > 0
        assert result.p95_slippage_bps >= result.median_slippage_bps

    def test_observe_by_symbol(self, tmp_path):
        import sqlite3
        db_path = tmp_path / "test_fills.db"
        with sqlite3.connect(db_path) as conn:
            conn.execute("CREATE TABLE fills (id INTEGER PRIMARY KEY, symbol TEXT, slippage_bps REAL)")
            conn.executemany(
                "INSERT INTO fills (symbol, slippage_bps) VALUES (?, ?)",
                [("BTC/USDT", 2.0), ("ETH/USDT", 8.0)],
            )
            conn.commit()

        observer = ExecutionQualityObserver(bridge_path=db_path)
        result = observer.observe(symbol="BTC/USDT")
        assert result.sample_count == 1
        assert abs(result.avg_slippage_bps - 2.0) < 0.01

    def test_scorecard_value_mapping(self):
        obs = ExecutionQualityObservation(
            avg_slippage_bps=0.0,
            median_slippage_bps=0.0,
            p95_slippage_bps=0.0,
            sample_count=10,
        )
        assert obs.to_scorecard_value() == 1.0

        obs_bad = ExecutionQualityObservation(
            avg_slippage_bps=25.0,
            median_slippage_bps=25.0,
            p95_slippage_bps=25.0,
            sample_count=10,
        )
        assert obs_bad.to_scorecard_value() == 0.0

    def test_metadata_marks_observation_only(self):
        obs = ExecutionQualityObservation(
            avg_slippage_bps=3.0,
            median_slippage_bps=2.0,
            p95_slippage_bps=8.0,
            sample_count=5,
        )
        meta = obs.to_metadata()
        assert meta["execution_quality"]["observation_only"] is True

    def test_paper_live_gap(self):
        observer = ExecutionQualityObserver()
        gap = observer.compute_paper_live_gap([2.0, 3.0, 4.0], [5.0, 6.0, 7.0])
        assert gap is not None
        assert gap > 0  # Live should be worse (higher slippage)


class TestHypothesisRegistry:
    def test_builtin_hypotheses_loaded(self):
        reg = HypothesisRegistry()
        all_h = reg.all()
        assert len(all_h) >= 5
        assert reg.get("H01") is not None
        assert reg.get("H02") is not None

    def test_h01_is_funding(self):
        reg = HypothesisRegistry()
        h01 = reg.get("H01")
        assert h01 is not None
        assert h01.source == "funding_zscore"
        assert h01.expected_direction == "long"

    def test_register_custom_hypothesis(self):
        reg = HypothesisRegistry()
        custom = AlphaHypothesis(
            hypothesis_id="H99",
            name="Custom Test",
            source="test_factor",
            expected_direction="short",
            effective_regime="ranging",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC > 0.02 for 200 samples",
        )
        reg.register(custom)
        assert reg.get("H99") is not None
        assert reg.get("H99").name == "Custom Test"

    def test_duplicate_registration_raises(self):
        reg = HypothesisRegistry()
        h = AlphaHypothesis(
            hypothesis_id="H01",
            name="Duplicate",
            source="test",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(0, 0),
            invalidation_condition="test",
        )
        with pytest.raises(ValueError, match="already registered"):
            reg.register(h)

    def test_by_status(self):
        reg = HypothesisRegistry()
        backlog = reg.by_status("backlog")
        assert len(backlog) >= 5  # All built-in start as backlog

    def test_by_regime(self):
        reg = HypothesisRegistry()
        trending = reg.by_regime("trending")
        # Should include "all" regime hypotheses plus trending-specific
        assert len(trending) >= 1
        h_ids = [h.hypothesis_id for h in trending]
        assert "H03" in h_ids  # Trend Following is trending-specific
        assert "H01" in h_ids  # Funding is "all"

    def test_update_status(self):
        reg = HypothesisRegistry()
        updated = reg.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT")
        assert updated is not None
        assert updated.status == "validating"
        assert reg.get("H01").status == "validating"

    def test_strategy_source_tag(self):
        tag = StrategySourceTag(hypothesis_id="H01", agent_id="technical", regime="trending")
        d = tag.to_dict()
        assert d["hypothesis_id"] == "H01"
        assert d["agent_id"] == "technical"
        assert d["regime"] == "trending"

