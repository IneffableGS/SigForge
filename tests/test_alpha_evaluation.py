"""A: Alpha Evaluation Framework tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer7_evolution.alpha.evaluation import (
    AlphaEvaluationConfig,
    evaluate_alpha_from_ledger,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _now() -> datetime:
    return datetime(2026, 8, 8, tzinfo=timezone.utc)


def _seed(ledger, n: int, *, ret: float, regime: str = "trending", prediction: float = 0.01) -> None:
    for i in range(n):
        ledger.append(
            trace_id=f"a-{i}",
            symbol="BTC/USDT",
            kind="paper_alpha",
            regime=regime,
            payload={
                "return_pct": ret,
                "symbol": "BTC/USDT",
                "prediction": prediction,
            },
        )


class _FakeLedger:
    def __init__(self, records=None):
        self.records = list(records or [])

    def by_kind(self, kind: str):
        return [r for r in self.records if r["kind"] == kind]


def test_insufficient_samples_all_none(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    _seed(ledger, 5, ret=0.01)
    score = evaluate_alpha_from_ledger(
        ledger, config=AlphaEvaluationConfig(min_samples=10), now=_now()
    )
    assert score.samples == 5
    assert score.ic is None and score.sharpe is None
    assert score.hit_rate is None and score.score is None


def test_full_evaluation(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    _seed(ledger, 10, ret=0.01, prediction=0.02)
    _seed(ledger, 10, ret=-0.005, regime="ranging", prediction=-0.01)
    score = evaluate_alpha_from_ledger(
        ledger,
        config=AlphaEvaluationConfig(min_samples=10, window_days=30),
        now=_now(),
    )
    assert score.samples == 20
    assert score.ic is not None
    assert score.sharpe is not None
    assert score.hit_rate == pytest.approx(0.5)
    assert score.drawdown is not None and score.drawdown > 0
    assert score.turnover == pytest.approx(20 / 30)
    assert set(score.regime_scores) == {"trending", "ranging"}
    assert score.regime_scores["trending"] == pytest.approx(0.01)
    assert score.score is not None


def test_stability_requires_multiday_records() -> None:
    records = []
    for day in (1, 2, 3):
        for i in range(4):
            records.append(
                {
                    "kind": "paper_alpha",
                    "regime": "trending",
                    "payload": {"return_pct": 0.01, "symbol": "BTC/USDT"},
                    "created_at": f"2026-08-0{day}T00:00:00+00:00",
                }
            )
    score = evaluate_alpha_from_ledger(
        _FakeLedger(records),
        config=AlphaEvaluationConfig(min_samples=10, window_days=30),
        now=_now(),
    )
    assert score.samples == 12
    assert score.stability is not None  # >=2 daily buckets


def test_excess_alpha_bps_fallback(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    for i in range(12):
        ledger.append(
            trace_id=f"e-{i}",
            symbol="BTC/USDT",
            kind="paper_alpha",
            payload={"excess_alpha_bps": 100, "symbol": "BTC/USDT"},
        )
    score = evaluate_alpha_from_ledger(
        ledger, config=AlphaEvaluationConfig(min_samples=10), now=_now()
    )
    assert score.samples == 12
    assert score.hit_rate == pytest.approx(1.0)  # all +1% equivalent


def test_window_filtering(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    # old records (created_at = wall-clock time of append) cannot be backdated
    # via append, so filter by a now far in the future excludes them. The
    # future must be relative to the real append time, not the fixed _now().
    _seed(ledger, 15, ret=0.01)
    future = datetime.now(timezone.utc) + timedelta(days=60)
    score = evaluate_alpha_from_ledger(
        ledger, config=AlphaEvaluationConfig(min_samples=10), now=future
    )
    assert score.samples == 0


def test_to_dict_shape(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    _seed(ledger, 12, ret=0.01)
    d = evaluate_alpha_from_ledger(
        ledger, config=AlphaEvaluationConfig(min_samples=10), now=_now()
    ).to_dict()
    assert d["kind"] == "paper_alpha"
    assert "score" in d and "regime_scores" in d and "stability" in d
