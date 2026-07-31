import numpy as np
from sigforge.layer7_evolution.bandit.context import ContextV1Provider, CONTEXT_DIM


class _Snap:
    def __init__(self, meta):
        self.metadata = meta


def test_context_dim_and_order():
    p = ContextV1Provider()
    snap = _Snap({
        "regime_v2": {"trend": 0.6, "range": 0.3, "volatile": 0.1},
        "orderbook": {"imbalance": 0.2, "spread": 0.1, "depth": 0.5,
                      "sweep": 0.0, "microprice_drift": -0.1},
        "volatility": 0.04,
        "liquidity": 0.8,
    })
    vec = p.build(snap)
    assert vec.shape == (CONTEXT_DIM,)
    assert CONTEXT_DIM == 11
    np.testing.assert_allclose(vec[:3], [0.6, 0.3, 0.1])


def test_context_missing_metadata_degrades_to_zeros():
    p = ContextV1Provider()
    vec = p.build(_Snap({}))
    assert vec.shape == (CONTEXT_DIM,)
    assert np.count_nonzero(vec) == 0