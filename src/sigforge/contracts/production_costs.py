"""Production cost-model constants shared by contracts and layer7.

Lives in contracts so ``contracts.economic_scenario`` does not import upward
into ``layer7_evolution`` (architecture_boundary rule). The production edge
hurdle ``PRODUCTION_MIN_EDGE_BPS`` stays in
``layer7_evolution.alpha.production_contract``, where the governance
config_invariant check reads it.
"""
from __future__ import annotations

PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0
