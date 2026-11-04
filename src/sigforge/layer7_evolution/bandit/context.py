from __future__ import annotations

# Layout of the context vectors stored in historical bandit_settled / bandit_state
# records: regime (3) + orderbook (5) + volatility, liquidity, bias. The runtime
# context provider was removed with the recorder (HG-EVOLVE-1103 D5, OI-45).
_REGIME_ORDER = ("trend", "range", "volatile")
_ORDERBOOK_ORDER = ("imbalance", "spread", "depth", "sweep", "microprice_drift")
CONTEXT_DIM = len(_REGIME_ORDER) + len(_ORDERBOOK_ORDER) + 3  # +vol +liq +bias
