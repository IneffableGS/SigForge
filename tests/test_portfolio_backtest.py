import pytest

from sigforge.layer2_factor.portfolio_backtest import run_portfolio_backtest
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.application.factory import build_app
from tests.test_factor_research import _seed_panel
from sigforge.layer2_factor.store import FactorPanelStore


def test_portfolio_backtest_top_k(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    _seed_panel(store, n_ts=25, n_syms=12)

    profile = resolve_profile(sf.settings, "universe_momentum")
    result = run_portfolio_backtest(
        store,
        exchange="binance",
        profile=profile,
        profile_name="universe_momentum",
        horizon="4h",
        window_days=25,
        top_k=3,
        turnover_cost_bps=5.0,
    )
    assert result.periods > 0
    assert result.total_return is not None
    assert result.equity_curve


def test_portfolio_backtest_empty_store(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    profile = resolve_profile(sf.settings, "universe_momentum")
    result = run_portfolio_backtest(
        store,
        exchange="binance",
        profile=profile,
        profile_name="universe_momentum",
        horizon="4h",
        window_days=10,
        top_k=3,
    )
    assert result.periods == 0
    assert result.message
