"""D-1 (2026-09-27) canonical IC point semantics — governance wording guard.

Human Decision **D-1 = APPROVED**:

    factor IC : 1 IC point = 1 valid panel timestamp
    signal IC : 1 IC point = 1 valid daily bucket
    sample_n  = number of valid IC observations (NOT a calendar-day count)
    sample_n_min = 200 means >= 200 valid IC observations

This file guards the *wording* of that decision in the governance documents.
The implementation semantics are already covered elsewhere and are NOT
re-tested here:

  factor  : tests/test_measurement_integrity.py (`sample_n == 8` for 8 panel timestamps,
            "one IC point per ts"); tests/test_factor_ic_series_with_returns.py
            (per-ts oracle parity)
  signal  : tests/test_mom1_falsifiability_contract.py (bucket key == bar date)
  sample_n: tests/test_measurement_integrity.py; alpha/claim_verdict.py -> len(ic_series)
"""

from __future__ import annotations

import re
from pathlib import Path

from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy

GOVERNANCE = Path(__file__).resolve().parents[2] / "docs" / "governance"
REGISTER = GOVERNANCE / "KNOWN-AMBIGUITIES.md"
HISTORICAL_AUDIT = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "audits"
    / "2026-09-14-amb-001-oos-contract-semantics-audit.md"
)
NORMATIVE = (
    GOVERNANCE / "2026-09-sigforge-development-roadmap.md",
    GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md",
    GOVERNANCE / "2026-09-research-qualification-and-planes.md",
)


def _flat(path: Path) -> str:
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


def test_register_carries_the_canonical_d1_statement() -> None:
    body = _flat(REGISTER)
    assert "Canonical IC Point Semantics (D-1, 2026-09-27)" in body
    assert "For factor IC: 1 IC point = 1 valid panel timestamp" in body
    assert "For signal IC: 1 IC point = 1 valid daily bucket" in body
    assert "Therefore sample_n_min = 200 means: >= 200 valid IC observations." in body
    assert "It does NOT intrinsically mean: >= 200 calendar days." in body


def test_normative_docs_reference_the_dual_path_semantics() -> None:
    for path in NORMATIVE:
        body = _flat(path)
        assert "valid IC observation" in body, path.name
        assert "valid panel timestamp" in body, path.name
        assert "valid daily bucket" in body, path.name
        # the retired single-path normative phrasing must be gone
        assert "minimum daily IC-point count" not in body, path.name


def test_thresholds_are_unchanged_by_d1() -> None:
    policy = ClaimPolicy()
    assert policy.sample_n_min == 200
    assert policy.min_oos_cycles == 3
    contract = _flat(GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md")
    assert "min_samples=200 = minimum valid IC-observation count per qualifying OOS cycle" in contract
    assert "min_oos_cycles=3 = minimum number of qualifying OOS cycles" in contract
    assert "Thresholds = UNCHANGED (35 / 200 / 3 / 1d)" in _flat(REGISTER)


def test_historical_audit_is_not_rewritten() -> None:
    """D-1 closes the ambiguity; it never edits the 2026-09-14 audit record."""
    body = _flat(HISTORICAL_AUDIT)
    assert "IC point = one daily bucket information coefficient over that day signals" in body
    assert ">= 600 days" in body
