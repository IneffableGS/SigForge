"""Unit tests for canonical research dataset construction/validation."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.research_data.canonical import (
    CANONICAL_INTERVAL_MS,
    FUNDING_INTERVAL_MS,
    FROZEN_R3_FINGERPRINT,
    R3_ROOT,
    SYMBOLS_19,
    align_funding,
    build_dataset_integrity,
    build_common_grid,
    canonical_manifest,
    extract_funding_rows,
    fingerprint_of,
    r3_fingerprint_check,
    validate_canonical,
    write_canonical_dataset,
)
from sigforge.research_data.errors import CryptoHFTDataError, MissingDataError


def _bar(ts_ms: int, close: float = 100.0) -> OHLCVBar:
    return OHLCVBar(
        timestamp=ts_ms,
        open=99.0,
        high=101.0,
        low=98.0,
        close=close,
        volume=1000.0,
    )


def _grid(start_ms: int, bars: int) -> list[int]:
    return [start_ms + i * CANONICAL_INTERVAL_MS for i in range(bars)]


def test_common_grid_intersection() -> None:
    start = 1_775_923_200_000
    grid_full = _grid(start, 10)
    bars_a = [_bar(t) for t in grid_full]
    bars_b = [_bar(t) for t in grid_full if t != grid_full[5]]
    grid, aligned = build_common_grid(
        {"BTC": bars_a, "ETH": bars_b}, symbols=["BTC", "ETH"]
    )
    assert grid == [t for t in grid_full if t != grid_full[5]]
    assert len(aligned["ETH"]) == len(grid)


def test_extract_funding_rows_valid() -> None:
    boundary = 1_775_923_200_000
    frame = pd.DataFrame(
        {
            "next_funding_time": [boundary, boundary + 28_800_000, boundary + 28_800_000],
            "funding_rate": [0.0001, 0.0002, 0.0003],
        }
    )
    assert extract_funding_rows(frame, boundary) == (boundary, 0.0003)


def test_extract_funding_rows_missing_target() -> None:
    boundary = 1_775_923_200_000
    frame = pd.DataFrame({"next_funding_time": [boundary], "funding_rate": [0.0001]})
    with pytest.raises(MissingDataError):
        extract_funding_rows(frame, boundary)


def test_align_funding_latest_ts_le_bar() -> None:
    start = 1_775_923_200_000
    bars = [_bar(t) for t in _grid(start, 4)]  # 00,04,08,12 UTC
    funding = [(start, 0.0001), (start + 28_800_000, 0.0002)]  # 00, 08
    aligned = align_funding(bars, funding)
    assert aligned == [0.0001, 0.0001, 0.0002, 0.0002]


def test_manifest_shape_and_fingerprint_stable(tmp_path: Path) -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    funding = {s: [(start, 0.0001), (start + 28_800_000, 0.0002)] for s in ("BTC", "ETH")}
    kpaths = {s: tmp_path / f"{s}.csv" for s in ("BTC", "ETH")}
    fpaths = {s: tmp_path / f"{s}_f.csv" for s in ("BTC", "ETH")}
    for p in kpaths.values():
        p.write_bytes(b"x")
    for p in fpaths.values():
        p.write_bytes(b"y")
    manifest = canonical_manifest(
        dataset_name="test",
        timeframe="4h",
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        kline_paths=kpaths,
        funding_paths=fpaths,
        source={"provider": "test"},
        symbols=("BTC", "ETH"),
    )
    assert set(manifest) == {"dataset", "timeframe", "symbols", "funding", "source"}
    fp1 = fingerprint_of(manifest)
    fp2 = fingerprint_of(json.loads(json.dumps(manifest)))
    assert fp1 == fp2 and len(fp1) == 64


def test_validate_rejects_duplicate_bars() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 3)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    bars["BTC"] = [_bar(grid[0]), _bar(grid[0]), _bar(grid[1])]
    funding = {s: [(start, 0.0001)] for s in ("BTC", "ETH")}
    errors = validate_canonical(
        grid=grid, bars_by_symbol=bars, funding_by_symbol=funding, symbols=("BTC", "ETH")
    )
    assert any("not strictly increasing/unique" in e for e in errors)


def test_validate_rejects_gap_in_grid() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    bars["ETH"] = [b for b in bars["ETH"] if b.timestamp != grid[2]]
    funding = {s: [(start, 0.0001)] for s in ("BTC", "ETH")}
    errors = validate_canonical(
        grid=grid, bars_by_symbol=bars, funding_by_symbol=funding, symbols=("BTC", "ETH")
    )
    assert any("missing" in e for e in errors)


def test_validate_rejects_nonpositive_ohlcv() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 3)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    bars["BTC"][1] = OHLCVBar(
        timestamp=grid[1], open=0.0, high=1.0, low=0.0, close=1.0, volume=1.0
    )
    funding = {s: [(start, 0.0001)] for s in ("BTC", "ETH")}
    errors = validate_canonical(
        grid=grid, bars_by_symbol=bars, funding_by_symbol=funding, symbols=("BTC", "ETH")
    )
    assert any("nonpositive OHLCV" in e for e in errors)


def test_validate_rejects_funding_gap_early_bar() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    # funding starts 8h after first bar -> first two bars have no aligned rate
    funding = {s: [(start + 28_800_000, 0.0002)] for s in ("BTC", "ETH")}
    errors = validate_canonical(
        grid=grid, bars_by_symbol=bars, funding_by_symbol=funding, symbols=("BTC", "ETH")
    )
    assert any("funding alignment missing" in e for e in errors)


def test_validate_rejects_missing_internal_funding_boundary() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)  # bars at 00,04,08,12 UTC
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    # The old causal-only check accepted the later rows and silently used the
    # 00:00 rate at both the 08:00 and 12:00 bars.
    funding = {
        s: [(start, 0.0001), (start + 28_800_000 + FUNDING_INTERVAL_MS, 0.0002)]
        for s in ("BTC", "ETH")
    }
    errors = validate_canonical(
        grid=grid,
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        symbols=("BTC", "ETH"),
        expected_start_ms=start,
        expected_end_ms=grid[-1],
    )
    assert any("missing 1 required 8h funding boundaries" in e for e in errors)


def test_validate_rejects_out_of_bounds_common_grid() -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 3)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    funding = {
        s: [(start, 0.0001), (start + FUNDING_INTERVAL_MS, 0.0002)]
        for s in ("BTC", "ETH")
    }
    errors = validate_canonical(
        grid=grid,
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        symbols=("BTC", "ETH"),
        expected_start_ms=start,
        expected_end_ms=grid[-1] + CANONICAL_INTERVAL_MS,
    )
    assert any("actual grid end" in e for e in errors)


def test_write_canonical_roundtrip(tmp_path: Path) -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    funding = {s: [(start, 0.0001), (start + 28_800_000, 0.0002)] for s in ("BTC", "ETH")}
    fp = write_canonical_dataset(
        tmp_path / "canon",
        grid=grid,
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        source={"provider": "test"},
        symbols=("BTC", "ETH"),
    )
    stored = (tmp_path / "canon" / "fingerprint.txt").read_text(encoding="utf-8").strip()
    assert stored == fp
    assert (tmp_path / "canon" / "BTCUSDT-klines-4h.csv").exists()
    assert (tmp_path / "canon" / "funding" / "BTCUSDT.csv").exists()
    assert (tmp_path / "canon" / "manifest.json").exists()


def test_runtime_metadata_excluded_from_fingerprint(tmp_path: Path) -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 4)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    funding = {
        s: [(start, 0.0001), (start + FUNDING_INTERVAL_MS, 0.0002)]
        for s in ("BTC", "ETH")
    }
    objects = {f"{s}USDT": [f"x/{i}.parquet" for i in range(2)] for s in ("BTC", "ETH")}
    integrity = build_dataset_integrity(
        requested_start_ms=start,
        requested_end_ms=grid[-1],
        grid=grid,
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        funding_object_keys=objects,
        symbols=("BTC", "ETH"),
    )
    kwargs = dict(
        grid=grid,
        bars_by_symbol=bars,
        funding_by_symbol=funding,
        source={"provider": "test"},
        symbols=("BTC", "ETH"),
        expected_start_ms=start,
        expected_end_ms=grid[-1],
        integrity=integrity,
    )
    fp_a = write_canonical_dataset(
        tmp_path / "a",
        runtime_metadata={"built_at_utc": "2026-01-01T00:00:00Z"},
        **kwargs,
    )
    fp_b = write_canonical_dataset(
        tmp_path / "b",
        runtime_metadata={"built_at_utc": "2026-12-31T23:59:59Z"},
        **kwargs,
    )
    assert fp_a == fp_b
    ma = json.loads((tmp_path / "a" / "manifest.json").read_text())
    mb = json.loads((tmp_path / "b" / "manifest.json").read_text())
    assert ma["runtime"]["built_at_utc"] != mb["runtime"]["built_at_utc"]
    assert ma["integrity"]["requested_window_start_ms"] == start
    assert all(v["missing_boundary_count"] == 0 for v in ma["integrity"]["funding"].values())


def test_dest_guard_rejects_r3_window(tmp_path: Path) -> None:
    start = 1_775_923_200_000
    grid = _grid(start, 2)
    bars = {s: [_bar(t) for t in grid] for s in ("BTC", "ETH")}
    funding = {s: [(start, 0.0001)] for s in ("BTC", "ETH")}
    with pytest.raises(CryptoHFTDataError):
        write_canonical_dataset(
            Path("data/r3_window"),
            grid=grid,
            bars_by_symbol=bars,
            funding_by_symbol=funding,
            source={"provider": "test"},
            symbols=("BTC", "ETH"),
        )


@pytest.mark.skipif(
    not (R3_ROOT / "BTCUSDT-klines-4h.csv").exists(),
    reason="r3_window data not present locally",
)
def test_r3_fingerprint_unchanged() -> None:
    assert r3_fingerprint_check() == FROZEN_R3_FINGERPRINT


def test_no_production_imports() -> None:
    import sigforge.research_data.canonical as c
    import sigforge.research_data.cryptohftdata as chd_mod

    for module in (c, chd_mod):
        src = Path(module.__file__).read_text(encoding="utf-8")
        for forbidden in ("layer5_execution", "application.", "core.", "oms", "risk"):
            assert forbidden not in src, f"{module.__name__} references {forbidden}"


def test_symbols_19_exact() -> None:
    assert len(SYMBOLS_19) == 19
    assert set(SYMBOLS_19) == {
        "ADA", "APT", "ARB", "ATOM", "AVAX", "BCH", "BNB", "BTC", "DOGE", "DOT",
        "ETH", "LINK", "LTC", "NEAR", "OP", "SOL", "SUI", "UNI", "XRP",
    }
