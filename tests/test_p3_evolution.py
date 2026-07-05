from __future__ import annotations

import math

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.training.snapshot_features import build_ml_features
from sigforge.layer2_graph.defi_graph import defi_systemic_score
from sigforge.layer2_graph.features import (
    GRAPH_FACTOR_IDS,
    GRAPH_ML_FEATURE_NAMES,
    apply_graph_factors_to_panel,
    compute_graph_factors,
    compute_graph_ml_features,
)
from sigforge.layer2_graph.message_pass import neighbor_momentum
from sigforge.layer2_graph.panel_graph import correlation_matrix, lead_lag_score, pearson, simple_returns


def _synthetic_closes(start: float, drift: float, n: int = 40) -> list[float]:
    out = [start]
    for i in range(1, n):
        out.append(out[-1] * (1.0 + drift + 0.001 * math.sin(i / 3.0)))
    return out


def test_pearson_and_correlation_matrix():
    a = _synthetic_closes(100.0, 0.002)
    b = _synthetic_closes(100.0, 0.002)
    assert pearson(simple_returns(a), simple_returns(b)) is not None
    matrix = correlation_matrix({"A": a, "B": b}, lookback=20)
    assert matrix["A"]["B"] > 0.9


def test_lead_lag_positive_when_anchor_leads():
    anchor = _synthetic_closes(100.0, 0.003)
    lagged = [anchor[0]] + anchor[:-1]
    score = lead_lag_score(anchor, lagged, max_lag=2)
    assert score > 0.3


def test_neighbor_momentum():
    mom = {"BTC/USDT": 0.05, "ETH/USDT": 0.02, "SOL/USDT": 0.04}
    corr = {"ETH/USDT": {"BTC/USDT": 0.8, "SOL/USDT": 0.6}, "SOL/USDT": {"BTC/USDT": 0.7, "ETH/USDT": 0.6}}
    val = neighbor_momentum("ETH/USDT", corr["ETH/USDT"], mom)
    assert val is not None
    assert val > 0


def test_defi_systemic_score():
    defi = {
        "chains": {
            "eth": {"tvl_change_7d_pct": -8.0},
            "sol": {"tvl_change_7d_pct": -5.0},
        }
    }
    score = defi_systemic_score(defi)
    assert score > 0


def test_compute_graph_factors_panel():
    btc = _synthetic_closes(50000.0, 0.001)
    eth = _synthetic_closes(3000.0, 0.0012)
    sol = _synthetic_closes(100.0, 0.0008)
    panel: dict[str, dict[str, float]] = {}
    apply_graph_factors_to_panel(
        panel,
        {"BTC/USDT": btc, "ETH/USDT": eth, "SOL/USDT": sol},
        anchor_symbol="BTC/USDT",
        lookback=20,
    )
    assert set(panel["ETH/USDT"]) & set(GRAPH_FACTOR_IDS)
    assert "btc_corr_7d" in panel["ETH/USDT"]
    assert panel["BTC/USDT"]["btc_lead_lag"] == 0.0


def test_graph_ml_features_from_metadata():
    snap = MarketSnapshot(
        symbol="ETH/USDT",
        metadata={
            "graph_features": {
                "btc_corr_7d": 0.72,
                "btc_lead_lag": 0.15,
                "graph_neighbor_mom": 0.03,
                "defi_systemic_score": 0.2,
            }
        },
    )
    names = ["return_1d"] + GRAPH_ML_FEATURE_NAMES
    feats = build_ml_features(snap, names)
    assert feats["graph_btc_corr"] == 0.72
    assert feats["graph_defi_systemic"] == 0.2
    assert compute_graph_ml_features(snap.metadata)["graph_lead_lag"] == 0.15


def test_factor_registry_graph_set():
    from sigforge.layer2_factor.registry import FACTOR_SETS, factor_ids_for_sets

    assert "graph" in FACTOR_SETS
    ids = factor_ids_for_sets(["graph"])
    assert "btc_corr_7d" in ids
    assert "defi_systemic_score" in ids


def test_feature_names_for_graph():
    from sigforge.layer2_forecast.training.dataset import feature_names_for

    names = feature_names_for("extended", graph_features=True)
    assert "graph_btc_corr" in names
    assert len(names) > len(feature_names_for("extended"))
