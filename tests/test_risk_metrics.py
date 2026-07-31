import math
from sigforge.layer2_forecast.risk_metrics import sharpe, max_drawdown, calmar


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