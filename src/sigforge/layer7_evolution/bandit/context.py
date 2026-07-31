from __future__ import annotations

from typing import Protocol

import numpy as np

_REGIME_ORDER = ("trend", "range", "volatile")
_ORDERBOOK_ORDER = ("imbalance", "spread", "depth", "sweep", "microprice_drift")
CONTEXT_DIM = len(_REGIME_ORDER) + len(_ORDERBOOK_ORDER) + 3  # +vol +liq +bias


class ContextProvider(Protocol):
    def build(self, snapshot) -> np.ndarray: ...


class ContextV1Provider:
    """Regime v2 + orderbook + basic vol/liquidity. Missing -> zeros (never raise)."""

    def build(self, snapshot) -> np.ndarray:
        meta = getattr(snapshot, "metadata", {}) or {}
        regime = meta.get("regime_v2", {}) or {}
        ob = meta.get("orderbook", {}) or {}
        vec = np.zeros(CONTEXT_DIM, dtype=float)
        for i, k in enumerate(_REGIME_ORDER):
            vec[i] = float(regime.get(k, 0.0))
        off = len(_REGIME_ORDER)
        for j, k in enumerate(_ORDERBOOK_ORDER):
            vec[off + j] = float(ob.get(k, 0.0))
        off += len(_ORDERBOOK_ORDER)
        vec[off] = float(meta.get("volatility", 0.0))
        vec[off + 1] = float(meta.get("liquidity", 0.0))
        vec[off + 2] = float(meta.get("bias", 0.0))
        return vec