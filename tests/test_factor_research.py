import pytest

from sigforge.layer2_factor.research import (
    assign_quintiles,
    build_factor_report,
    build_leaderboard,
    factor_correlation_matrix,
    quintile_returns_at_ts,
)
from sigforge.layer2_factor.store import FactorPanelStore


def _seed_panel(
    store: FactorPanelStore,
    *,
    exchange: str = "binance",
    horizon: str = "4h",
    n_ts: int = 20,
    n_syms: int = 10,
) -> None:
    import random

    rng = random.Random(42)
    symbols = [f"SYM{i}/USDT" for i in range(n_syms)]
    for t in range(n_ts):
        ts = f"2026-06-{t + 1:02d}T12:00:00+00:00"
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {
                "return_7d": factor_val,
                "funding_rate": factor_val * 0.5,
                "volatility_20d": float(i),
            }
            # Add independent noise so cross-sectional rank IC varies across ts
            # (a monotonic tilt keeps IC constant -> sample std 0 -> ic_ir=None).
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=exchange, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=exchange, symbol=sym, returns={horizon: ret})


def test_assign_quintiles_covers_all_symbols():
    values = {f"S{i}": float(i) for i in range(10)}
    buckets = assign_quintiles(values)
    assert len(buckets) == 10
    assert min(buckets.values()) == 1
    assert max(buckets.values()) == 5


def test_quintile_returns_monotonic_on_synthetic():
    panel = {
        "A/USDT": {"return_7d": 1.0},
        "B/USDT": {"return_7d": 2.0},
        "C/USDT": {"return_7d": 3.0},
        "D/USDT": {"return_7d": 4.0},
        "E/USDT": {"return_7d": 5.0},
    }
    forward = {sym: panel[sym]["return_7d"] * 0.02 for sym in panel}
    qrets = quintile_returns_at_ts(panel, forward, "return_7d")
    assert qrets[5] > qrets[1]


def test_build_factor_report_with_seeded_store(tmp_path):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    report = build_factor_report(
        store,
        exchange="binance",
        factor_id="return_7d",
        horizon="4h",
        window_days=20,
        include_ic_series=True,
    )
    assert report.ic.sample_n > 0
    assert report.quintiles.ts_count > 0
    assert report.quintiles.long_short_spread is not None
    assert report.quintiles.long_short_spread > 0
    assert len(report.ic_series) > 0


def test_factor_report_value_distribution_only_on_request(tmp_path, monkeypatch):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    kwargs = dict(exchange="binance", factor_id="return_7d", horizon="4h", window_days=20)

    calls: list[str] = []
    real_load_panel = store.load_panel

    def counting_load_panel(*a, **kw):
        calls.append("load_panel")
        return real_load_panel(*a, **kw)

    monkeypatch.setattr(store, "load_panel", counting_load_panel)
    default = build_factor_report(store, **kwargs)
    default_loads = len(calls)
    assert default.value_percentiles is None

    calls.clear()
    wanted = build_factor_report(store, include_value_distribution=True, **kwargs)
    assert wanted.value_percentiles is not None
    assert set(wanted.value_percentiles) == {"p5", "p25", "p50", "p75", "p95", "min", "max"}
    assert len(calls) > default_loads  # the extra panel pass only runs on request


def test_leaderboard_skips_value_distribution(tmp_path, monkeypatch):
    import sigforge.layer2_factor.research as research

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    seen: list[bool] = []
    real = research.build_factor_report

    def spy(*a, **kw):
        seen.append(kw.get("include_value_distribution", False))
        return real(*a, **kw)

    monkeypatch.setattr(research, "build_factor_report", spy)
    build_leaderboard(
        store,
        exchange="binance",
        profile="factor_research",
        factor_ids=["return_7d", "funding_rate"],
        horizon="4h",
        window_days=20,
    )
    assert seen == [False, False]


