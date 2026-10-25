"""Research-only tests for basis/carry pre-registered cells."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from tests.conftest import requires_local_data

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "scripts/research/basis_carry_alpha.py"


def _mod():
    spec = importlib.util.spec_from_file_location("basis_carry_alpha", MOD)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(m)
    return m


def _row(open_ms: int, basis: float) -> dict:
    return {
        "symbol": "BTCUSDT",
        "open_time_ms": open_ms,
        "close_time_ms": open_ms + 3_599_999,
        "close_spot": 100.0,
        "close_perp": 100.0 * (1 + basis),
        "basis_pct": basis,
        "dt": pd.Timestamp(open_ms, unit="ms", tz="UTC"),
    }


@requires_local_data("data/basis_research/normalized_basis_1h_common.csv")
def test_fingerprint_verifier() -> None:
    m = _mod()
    assert m.verify_fingerprint("bad") is False


def test_funding_alignment_strict_before_close() -> None:
    m = _mod()
    close_ms = 1_600_000_000_000 + 3_599_999
    funding = pd.DataFrame(
        {"funding_time_ms": [close_ms - 1000, close_ms + 1], "funding_rate": [0.0001, 0.9]}
    )
    rate = m.latest_funding_before(funding, close_ms)
    assert rate == 0.0001


def test_zscore_extremes_fixed_threshold() -> None:
    m = _mod()
    basis = pd.Series([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.1])
    z = m.rolling_z(basis, window=6)
    tail = m.extreme_tail(z)
    assert tail.iloc[-1] == "pos"
    assert tail.iloc[:6].eq("none").all()


def test_future_change_direction() -> None:
    m = _mod()
    basis = pd.Series([0.01, 0.005, 0.0])
    out = m.future_change(basis, horizon=1)
    assert out.iloc[0] == -0.005
