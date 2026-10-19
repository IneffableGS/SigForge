"""Documentation-invariant tests for the Pre-Discovery Amendment (PDA) mechanism.

Reads governance documents and the H-BBO-CD amendment artifacts only. No runtime
enforcement and no code path: these tests keep the approved PDA semantics
(admission immutability, single-field scope, one-time rule, active-spec
resolution, D/V independence, identity neutrality) from drifting.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GOVERNANCE = REPO_ROOT / "docs" / "governance"
UNIT = REPO_ROOT / "docs" / "research" / "H-BBO-CD-BTCUSDT-H6"

CONTRACT = GOVERNANCE / "2026-09-research-unit-admission-contract-v1.md"
SCHEMA = GOVERNANCE / "2026-09-research-unit-artifact-schema-v1.md"
ROADMAP = GOVERNANCE / "2026-09-sigforge-development-roadmap.md"
UNIT_CONTRACT = REPO_ROOT / "docs" / "research" / "2026-09-05-btc-only-current-data-contract-draft.md"

PREREG_V1 = UNIT / "preregistration.md"
PREREG_V2 = UNIT / "preregistration.v2.md"
ADMISSION = UNIT / "admission.json"
AMENDMENT = UNIT / "amendments" / "001-discovery-window.json"

OTHER_AMENDMENTS = sorted((UNIT / "amendments").glob("*.json"))


def _text(path: Path) -> str:
    assert path.is_file(), f"missing document: {path}"
    return path.read_text(encoding="utf-8")


def _flat(path: Path) -> str:
    return re.sub(r"\s+", " ", _text(path))


def _lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _amendment() -> dict:
    return json.loads(_text(AMENDMENT))


def _canonical_sha256(obj: dict, *, exclude: str) -> str:
    payload = {k: v for k, v in obj.items() if k != exclude}
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def test_original_admission_artifact_is_unchanged() -> None:
    admission = json.loads(_text(ADMISSION))
    assert admission["admission_sha256"] == _canonical_sha256(
        admission, exclude="admission_sha256"
    )


def test_original_preregistration_spec_hash_is_unchanged() -> None:
    admission = json.loads(_text(ADMISSION))
    assert admission["spec_sha256"] == _lf_sha256(PREREG_V1)
    assert _amendment()["spec_transition"]["supersedes_spec_sha256"] == _lf_sha256(PREREG_V1)


def test_amendment_is_approved_and_changes_only_the_discovery_window() -> None:
    amendment = _amendment()
    assert amendment["schema_version"] == "ru-amendment-v1"
    assert amendment["amendment_id"] == "PDA-001"
    assert amendment["field"] == "discovery_window_days"
    assert amendment["old_value"] == 60
    assert amendment["new_value"] == 30
    assert amendment["human_decision"] == "APPROVED"
    assert amendment["approver"]
    # Timestamp Removal Amendment (H03, human-approved): future canonical
    # governance no longer requires `decided_at_utc`. The PDA-001 historical
    # artifact retains its legacy `decided_at_utc` as frozen history only.
    assert amendment["decided_at_utc"]


def test_amendment_preconditions_are_satisfied() -> None:
    assert _amendment()["preconditions"] == {
        "admission_approved": True,
        "collector_running": False,
        "discovery_started": False,
        "hypothesis_absent": True,
        "lock_absent": True,
    }


def test_amendment_does_not_carry_out_of_scope_fields() -> None:
    forbidden = (
        "validation_window_days",
        "data_universe",
        "claim_boundary",
        "failure_condition",
        "budget",
        "oos_contract_ref",
        "hypothesis_family_id",
        "factor_family_ids",
        "strategy_logic_fingerprint",
        "research_timeframe",
        "strategy_timeframe",
        "classification",
    )
    amendment = _amendment()
    for key in forbidden:
        assert key not in amendment, f"{key} is outside PDA scope"
    assert amendment["amends"]["artifact"] == "admission.json"
    assert amendment["amends"]["admission_sha256"] == json.loads(_text(ADMISSION))[
        "admission_sha256"
    ]


def test_at_most_one_approved_amendment_exists() -> None:
    approved = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in OTHER_AMENDMENTS
        if json.loads(p.read_text(encoding="utf-8")).get("human_decision") == "APPROVED"
    ]
    assert len(approved) == 1
    assert _amendment()["amendment_id"] == "PDA-001"
    assert "At most **one APPROVED PDA per `research_unit_id`**" in _text(CONTRACT)


def test_hashes_are_canonical_and_consistent() -> None:
    amendment = _amendment()
    assert amendment["amendment_sha256"] == _canonical_sha256(
        amendment, exclude="amendment_sha256"
    )
    transition = amendment["spec_transition"]
    assert transition["active_spec_path"].endswith("preregistration.v2.md")
    assert transition["active_spec_sha256"] == _lf_sha256(PREREG_V2)
    assert transition["supersedes_spec_path"].endswith("preregistration.md")


def test_discovery_30_and_validation_60_are_independent() -> None:
    v2 = _flat(PREREG_V2)
    assert "planned Discovery : 30 clean UTC days" in v2
    assert "planned Validation: 60 clean UTC days post-LOCK" in v2
    assert _amendment()["new_value"] == 30
    contract = _flat(UNIT_CONTRACT)
    assert "PROPOSED_VALIDATION_CLEAN_DAYS = 60（HUMAN GATE REQUIRED）" in contract
    assert "Validation 60 clean UTC days" in contract


def test_research_unit_identity_is_unchanged_by_the_amendment() -> None:
    admission = json.loads(_text(ADMISSION))
    amendment = _amendment()
    assert admission["research_unit_id"] == "H-BBO-CD-BTCUSDT-H6"
    assert amendment["research_unit_id"] == admission["research_unit_id"]
    body = _flat(CONTRACT)
    assert "discovery_window_days is NOT a member of that set" in body
    assert (
        "identity_sha256 = sha256(canonical({hypothesis_family_id, factor_family_ids, "
        "strategy_logic_fingerprint, research_timeframe, strategy_timeframe}))" in body
    )


def test_active_spec_resolution_rule_is_documented() -> None:
    contract = _flat(CONTRACT)
    schema = _flat(SCHEMA)
    roadmap = _flat(ROADMAP)
    assert "no APPROVED amendment under <unit>/amendments/" in contract
    assert "active_spec_path / active_spec_sha256 is authoritative" in contract
    assert "no APPROVED amendment -> admission spec (prereg_spec_path / spec_sha256)" in schema
    assert "APPROVED amendment -> its active_spec_path / active_spec_sha256" in schema
    assert "PDA only before Discovery START" in roadmap
    assert "PDA max once per research_unit_id" in roadmap
    assert "PDA only changes the Discovery duration (discovery_window_days)" in roadmap


def test_timestamp_removal_amendment_future_canonical_has_no_decided_at_utc() -> None:
    """Timestamp Removal Amendment (H03, human-approved) canonical semantics.

    Future canonical governance must not require Human-supplied
    ``decided_at_utc``. The sole future formal recording timestamp is the
    system-generated ``recorded_at_utc``. Historical artifacts keep their
    legacy ``decided_at_utc`` frozen (no migration, no backfill).
    """
    contract = _flat(CONTRACT)
    schema = _flat(SCHEMA)
    template = _flat(GOVERNANCE / "h03" / "H03-human-decision-record-template.md")
    assert "recorded_at_utc" in contract
    assert "recorded_at_utc" in schema
    assert "SYSTEM-GENERATED" in contract
    # No future canonical template slot asks Human for decided_at_utc.
    assert "decided_at_utc:" not in template
    # Historical artifact still carries its frozen legacy timestamp field.
    assert _amendment()["decided_at_utc"]