def test_correlation_detects_redundant_pair(tmp_path):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    result = factor_correlation_matrix(
        store,
        exchange="binance",
        factor_ids=["return_7d", "funding_rate", "volatility_20d"],
        window_days=20,
        threshold=0.7,
    )
    assert result.sample_ts > 0
    assert any(p.factor_a == "return_7d" and p.factor_b == "funding_rate" for p in result.redundant_pairs)


def test_leaderboard_sorted_by_ic_ir(tmp_path):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store)
    board = build_leaderboard(
        store,
        exchange="binance",
        profile="factor_research",
        factor_ids=["return_7d", "funding_rate", "volatility_20d"],
        horizon="4h",
        window_days=20,
        decay_halt_delta=-10.0,  # isolate sorting from decay halting
    )
    assert len(board.rows) == 3
    assert board.rows[0].ic_ir is not None


def test_leaderboard_halts_factors_whose_recent_ic_decayed(tmp_path):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    # _seed_panel's noise grows with t, so the latest ICs fall below the earlier ones.
    _seed_panel(store)
    board = build_leaderboard(
        store,
        exchange="binance",
        profile="factor_research",
        factor_ids=["return_7d", "funding_rate", "volatility_20d"],
        horizon="4h",
        window_days=20,
    )
    assert board.rows == []


def test_quintile_series_and_heatmap(tmp_path):
    from sigforge.layer2_factor.research import build_ic_heatmap, build_quintile_series

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    _seed_panel(store, n_ts=20, n_syms=10)
    series = build_quintile_series(
        store,
        exchange="binance",
        factor_id="return_7d",
        horizon="4h",
        window_days=20,
    )
    assert len(series) > 0
    assert series[0].long_short_spread is not None

    heatmap = build_ic_heatmap(
        store,
        exchange="binance",
        factor_ids=["return_7d", "funding_rate"],
        horizon="4h",
        window_days=20,
        profile="factor_research",
    )
    assert len(heatmap.timestamps) > 0
    assert len(heatmap.values) == 2


def _seed_signed_panel(store: FactorPanelStore, signs: list[float], *, horizon: str = "4h") -> list[str]:
    """One ts per day; forward = sign * factor, so the cross-sectional IC is exactly sign."""
    stamps: list[str] = []
    for t, sign in enumerate(signs):
        ts = f"2026-06-{t + 1:02d}T12:00:00+00:00"
        stamps.append(ts)
        for i in range(6):
            sym = f"SYM{i}/USDT"
            store.upsert_factors(ts=ts, exchange="binance", symbol=sym, factors={"return_7d": float(i)}, tier="fast")
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=sym, returns={horizon: sign * i * 0.01})
    return stamps


def test_ic_decay_compares_latest_against_prior_window(tmp_path):
    from sigforge.layer2_factor.research import compute_ic_decay

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    # Five older days with IC = +1, then the five most recent days with IC = -1.
    _seed_signed_panel(store, [1.0] * 5 + [-1.0] * 5)
    decay = compute_ic_decay(
        store,
        exchange="binance",
        factor_id="return_7d",
        horizon="4h",
        window_days=10,
        recent_days=5,
        prior_days=5,
    )
    assert decay.recent_ic_mean == pytest.approx(-1.0)
    assert decay.prior_ic_mean == pytest.approx(1.0)
    assert decay.decay_delta == pytest.approx(-2.0)


def test_quintile_series_and_heatmap_use_the_latest_window(tmp_path):
    from sigforge.layer2_factor.research import build_ic_heatmap, build_quintile_series

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    stamps = _seed_signed_panel(store, [1.0] * 10)
    series = build_quintile_series(
        store, exchange="binance", factor_id="return_7d", horizon="4h", window_days=3
    )
    assert [p.ts for p in series] == stamps[-3:]
    heatmap = build_ic_heatmap(
        store, exchange="binance", factor_ids=["return_7d"], horizon="4h", window_days=3
    )
    assert heatmap.timestamps == stamps[-3:]
