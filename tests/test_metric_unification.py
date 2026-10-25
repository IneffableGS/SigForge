"""Every displayed Sharpe goes through layer2_forecast.risk_metrics.sharpe (sample std)."""

from datetime import datetime, timezone

import pytest

from sigforge.layer2_forecast.risk_metrics import sharpe
from sigforge.layer7_evolution.alpha.analyzers import compute_alpha_analyzers
from sigforge.layer7_evolution.alpha.evaluation import evaluate_alpha_from_records
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.shadow_portfolio import _stats_from_daily

RETURNS = [0.01, -0.005, 0.02, 0.015, -0.002, 0.008, 0.004, 0.006, -0.001, 0.012]


def test_alpha_analyzers_sharpe_does_not_grow_with_sample_size(tmp_path):
    ledger = EvaluationLedger(tmp_path / "eval.db")
    for i, pnl in enumerate(RETURNS):
        ledger.append(trace_id=f"t{i}", symbol="BTC/USDT", kind="live_alpha",
                      payload={"pnl_pct": pnl, "alpha_bps": pnl * 10000})
    report = compute_alpha_analyzers(ledger)
    assert report.sharpe_ratio == pytest.approx(sharpe(RETURNS))


def test_alpha_score_sharpe_uses_sample_std():
    now = datetime(2026, 10, 24, tzinfo=timezone.utc)
    records = [{"created_at": now.isoformat(), "payload": {"return_pct": r}} for r in RETURNS]
    score = evaluate_alpha_from_records(records, now=now)
    assert score.sharpe == pytest.approx(sharpe(RETURNS))


def test_shadow_portfolio_sharpe_uses_sample_std():
    stats = _stats_from_daily(RETURNS, records=len(RETURNS), pnl=sum(RETURNS), rf=0.0)
    assert stats.sharpe == pytest.approx(sharpe(RETURNS))
    assert stats.annualized_sharpe == pytest.approx(sharpe(RETURNS, periods_per_year=365))
