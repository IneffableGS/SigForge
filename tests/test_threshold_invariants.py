"""K15: frozen threshold invariants are untouched by the consolidation.

DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015: 22 / 50 / 200 / 3 / 35 must never
move as a side effect of the Certification Authority consolidation.
"""

from __future__ import annotations

from sigforge.application.research_certification import DEFAULT_MIN_SAMPLES
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy

_CLAIM_POLICY = ClaimPolicy()
CLAIM_SAMPLE_N_MIN = _CLAIM_POLICY.sample_n_min
CLAIM_MIN_OOS_CYCLES = _CLAIM_POLICY.min_oos_cycles
from sigforge.layer7_evolution.alpha.oos_split import OOS_WINDOW_DAYS
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)


def test_production_edge_threshold_unchanged() -> None:
    assert PRODUCTION_MIN_EDGE_BPS == 22.0
    assert PRODUCTION_CONSERVATIVE_TCA_BPS == 17.0


def test_certification_sample_floor_unchanged() -> None:
    assert DEFAULT_MIN_SAMPLES == 50


def test_claim_plane_thresholds_unchanged() -> None:
    assert CLAIM_SAMPLE_N_MIN == 200
    assert CLAIM_MIN_OOS_CYCLES == 3


def test_legacy_oos_window_unchanged() -> None:
    assert OOS_WINDOW_DAYS == 35
