"""Documentation-invariant tests for Research Unit identity / classification timing.

These tests read governance documents only. They add no runtime enforcement and
no code path: their purpose is to keep the documented declaration stages of
Research Unit identity (Tier 1 at admission, Tier 2 at LOCK) and of the R1-R5
classification (PENDING_IDENTITY at admission, FINAL at LOCK) from silently
drifting apart again. Two such contradictions were found by manual audit before
this test existed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GOVERNANCE = REPO_ROOT / "docs" / "governance"

CONTRACT_PATH = GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md"
SCHEMA_PATH = GOVERNANCE / "2026-09-research-unit-artifact-schema-v1.md"
PLANES_PATH = GOVERNANCE / "2026-09-research-qualification-and-planes.md"
ROADMAP_PATH = GOVERNANCE / "2026-09-sigforge-development-roadmap.md"

TIER2_KEYS = (
    "hypothesis_family_id",
    "factor_family_ids",
    "strategy_logic_fingerprint",
)


def _text(path: Path) -> str:
    assert path.is_file(), f"governance document missing: {path}"
    return path.read_text(encoding="utf-8")


def _flat(path: Path) -> str:
    """Document text with whitespace collapsed, for wording assertions."""
    return re.sub(r"\s+", " ", _text(path))


def _admission_template() -> dict:
    """Extract and parse the admission.json template block from the schema."""
    body = _text(SCHEMA_PATH)
    marker = "### 4.1 admission.json template"
    start = body.index(marker)
    fence_start = body.index("~~~", start)
    fence_end = body.index("~~~", fence_start + 3)
    block = body[fence_start + 3 : fence_end].strip()
    block = block.removeprefix("json").strip()
    return json.loads(block)


def test_admission_template_declares_boundary_only_stage() -> None:
    record = _admission_template()
    assert record["identity_state"] == "BOUNDARY_ONLY"
    assert record["classification_state"] == "PENDING_IDENTITY"
    assert record["lock_state"] == "NOT_LOCKED"


def test_admission_template_omits_tier2_identity_and_classification() -> None:
    record = _admission_template()
    for key in TIER2_KEYS + ("classification", "dataset_fingerprint", "evaluation_contract"):
        assert key not in record, f"{key} is a LOCK-stage field and must be absent at admission"


def test_admission_minimum_content_uses_classification_state() -> None:
    body = _text(CONTRACT_PATH)
    block_start = body.index("### 5.1 `admission.json` minimum content")
    block_end = body.index("Tier 2 identity fields", block_start)
    block = body[block_start:block_end]
    assert "classification_state      = PENDING_IDENTITY" in block
    assert "classification," not in block
    assert "identity_state            = BOUNDARY_ONLY" in block


def test_lock_contract_freezes_identity_and_classification_together() -> None:
    schema = _text(SCHEMA_PATH)
    lock_start = schema.index("## 5. lock.json")
    lock_end = schema.index("## 6. Instantiation rules", lock_start)
    lock_block = schema[lock_start:lock_end]
    assert 'identity_state      : "FROZEN"' in lock_block
    assert 'classification_state: "FINAL"' in lock_block
    assert "classification      : R1 / R2 / R3 / R4 / R5 derived result" in lock_block
    assert "identity_sha256" in lock_block and "lock_sha256" in lock_block


def test_two_human_gates_are_declared_and_distinct() -> None:
    body = _text(CONTRACT_PATH)
    assert "Human Gate A - ADMISSION" in body
    assert "Human Gate B - CLASSIFICATION / LOCK" in body
    assert "does NOT approve: the hypothesis identity triple" in body


def test_classification_is_derived_only_from_the_tier2_triple() -> None:
    body = _text(CONTRACT_PATH)
    assert "(hypothesis_family_id, factor_family_ids, strategy_logic_fingerprint)" in body
    assert "PRE-COMPARISON CONTEXT only" in body
    assert "never a classification value" in body


def test_downstream_artifacts_reference_lock_identity_only() -> None:
    contract = _flat(CONTRACT_PATH)
    planes = _flat(PLANES_PATH)
    roadmap = _flat(ROADMAP_PATH)
    assert "reference the **LOCK** identity through `lock_sha256` / `identity_sha256`" in contract
    assert "a Tier 1 boundary is never a substitute for a hypothesis identity" in contract
    assert "only the post-LOCK frozen identity (lock_sha256 / identity_sha256)" in planes
    assert "only the LOCKed identity (`lock_sha256` / `identity_sha256`)" in roadmap


@pytest.mark.parametrize(
    "needle",
    [
        "min_samples=200   = minimum valid IC-observation count per qualifying OOS cycle",
        "min_oos_cycles=3  = minimum number of qualifying OOS cycles",
    ],
)
def test_claim_plane_thresholds_stay_stated(needle: str) -> None:
    assert needle in _text(CONTRACT_PATH)


def test_certification_threshold_stays_stated() -> None:
    assert ">= 50   (existing certification evidence-chain requirement, unchanged)" in _text(
        PLANES_PATH
    )


def test_no_tier2_key_is_declared_inside_the_admission_json_block() -> None:
    """The admission JSON block must not name Tier 2 keys anywhere."""
    record = _admission_template()
    serialized = json.dumps(record, sort_keys=True)
    for key in TIER2_KEYS:
        assert key not in serialized
    assert not re.search(r'"classification"\s*:', serialized)
