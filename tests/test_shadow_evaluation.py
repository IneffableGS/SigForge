"""Phase AL-1 A: Shadow evaluation pipeline tests."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.evaluation import (
    AlphaEvaluationConfig,
    AlphaScoreSet,
    build_alpha_score_set,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.shadow_evaluation import ShadowEvaluationPipeline


def _seed_shadow(ledger, family: str, n: int, *, ret: float, symbol: str = "BTC/USDT") -> None:
    for i in range(n):
        ledger.append(
            trace_id=f"{family}-{i}",
            symbol=symbol,
            kind="shadow_alpha",
            regime="trending",
            payload={
                "symbol": symbol,
                "family": family,
                "return_pct": ret,
                "pnl": ret * 100.0,
            },
        )


def test_pipeline_aggregates_by_family(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    _seed_shadow(ledger, "trend", 12, ret=0.01)
    _seed_shadow(ledger, "meanrev", 12, ret=-0.005)

    out = ShadowEvaluationPipeline(
        ledger, config=AlphaEvaluationConfig(min_samples=10)
    ).snapshot()
    assert out["families"] == ["meanrev", "trend"]
    assert out["window_records"] == 24
    trend = out["alpha_score_set"]["trend"]
    assert trend["samples"] == 12
    assert trend["hit_rate"] == 1.0
    assert trend["regime_scores"]["trending"] == pytest.approx(0.01)


def test_pipeline_symbol_filter(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    _seed_shadow(ledger, "trend", 12, ret=0.01, symbol="BTC/USDT")
    _seed_shadow(ledger, "trend", 12, ret=0.02, symbol="ETH/USDT")
    out = ShadowEvaluationPipeline(
        ledger, config=AlphaEvaluationConfig(min_samples=10)
    ).snapshot(symbol="ETH/USDT")
    assert out["window_records"] == 12
    assert out["alpha_score_set"]["trend"]["samples"] == 12


def test_insufficient_family_excluded_or_none(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    _seed_shadow(ledger, "thin", 3, ret=0.01)
    out = ShadowEvaluationPipeline(
        ledger, config=AlphaEvaluationConfig(min_samples=10)
    ).snapshot()
    # thin family < min_samples -> AlphaScore present with samples=3, metrics None
    assert out["families"] == ["thin"]
    assert out["alpha_score_set"]["thin"]["samples"] == 3
    assert out["alpha_score_set"]["thin"]["score"] is None


def test_alpha_score_set_and_builder(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    _seed_shadow(ledger, "trend", 12, ret=0.01)
    score_set = build_alpha_score_set(
        ledger, kinds=["shadow_alpha"], config=AlphaEvaluationConfig(min_samples=10)
    )
    assert isinstance(score_set, AlphaScoreSet)
    assert len(score_set) == 1
    assert "shadow_alpha" in score_set.to_dict()
    assert score_set["shadow_alpha"].samples == 12
