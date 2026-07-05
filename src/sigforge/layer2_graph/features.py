from __future__ import annotations

from sigforge.layer2_graph.defi_graph import defi_systemic_score
from sigforge.layer2_graph.message_pass import neighbor_momentum
from sigforge.layer2_graph.panel_graph import correlation_matrix, lead_lag_score, pearson, simple_returns

GRAPH_FACTOR_IDS = [
    "btc_corr_7d",
    "btc_lead_lag",
    "graph_neighbor_mom",
    "defi_systemic_score",
]

GRAPH_ML_FEATURE_NAMES = [
    "graph_btc_corr",
    "graph_lead_lag",
    "graph_neighbor_mom",
    "graph_defi_systemic",
]


def compute_graph_factors(
    symbol: str,
    closes: list[float],
    *,
    symbol_closes: dict[str, list[float]],
    anchor_symbol: str = "BTC/USDT",
    lookback: int = 24,
    lead_lag_max: int = 3,
    defi: dict | None = None,
) -> dict[str, float]:
    """Cross-section graph factors for one symbol (Phase 1–3)."""
    if len(closes) < 5 or len(symbol_closes) < 2:
        return {}

    matrix = correlation_matrix(symbol_closes, lookback=lookback)
    anchor_key = anchor_symbol
    anchor_closes = symbol_closes.get(anchor_key)
    if anchor_closes is None:
        for sym, series in symbol_closes.items():
            if sym.startswith("BTC/"):
                anchor_key = sym
                anchor_closes = series
                break
    sym_rets = simple_returns(closes)
    out: dict[str, float] = {}

    if anchor_closes and symbol in matrix and anchor_key in matrix.get(symbol, {}):
        out["btc_corr_7d"] = float(matrix[symbol][anchor_key])
    elif anchor_closes:
        corr = pearson(simple_returns(anchor_closes), sym_rets)
        if corr is not None:
            out["btc_corr_7d"] = corr

    if anchor_closes and symbol != anchor_key:
        out["btc_lead_lag"] = lead_lag_score(anchor_closes, closes, max_lag=lead_lag_max)
    else:
        out["btc_lead_lag"] = 0.0

    mom_map = {
        sym: _momentum(closes_s, lookback)
        for sym, closes_s in symbol_closes.items()
        if len(closes_s) >= lookback + 1
    }
    neighbor = neighbor_momentum(symbol, matrix.get(symbol, {}), mom_map)
    if neighbor is not None:
        out["graph_neighbor_mom"] = neighbor

    if defi:
        out["defi_systemic_score"] = defi_systemic_score(defi)

    return out


def compute_graph_ml_features(metadata: dict) -> dict[str, float]:
    """Read graph features attached to snapshot metadata for ML inference."""
    raw = metadata.get("graph_features") or {}
    if not isinstance(raw, dict):
        return {name: 0.0 for name in GRAPH_ML_FEATURE_NAMES}
    return {
        "graph_btc_corr": float(raw.get("btc_corr_7d", raw.get("graph_btc_corr", 0.0)) or 0.0),
        "graph_lead_lag": float(raw.get("btc_lead_lag", raw.get("graph_lead_lag", 0.0)) or 0.0),
        "graph_neighbor_mom": float(raw.get("graph_neighbor_mom", 0.0) or 0.0),
        "graph_defi_systemic": float(raw.get("defi_systemic_score", raw.get("graph_defi_systemic", 0.0)) or 0.0),
    }


def apply_graph_factors_to_panel(
    panel: dict[str, dict[str, float]],
    symbol_closes: dict[str, list[float]],
    *,
    anchor_symbol: str = "BTC/USDT",
    lookback: int = 24,
    lead_lag_max: int = 3,
    defi_by_symbol: dict[str, dict] | None = None,
) -> None:
    for symbol, closes in symbol_closes.items():
        feats = compute_graph_factors(
            symbol,
            closes,
            symbol_closes=symbol_closes,
            anchor_symbol=anchor_symbol,
            lookback=lookback,
            lead_lag_max=lead_lag_max,
            defi=(defi_by_symbol or {}).get(symbol),
        )
        if feats:
            panel.setdefault(symbol, {}).update(feats)


def _momentum(closes: list[float], window: int) -> float:
    if len(closes) <= window or closes[-window - 1] == 0:
        return 0.0
    return closes[-1] / closes[-window - 1] - 1.0
