"""Tests for generic IC measurement bridge (ADR-EP1 #6 / I9)."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.decay import information_coefficient
from sigforge.layer7_evolution.alpha.measure import IcPoint, measure_ic_series
from sigforge.layer7_evolution.alpha.spec import IcMethod, SourceSpec

EXCHANGE = "binance"
HORIZON = "4h"
WINDOW_DAYS = 20


def _seed_factor_panel(store: FactorPanelStore, *, n_ts: int = 20, n_syms: int = 6) -> None:
    rng = random.Random(42)
    symbols = [f"SYM{i}/USDT" for i in range(n_syms)]
    for t in range(n_ts):
        ts = f"2026-01-{(t % 27) + 1:02d}T12:00:00+00:00"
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


def _signals(n=50):
    return [SimpleNamespace(bias=("long" if i % 2 == 0 else "short"), return_pct=0.01 + (i % 5) * 0.001) for i in range(n)]


class TestMeasureFactorPath:
    def test_matches_build_factor_report_series(self, tmp_path):
        store = FactorPanelStore(tmp_path / "panel.db")
        _seed_factor_panel(store)
        spec = SourceSpec.for_factor("return_7d", horizon=HORIZON, window_days=WINDOW_DAYS)
        points = measure_ic_series(spec, factor_store=store, exchange=EXCHANGE)
        assert len(points) > 0
        report = build_factor_report(
            store,
            exchange=EXCHANGE,
            factor_id="return_7d",
            horizon=HORIZON,
            window_days=WINDOW_DAYS,
            include_ic_series=True,
        )
        expected = [IcPoint(ts=p.ts, ic=p.ic) for p in report.ic_series]
        assert points == expected  # parity with the factor adapter

    def test_requires_factor_store(self):
        spec = SourceSpec.for_factor("return_7d")
        with pytest.raises(ValueError):
            measure_ic_series(spec)


class TestMeasureSignalPath:
    def test_directional_ic_matches_decay(self):
        sigs = _signals()
        spec = SourceSpec.for_signal("ob_imbalance")
        points = measure_ic_series(spec, signals=sigs)
        assert points == [IcPoint(ts="batch", ic=information_coefficient(sigs))]

    def test_requires_signals(self):
        spec = SourceSpec.for_signal("ob_imbalance")
        with pytest.raises(ValueError):
            measure_ic_series(spec)

    def test_no_signals_returns_empty(self):
        points = measure_ic_series(SourceSpec.for_signal("x"), signals=[])
        assert points == []
