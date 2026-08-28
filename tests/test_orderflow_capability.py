"""Offline TDD tests for the order-flow capability (no network)."""

from __future__ import annotations

import pandas as pd

from sigforge.layer7_evolution.research.orderflow import (
    build_manifest,
    fingerprint_of,
    orderflow_feature_series,
    validate_aggtrades,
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
