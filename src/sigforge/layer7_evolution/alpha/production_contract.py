from __future__ import annotations

PRODUCTION_MIN_EDGE_BPS = 22.0
PRODUCTION_CONSERVATIVE_TCA_BPS = 17.0

# HG-04 (Human Gate, APPROVED): the Certification-stage economic evidence type.
# A declared *string identity* only -- it carries no threshold, no numeric
# semantics and no edge derivation. The authoritative economic gate stays
# ``PRODUCTION_MIN_EDGE_BPS`` / ``DEFAULT_MIN_SAMPLES`` (unchanged).
DIRECTIONAL_TRADE_EDGE = "DIRECTIONAL_TRADE_EDGE"

