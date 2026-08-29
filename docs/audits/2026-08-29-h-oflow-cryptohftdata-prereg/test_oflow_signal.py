"""Frozen-semantics unit tests for H-OFLOW-CHD-2026-08-R1 signal construction.

Mirrors the LIQX/VOLX prereg test pattern: no network, no OOS evaluation.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve()
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer7_evolution.research.orderflow import (  # noqa: E402
    build_oflow_signals,
    orderflow_feature_series,
    trailing_imbalance_mean,
)


def test_feature_series_sign_convention() -> None:
    # is_buyer_maker=False -> buyer aggressor (+qty); True -> seller aggressor (-qty).
    df = pd.DataFrame(
        {
            "agg_trade_id": [1, 2],
            "price": [100.0, 100.1],
            "quantity": [1.0, 2.0],
            "first_trade_id": [1, 2],
            "last_trade_id": [1, 2],
            "event_time": [1000, 2000],
            "is_buyer_maker": [False, True],
        }
    )
    f = orderflow_feature_series(df, [1000, 2500], k=12)
    assert f["signed_volume"][0] == pytest.approx(1.0)
    assert f["signed_volume"][1] == pytest.approx(-2.0)
    assert f["imbalance"][1] == pytest.approx(-1.0)


def test_trailing_imbalance_causal_and_history() -> None:
    values = [0.1] * 30
    series = trailing_imbalance_mean(values, k=12)
    assert series[11] is None  # frozen convention: t < k -> insufficient history
    assert series[12] == pytest.approx(0.1)
    series2 = trailing_imbalance_mean(values + [999.0], k=12)
    assert series2[12] == series[12]  # future bars must not change past values
    with_none = [0.1] * 12 + [None] * 10
    out = trailing_imbalance_mean(with_none, k=12)
    assert out[21] is None  # missing window -> fail-closed


def test_oflow_signal_direction_and_tie_break() -> None:
    low = [0.1] * 30   # persistent low net-buy pressure
    high = [0.9] * 30  # persistent high net-buy pressure
    mid = [0.5] * 30
    signals, skipped = build_oflow_signals(
        {"A/USDT": low, "B/USDT": high, "C/USDT": mid}, k=12, top_n=1
    )
    assert skipped == 12
    t = 20
    assert signals["A/USDT"][t] == 1   # lowest pressure -> long
    assert signals["B/USDT"][t] == -1  # highest pressure -> short
    assert signals["C/USDT"][t] == 0


def test_oflow_signal_lexical_tie_break_deterministic() -> None:
    same = [0.4] * 30
    signals, _ = build_oflow_signals(
        {"B/USDT": same, "A/USDT": same, "C/USDT": same}, k=12, top_n=1
    )
    t = 20
    assert signals["A/USDT"][t] == 1   # lexicographically first -> bottom-3 long
    assert signals["C/USDT"][t] == -1  # lexicographically last -> top-3 short
    assert signals["B/USDT"][t] == 0


def test_oflow_signal_fail_closed_on_missing_symbol() -> None:
    imbs = {"A/USDT": [0.1] * 30, "B/USDT": [0.2] * 5 + [None] * 25}
    signals, _ = build_oflow_signals(imbs, k=12, top_n=1)
    assert signals["A/USDT"][20] == 0  # B missing -> no decision emitted


def test_no_oos_evaluation_performed() -> None:
    # This milestone must not import or execute any evaluation machinery.
    assert "sigforge.layer7_evolution.research.evaluator" not in sys.modules
    assert "sigforge.layer7_evolution.research.wave2b" not in sys.modules
