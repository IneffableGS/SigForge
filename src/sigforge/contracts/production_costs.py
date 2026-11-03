"""Production cost-model constants shared by contracts and layer7.

Lives in contracts so ``contracts.economic_scenario`` does not import upward
into ``layer7_evolution`` (architecture_boundary rule). The production edge
hurdle ``PRODUCTION_MIN_EDGE_BPS`` stays in
``layer7_evolution.alpha.production_contract``, where the governance
config_invariant check reads it.
"""
from __future__ import annotations

PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0

# Largest single-order notional at which the 17 bps round trip is measured to
# hold for every universe symbol (OI-06, 2026-11-03: quote replay over 155 h and
# Data Vision depth curves; p90 <= 16.6 bps at 1 000 USDT, but ATOM 20.9 / POL
# 17.2 bps at 10 000 USDT and most alts 19-56 bps at 100 000 USDT). Live per-order
# caps above this need a new measurement first
# (tests/test_production_cost_envelope.py guards the configured caps).
PRODUCTION_CONSERVATIVE_TCA_VALIDATED_ORDER_NOTIONAL_USDT = 1_000.0
