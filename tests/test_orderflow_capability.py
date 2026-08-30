"""Offline TDD tests for the order-flow capability (no network)."""

from __future__ import annotations

import pandas as pd
import pytest

from sigforge.layer7_evolution.research.orderflow import (
    align_funding_to_bars,
    build_funding_manifest,
    build_oflow_bars,
    build_oflow_dataset_manifest,
    build_oflow_signals,
    build_manifest,
    fingerprint_of,
    orderflow_feature_series,
    read_funding,
    trailing_imbalance_mean,
    validate_funding,
    validate_aggtrades,
)
from sigforge.research_data import evidence as shared_evidence

# Golden fingerprint of the fixed literal manifest below (hard-coded; must
# never be regenerated to make the test pass).
GOLDEN_MANIFEST_FINGERPRINT = (
    "39aeb5eab3d4ed2769bd0e191d72741021912316bc5d73b72475a58e97e335b1"
)


def _df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "agg_trade_id": [1, 2, 3, 4],
            "price": [100.0, 100.1, 100.2, 100.3],
            "quantity": [1.0, 2.0, 3.0, 4.0],
            "first_trade_id": [1, 2, 3, 4],
            "last_trade_id": [1, 2, 3, 4],
            "event_time": [1000, 2000, 3000, 4000],
            "is_buyer_maker": [False, True, False, True],
        }
    )


def test_validation_ok() -> None:
    stats = validate_aggtrades(_df(), "x")
    assert stats["rows"] == 4
    assert stats["monotonic"] is True


def test_validation_fails_duplicates() -> None:
    df = _df()
    df["agg_trade_id"] = [1, 1, 2, 3]
    try:
        validate_aggtrades(df, "x")
        raise AssertionError("should have raised")
    except ValueError:
        pass


def test_validation_fails_nonmonotonic() -> None:
    df = _df()
    df["event_time"] = [1000, 3000, 2000, 4000]
    try:
        validate_aggtrades(df, "x")
        raise AssertionError("should have raised")
    except ValueError:
        pass


def test_features_causal_and_sign() -> None:
    # Trades at 1000(no buyer maker -> buy aggressor +1) and 2000(buyer maker -> sell -2).
    df = _df()
    bars = [1000, 2500, 5000]
    f = orderflow_feature_series(df, bars, k=12)
    assert f["signed_volume"][0] == 1.0
    assert f["signed_volume"][1] == -2.0  # bar[2500] includes trade id2 only
    assert f["imbalance"][1] == -1.0
    assert f["cvd"][1] == -1.0
    assert f["cvd"][2] == -2.0  # +1 -2 +3 -4
    # Adding a future trade must not change past bars.
    df2 = pd.concat([df, pd.DataFrame({
        "agg_trade_id": [5], "price": [9.0], "quantity": [99.0],
        "first_trade_id": [5], "last_trade_id": [5],
        "event_time": [999999], "is_buyer_maker": [False],
    })], ignore_index=True)
    f2 = orderflow_feature_series(df2, bars, k=12)
    assert f2["signed_volume"][1] == f["signed_volume"][1]


def test_missing_data_fail_closed() -> None:
    try:
        validate_aggtrades(pd.DataFrame(), "empty")
        raise AssertionError("should have raised")
    except ValueError:
        pass


def test_manifest_fingerprint_deterministic() -> None:
    m1 = {"symbols": {"BTCUSDT": {"2023-06-01": {"sha256": "a" * 64, "rows": 1}}}, "days": ["2023-06-01"]}
    assert fingerprint_of(m1) == fingerprint_of(dict(m1))
    assert len(fingerprint_of(m1)) == 64
    assert fingerprint_of(m1) == GOLDEN_MANIFEST_FINGERPRINT
    # Shared evidence helper must be byte-identical to the legacy implementation.
    assert shared_evidence.fingerprint_of(m1) == fingerprint_of(m1)
    assert shared_evidence.fingerprint_of(m1) == GOLDEN_MANIFEST_FINGERPRINT


def _funding_df() -> pd.DataFrame:
    grid = 28_800_000
    df = pd.DataFrame(
        {
            "calc_time": [grid + 8, 2 * grid + 12, 3 * grid],
            "funding_interval_hours": [8, 8, 8],
            "last_funding_rate": [0.0001, 0.0002, 0.0003],
        }
    )
    df["funding_time_ms"] = (df["calc_time"] // grid) * grid
    return df


def test_funding_validation_ok_and_grid() -> None:
    stats = validate_funding(_funding_df(), "x")
    assert stats["rows"] == 3
    assert stats["first_funding_ms"] == 28_800_000
    assert stats["last_funding_ms"] == 3 * 28_800_000


def test_funding_validation_fails_duplicate_or_off_grid() -> None:
    df = _funding_df()
    df["funding_time_ms"] = [28_800_000, 28_800_000, 3 * 28_800_000]
    with pytest.raises(ValueError):
        validate_funding(df, "dup")
    df = _funding_df()
    df["funding_time_ms"] = [28_800_001, 2 * 28_800_000, 3 * 28_800_000]
    with pytest.raises(ValueError):
        validate_funding(df, "offgrid")


def test_read_funding_zip_normalizes_grid(tmp_path) -> None:
    import zipfile

    csv_text = (
        "calc_time,funding_interval_hours,last_funding_rate\n"
        "28800008,8,0.00010000\n"
        "57600012,8,0.00020000\n"
    )
    zip_path = tmp_path / "BTCUSDT-fundingRate-2023-06.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("BTCUSDT-fundingRate-2023-06.csv", csv_text)
    df = read_funding(zip_path)
    assert df["funding_time_ms"].tolist() == [28_800_000, 57_600_000]
    assert df["last_funding_rate"].tolist() == [0.0001, 0.0002]
    assert validate_funding(df, "zip")["rows"] == 2


def test_build_funding_manifest(tmp_path) -> None:
    import zipfile

    csv_text = "calc_time,funding_interval_hours,last_funding_rate\n28800008,8,0.00010000\n"
    zdir = tmp_path / "zips" / "BTCUSDT"
    zdir.mkdir(parents=True)
    zip_path = zdir / "BTCUSDT-fundingRate-2023-06.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("BTCUSDT-fundingRate-2023-06.csv", csv_text)
    manifest = build_funding_manifest(["BTCUSDT"], ["2023-06"], tmp_path)
    assert manifest["total_rows"] == 1
    assert manifest["symbols"]["BTCUSDT"]["2023-06"]["rows"] == 1
    assert len(manifest["symbols"]["BTCUSDT"]["2023-06"]["sha256"]) == 64


def _aggtrades_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "agg_trade_id": [1, 2, 3, 4, 5],
            "price": [100.0, 100.1, 99.5, 101.0, 101.2],
            "quantity": [1.0, 2.0, 3.0, 4.0, 5.0],
            "first_trade_id": [1, 2, 3, 4, 5],
            "last_trade_id": [1, 2, 3, 4, 5],
            "event_time": [1000, 2000, 3000, 4000, 5000],
            "is_buyer_maker": [False, True, False, True, False],
        }
    )


