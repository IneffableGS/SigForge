"""Research-only tests for basis dataset builder (no production imports)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "scripts/research/basis_dataset.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("basis_dataset", MODULE)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _kline(open_ms: int, close: float) -> dict:
    return {
        "timestamp_utc": pd.Timestamp(open_ms, unit="ms", tz="UTC").isoformat(),
        "open": close - 0.1,
        "high": close + 0.2,
        "low": close - 0.3,
        "close": close,
        "volume": 10.0,
        "quote_volume": 1000.0,
        "trade_count": 100,
        "open_time_ms": open_ms,
        "close_time_ms": open_ms + 3_599_999,
    }


def _frame(symbol: str, base_ms: int, closes: list[float]) -> pd.DataFrame:
    rows = [_kline(base_ms + i * 3_600_000, c) for i, c in enumerate(closes)]
    df = pd.DataFrame(rows)
    df["dt"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df["symbol"] = symbol
    return df


def test_alignment_computes_basis_and_rejects_missing_side(tmp_path) -> None:
    mod = _load_module()
    base = 1_600_000_000_000
    spot = _frame("BTCUSDT", base, [100.0, 101.0])
    perp = _frame("BTCUSDT", base, [101.0, 103.0])
    # drop perp second row -> alignment should keep only common open times
    perp = perp.iloc[[0]]
    out = mod.align_basis(spot, perp)
    assert list(out["open_time_ms"]) == [base]
    assert out.iloc[0]["basis_pct"] == 101.0 / 100.0 - 1
    assert out.iloc[0]["basis_abs"] == 1.0


def test_missing_counts_are_reported_separately(tmp_path) -> None:
    mod = _load_module()
    base = 1_600_000_000_000
    spot = _frame("BTCUSDT", base, [100.0, 101.0])
    perp = _frame("BTCUSDT", base, [101.0, 103.0, 104.0])
    counts = mod.missing_counts(spot, perp)
    assert counts["spot_missing_rows"] == 1
    assert counts["perp_missing_rows"] == 0


def test_duplicate_and_fingerprint_reproducibility(tmp_path) -> None:
    mod = _load_module()
    base = 1_600_000_000_000
    spot = _frame("BTCUSDT", base, [100.0, 101.0])
    perp = _frame("BTCUSDT", base, [101.0, 103.0])
    out = mod.align_basis(spot, perp)
    fp1 = mod.dataset_fingerprint(out)
    fp2 = mod.dataset_fingerprint(out)
    assert fp1 == fp2
    assert len(fp1) == 64


def test_fingerprint_changes_on_price_change() -> None:
    mod = _load_module()
    base = 1_600_000_000_000
    spot = _frame("BTCUSDT", base, [100.0])
    perp = _frame("BTCUSDT", base, [101.0])
    changed = perp.copy()
    changed.loc[0, "close"] = 102.0
    fp1 = mod.dataset_fingerprint(mod.align_basis(spot, perp))
    fp2 = mod.dataset_fingerprint(mod.align_basis(spot, changed))
    assert fp1 != fp2
