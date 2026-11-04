from __future__ import annotations

# Re-exported: defined in contracts so contracts never imports layer7.
from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS  # noqa: F401

PRODUCTION_MIN_EDGE_BPS = 22.0

# Per-trade edge buffer of the layered certification standard (2026-11-04, CHG-2026-11-012):
# 22 was derived as 17 bps conservative round-trip cost + 5 bps buffer, i.e. a per-trade
# *gross* requirement. A trade's expected net edge (after its measured or conservative
# cost) must clear this buffer; it is derived, never a second literal.
PRODUCTION_EDGE_BUFFER_BPS = PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS

# HG-04 (Human Gate, APPROVED): the Certification-stage economic evidence type.
# A declared *string identity* only -- it carries no threshold, no numeric
# semantics and no edge derivation. The authoritative economic gate stays
# ``PRODUCTION_MIN_EDGE_BPS`` / ``DEFAULT_MIN_SAMPLES`` (unchanged).
DIRECTIONAL_TRADE_EDGE = "DIRECTIONAL_TRADE_EDGE"

