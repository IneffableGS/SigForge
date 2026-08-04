"""EP1 Phase 10 I4: R0 Data Readiness Gate tests (zero-write / BLOCK / PASS / auditability)."""
from __future__ import annotations

import pytest

from sigforge.layer2_factor.readiness import (
    MIN_IC_POINTS,
    MIN_SYMBOLS,
    MIN_VALID_TIMESTAMPS,
    run_r0_readiness_gate,
)
from sigforge.layer2_factor.store import FactorPanelStore


def _universe(symbols):
    return {"universe_version": "binance_spot_v1", "fingerprint": "973815b94920",
            "exchange": "binance", "testnet": False, "market_type": "spot",
            "symbols": list(symbols)}


def _seed_store(tmp_path, *, symbols, factor_ids=("ret_4h",)):
    store = FactorPanelStore(str(tmp_path / "factor.db"))
    for i, sym in enumerate(symbols):
        ts = f"2026-08-0{(i % 9) + 1}T00:00:00+00:00"
        store.upsert_factors(ts=ts, exchange="binance", symbol=sym,
                             factors={fid: 0.01 for fid in factor_ids}, tier="backfill")
        store.upsert_forward_returns(ts=ts, exchange="binance", symbol=sym,
                                     returns={"4h": 0.001})
    return store


class _Pt:
    def __init__(self, ts, ic):
        self.ts, self.ic = ts, ic


def _mock_points(n, monkeypatch):
    from datetime import datetime, timedelta, timezone
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    points = [
        _Pt((base + timedelta(hours=4 * i)).isoformat(), 0.01)
        for i in range(n)
    ]
    monkeypatch.setattr(
        "sigforge.layer2_factor.readiness.factor_ic_series_with_returns",
        lambda *a, **k: (points, []),
    )
    return points


def test_r0_pass_conditions(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(12)])
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS + 50, monkeypatch)
    report = run_r0_readiness_gate(store, universe=u, pit_evidence={})
    assert report["passed"] is True
    assert report["checks"]["universe_auditable"]
    assert report["checks"]["symbols_available_ge_10"]
    assert report["checks"]["ic_points_ge_200"]
    assert report["checks"]["pit_compliant"]


def test_r0_block_insufficient_symbols(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(5)])  # < 10
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS + 50, monkeypatch)
    report = run_r0_readiness_gate(store, universe=u, pit_evidence={})
    assert report["passed"] is False
    assert report["checks"]["symbols_available_ge_10"] is False


def test_r0_block_insufficient_ic_points(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(12)])
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS - 50, monkeypatch)  # < 200
    report = run_r0_readiness_gate(store, universe=u, pit_evidence={})
    assert report["passed"] is False
    assert report["checks"]["ic_points_ge_200"] is False


def test_r0_block_on_pit_violation(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(12)])
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS + 50, monkeypatch)
    report = run_r0_readiness_gate(
        store, universe=u, pit_evidence={"pit_violations": ["future_bar:BTC/USDT:2026-08-04"]})
    assert report["passed"] is False
    assert report["checks"]["pit_compliant"] is False


def test_r0_zero_alpha_write(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(12)])
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS + 50, monkeypatch)
    before = sorted(p.name for p in tmp_path.iterdir())
    run_r0_readiness_gate(store, universe=u, pit_evidence={})
    after = sorted(p.name for p in tmp_path.iterdir())
    # no new files (no evaluation/lifecycle/evidence artifacts created)
    assert before == after
    assert not (tmp_path / "eval.db").exists()
    assert not (tmp_path / "lifecycle.db").exists()


def test_r0_universe_auditable(tmp_path, monkeypatch):
    u = _universe(symbols=[f"SYM{i}/USDT" for i in range(12)])
    store = _seed_store(tmp_path, symbols=u["symbols"])
    _mock_points(MIN_IC_POINTS + 50, monkeypatch)
    report = run_r0_readiness_gate(store, universe=u, pit_evidence={})
    assert report["fingerprint"] == "973815b94920"
    assert report["testnet"] is False
    assert report["market_type"] == "spot"
