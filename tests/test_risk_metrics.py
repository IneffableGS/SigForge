import math
import pytest
from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr,
    calmar,
    downside_deviation,
    max_drawdown,
    max_drawdown_from_equity,
    sharpe,
    sortino,
)


def test_sharpe_known_series():
    # returns mean 0.02, sample std (n-1) over [0.01,0.02,0.03] = 0.01
    # periods_per_year=1 -> sharpe = 0.02/0.01 = 2.0
    rets = [0.01, 0.02, 0.03]
    assert abs(sharpe(rets, periods_per_year=1) - 2.0) < 1e-9


def test_sharpe_annualized_scaling():
    rets = [0.01, 0.02, 0.03]
    base = sharpe(rets, periods_per_year=1)
    ann = sharpe(rets, periods_per_year=252)
    assert abs(ann - base * math.sqrt(252)) < 1e-6


def test_sharpe_zero_std_returns_none():
    assert sharpe([0.01, 0.01, 0.01]) is None


def test_sharpe_too_few_returns_none():
    assert sharpe([0.01]) is None


def test_max_drawdown_known_curve():
    # equity path from returns: peak then -30% trough
    # rets produce cum: 1.0 -> 1.2 -> 0.84 ; peak 1.2, trough 0.84 -> dd = (1.2-0.84)/1.2 = 0.30
    rets = [0.2, -0.3]
    dd = max_drawdown(rets)
    assert abs(dd - 0.30) < 1e-9


def test_max_drawdown_monotonic_up_is_zero():
    assert max_drawdown([0.1, 0.1, 0.1]) == 0.0


def test_calmar_uses_annualized_return_over_maxdd():
    # ann_return = 0.10, maxdd = 0.20 -> calmar = 0.5
    val = calmar(annualized_return=0.10, max_dd=0.20)
    assert abs(val - 0.5) < 1e-9


def test_calmar_zero_dd_returns_none():
    assert calmar(annualized_return=0.10, max_dd=0.0) is None


def test_downside_deviation_and_sortino():
    rets = [0.04, -0.02, 0.02, -0.02]
    # downside diffs below 0: [0, -0.02, 0, -0.02], sum sq = 0.0008, / 4 = 0.0002 -> sqrt = 0.0141421356
    dd = downside_deviation(rets, mar=0.0, ddof=0)
    assert dd == pytest.approx(math.sqrt(0.0002))
    # mean = 0.005 -> sortino(periods_per_year=1) = 0.005 / sqrt(0.0002)
    s1 = sortino(rets, periods_per_year=1)
    assert s1 == pytest.approx(0.005 / math.sqrt(0.0002))
    s365 = sortino(rets, periods_per_year=365)
    assert s365 == pytest.approx(s1 * math.sqrt(365))


def test_sortino_edge_cases():
    assert sortino([0.01]) is None
    assert sortino([0.01, 0.02, 0.03]) is None  # zero downside deviation
    # With non-zero MAR, 0.01 < 0.02 creates downside
    assert sortino([0.01, 0.03, 0.04], mar=0.02) is not None


def test_cagr_and_max_drawdown_from_equity():
    assert cagr([], periods_per_year=52) is None
    assert cagr([-1.0, 0.1], periods_per_year=52) is None
    # Two periods of +10%, annualized at 2 periods/year -> 1.21 - 1 = 0.21
    assert cagr([0.10, 0.10], periods_per_year=2) == pytest.approx(0.21)
    assert max_drawdown_from_equity([100.0]) == 0.0
    assert max_drawdown_from_equity([100.0, 120.0, 90.0, 110.0]) == pytest.approx(0.25)


def test_metrics_semantics_to_dict():
    sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="calendar_365",
        periods_per_year=365.0,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="equity_curve",
        notes="crypto 24/7",
    )
    assert sem.to_dict() == {
        "return_compounding": "compounded",
        "annualization_basis": "calendar_365",
        "periods_per_year": 365.0,
        "ddof": 1,
        "risk_free_rate": 0.0,
        "mdd_basis": "equity_curve",
        "notes": "crypto 24/7",
    }