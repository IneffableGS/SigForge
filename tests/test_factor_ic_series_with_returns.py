"""EP1 Phase 4 - factor_ic_series_with_returns parity/oracle tests.

I1-a oracle lock: the new lean single-pass function must match the legacy
outputs BEFORE any caller switches over. Oracle = build_factor_report.ic_series
(IC points) + factor_window_returns (window-return derivation, kept as the
legacy/reference implementation and P4 parity oracle).
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sigforge.layer2_factor.ic import compute_ic_from_store
from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.measure import (
    IcPoint,
    factor_ic_series_with_returns,
    measure_ic_series,
)
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import factor_window_returns

EXCHANGE = "binance"
HORIZON = "4h"
WINDOW_DAYS = 20


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def _seed_panel(store: FactorPanelStore, *, n_ts: int = 20, n_syms: int = 6) -> None:
    rng = random.Random(42)
    symbols = [f"SYM{i}/USDT" for i in range(n_syms)]
    for t in range(n_ts):
        ts = _make_ts(t)
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {"return_7d": factor_val}
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})


def test_ic_points_match_build_factor_report_oracle(tmp_path):
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store)
    points, _returns = factor_ic_series_with_returns(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    assert len(points) > 0
    report = build_factor_report(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON,
        window_days=WINDOW_DAYS, include_ic_series=True,
    )
    expected = [IcPoint(ts=p.ts, ic=p.ic) for p in report.ic_series]
    assert points == expected  # oracle: legacy build_factor_report series


def test_window_returns_match_factor_window_returns_oracle(tmp_path):
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store)
    points, returns = factor_ic_series_with_returns(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    ics_ts = [p.ts for p in points]
    assert ics_ts
    expected = factor_window_returns(
        store, exchange=EXCHANGE, horizon=HORIZON, ics_ts=ics_ts
    )
    assert returns == expected  # position-aligned with the IC series (ADR-0506 AD-2)


def test_empty_series_returns_empty_no_write(tmp_path):
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store, n_ts=0)
    points, returns = factor_ic_series_with_returns(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    assert points == []
    assert returns == []
    assert store.latest_ic(factor_id="return_7d", horizon=HORIZON) == []


def test_measure_ic_series_factor_branch_matches_lean(tmp_path):
    """I4 parity reinforcement: measure_ic_series factor branch == lean points.

    Closes the I2 wiring check at test level - the public bridge must return
    exactly what the lean single-pass function produces (which itself is
    oracle-locked to build_factor_report.ic_series).
    """
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store)
    spec = SourceSpec.for_factor("return_7d", horizon=HORIZON, window_days=WINDOW_DAYS)
    bridged = measure_ic_series(spec, factor_store=store, exchange=EXCHANGE)
    lean_points, _returns = factor_ic_series_with_returns(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    assert bridged == lean_points
    assert bridged == [IcPoint(ts=p.ts, ic=p.ic) for p in
                       build_factor_report(
                           store, exchange=EXCHANGE, factor_id="return_7d",
                           horizon=HORIZON, window_days=WINDOW_DAYS, include_ic_series=True,
                       ).ic_series]


def test_save_ic_row_matches_compute_ic_from_store(tmp_path):
    store = FactorPanelStore(tmp_path / "panel.db")
    _seed_panel(store)
    factor_ic_series_with_returns(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    res = compute_ic_from_store(
        store, exchange=EXCHANGE, factor_id="return_7d", horizon=HORIZON, window_days=WINDOW_DAYS
    )
    row = store.latest_ic(factor_id="return_7d", horizon=HORIZON)[0]
    assert res.sample_n > 0
    assert row["ic_mean"] == res.ic_mean
    assert row["ic_ir"] == res.ic_ir
    assert row["hit_rate"] == res.hit_rate
    assert row["sample_n"] == res.sample_n