def test_oflow_bars_construction() -> None:
    bars = build_oflow_bars(_aggtrades_df(), [1000, 2500, 6000, 10_000], bar_ms=1500)
    assert bars[0] is not None and bars[0]["timestamp"] == 1000
    assert bars[0]["open"] == 100.0 and bars[0]["close"] == 100.1
    assert bars[0]["high"] == 100.1 and bars[0]["low"] == 100.0
    assert bars[0]["volume"] == 3.0
    assert bars[1]["open"] == 99.5 and bars[1]["close"] == 99.5
    assert bars[1]["high"] == 99.5 and bars[1]["low"] == 99.5
    assert bars[2]["open"] == 101.0 and bars[2]["close"] == 101.2
    assert bars[2]["high"] == 101.2 and bars[2]["low"] == 101.0
    assert bars[3] is None  # empty bucket after idx advanced -> fail-closed signal


def test_align_funding_causal() -> None:
    rows = [
        {"funding_time_ms": 28_800_000, "funding_rate": 0.0001},
        {"funding_time_ms": 57_600_000, "funding_rate": 0.0002},
    ]
    aligned = align_funding_to_bars(rows, [28_800_000, 40_000_000, 57_600_000, 100_000_000])
    assert aligned == [0.0001, 0.0001, 0.0002, 0.0002]


def test_trailing_imbalance_causal() -> None:
    values = [0.1] * 30
    series = trailing_imbalance_mean(values, k=12)
    assert series[11] is None  # insufficient history (frozen convention)
    assert series[12] == pytest.approx(0.1)
    series2 = trailing_imbalance_mean(values + [999.0], k=12)
    assert series2[12] == series[12]  # future must not change past
    with_none = [0.1] * 12 + [None] * 10
    out = trailing_imbalance_mean(with_none, k=12)
    assert out[21] is None  # missing bar in window -> fail-closed


def test_oflow_signal_direction_and_tie_break() -> None:
    low = [0.1] * 30      # persistent low net-buy pressure
    high = [0.9] * 30     # persistent high net-buy pressure
    mid = [0.5] * 30
    imbs = {"A/USDT": low, "B/USDT": high, "C/USDT": mid}
    signals, skipped = build_oflow_signals(imbs, k=12, top_n=1)
    assert skipped == 12  # t=0..11 insufficient history -> no decisions
    t = 20
    assert signals["A/USDT"][t] == 1   # lowest pressure -> long
    assert signals["B/USDT"][t] == -1  # highest pressure -> short
    assert signals["C/USDT"][t] == 0


def test_oflow_signal_fail_closed_on_missing_symbol() -> None:
    imbs = {"A/USDT": [0.1] * 30, "B/USDT": [0.2] * 5 + [None] * 25}
    signals, skipped = build_oflow_signals(imbs, k=12, top_n=1)
    assert signals["A/USDT"][20] == 0  # B missing -> no decision emitted


def test_oflow_dataset_manifest_deterministic(tmp_path) -> None:
    import zipfile

    zdir = tmp_path / "zips" / "BTCUSDT"
    zdir.mkdir(parents=True)
    agg_path = zdir / "BTCUSDT-aggTrades-2023-06-01.zip"
    with zipfile.ZipFile(agg_path, "w") as zf:
        zf.writestr(
            "BTCUSDT-aggTrades-2023-06-01.csv",
            "1,100.0,1.0,1,1,1000,false\n2,100.1,2.0,2,2,2000,true\n",
        )
    fund_path = zdir / "BTCUSDT-fundingRate-2023-06.zip"
    with zipfile.ZipFile(fund_path, "w") as zf:
        zf.writestr(
            "BTCUSDT-fundingRate-2023-06.csv",
            "calc_time,funding_interval_hours,last_funding_rate\n28800008,8,0.00010000\n",
        )
    m1 = build_oflow_dataset_manifest(["BTCUSDT"], ["2023-06-01"], ["2023-06"], tmp_path)
    m2 = build_oflow_dataset_manifest(["BTCUSDT"], ["2023-06-01"], ["2023-06"], tmp_path)
    assert fingerprint_of(m1) == fingerprint_of(m2)
    assert m1["aggtrades"]["total_rows"] == 2
    assert m1["funding"]["total_rows"] == 1
