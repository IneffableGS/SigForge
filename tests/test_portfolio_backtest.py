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


def _seed_hourly(store: FactorPanelStore, n_ts: int, *, n_syms: int = 6, horizon: str = "4h") -> list[str]:
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    stamps: list[str] = []
    for t in range(n_ts):
        ts = (start + timedelta(hours=t)).isoformat()
        stamps.append(ts)
        for i in range(n_syms):
            sym = f"SYM{i}/USDT"
            store.upsert_factors(
                ts=ts, exchange="binance", symbol=sym,
                factors={"return_7d": float(i), "funding_rate": 0.0, "volatility_20d": 1.0},
                tier="fast",
            )
            store.upsert_forward_returns(
                ts=ts, exchange="binance", symbol=sym, returns={horizon: 0.001 * (i + 1) * (1 + (t % 3))}
            )
    return stamps


def _run(sf, store, *, window_days: int, horizon: str = "4h"):
    profile = resolve_profile(sf.settings, "universe_momentum")
    return run_portfolio_backtest(
        store,
        exchange="binance",
        profile=profile,
        profile_name="universe_momentum",
        horizon=horizon,
        window_days=window_days,
        top_k=3,
        turnover_cost_bps=0.0,
    )


def test_portfolio_backtest_uses_the_latest_window(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    _seed_panel(store, n_ts=25, n_syms=12)
    result = _run(sf, store, window_days=5)
    assert [p["ts"] for p in result.equity_curve] == [
        f"2026-06-{d:02d}T12:00:00+00:00" for d in range(21, 26)
    ]


def test_portfolio_backtest_does_not_compound_overlapping_horizons(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    stamps = _seed_hourly(store, 12)
    result = _run(sf, store, window_days=12, horizon="4h")
    # Hourly panel, 4h holding period: rebalance at t0, t0+4h, t0+8h only.
    assert [p.ts for p in result.period_details] == [stamps[0], stamps[4], stamps[8]]
    assert result.periods == 3


def test_portfolio_backtest_annualizes_with_crypto_calendar(tmp_path):
    import math

    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    store = FactorPanelStore(tmp_path / "data" / "factor_panel.db")
    _seed_panel(store, n_ts=10, n_syms=12)  # one panel per day
    result = _run(sf, store, window_days=10)
    nets = [p.net_return for p in result.period_details]
    mean = sum(nets) / len(nets)
    std = math.sqrt(sum((r - mean) ** 2 for r in nets) / (len(nets) - 1))
    assert result.periods_per_year == pytest.approx(365.0)
    assert result.sharpe == pytest.approx(mean / std * math.sqrt(365.0))
