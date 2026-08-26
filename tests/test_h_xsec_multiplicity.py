"""Tests for the H-XSEC-4H multiplicity review helper (non-production)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load(name: str):
    path = Path(f"scripts/{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load("h_xsec_multiplicity")


def test_family_multiplicity_status_records_9_tests():
    status = mod.family_multiplicity_status(
        tests_conducted=9, primary_hypothesis_id="H-XSEC-4H"
    )
    assert status["tests_conducted"] == 9
    assert status["correction_required"] is True
    assert status["primary_hypothesis_id"] == "H-XSEC-4H"


def test_single_cell_cannot_be_upgraded_to_alpha_without_review():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=False,
    )
    assert level == "raw_cell_eligibility"
    assert "MULTIPLICITY_REVIEW_PENDING" in reasons
    assert mod.final_state(level) == "NOT_CERTIFIED"


def test_replication_eligible_after_review_but_not_certified():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=None,
    )
    assert level == "replication_eligibility"
    assert "REPLICATION_PENDING" in reasons
    assert mod.final_state(level) == "NOT_CERTIFIED"


def test_replication_fail_is_fail_closed():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=False,
    )
    assert level == "not_eligible"
    assert "REPLICATION_FAIL" in reasons
    assert mod.final_state(level) == "NOT_CERTIFIED"


def test_robustness_fail_is_fail_closed():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=True,
        robustness_ok=False,
    )
    assert level == "not_eligible"
    assert "ROBUSTNESS_FAIL" in reasons


def test_certified_candidate_requires_formal_evidence_path():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
        multiplicity_review_complete=True,
        replication_pass=True,
        robustness_ok=True,
        research_gate_ok=True,
        formal_certified_evidence=False,
    )
    assert level == "certification_eligibility"
    assert mod.final_state(level) == "CERTIFICATION_ELIGIBLE"
    assert "FORMAL_PRODUCTION_EVIDENCE_PATH_NOT_SATISFIED" in reasons


def test_pre_registration_integrity_mismatch_is_fail_closed():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k24-h24",
        family_id="H-XSEC-4H",
        mechanical_eligible=True,
        pre_registered_cells=9,
        reported_cells=8,  # hidden failure
        tests_conducted=9,
    )
    assert level == "not_eligible"
    assert any("PRE_REGISTRATION_INTEGRITY_FAIL" in r for r in reasons)


def test_mechanical_gate_fail_is_fail_closed():
    level, reasons = mod.evidence_level(
        cell_id="H-XSEC-4H-k6-h6",
        family_id="H-XSEC-4H",
        mechanical_eligible=False,
        pre_registered_cells=9,
        reported_cells=9,
        tests_conducted=9,
    )
    assert level == "not_eligible"
    assert "MECHANICAL_GATE_FAIL" in reasons


def test_real_discovery_metadata_consistent():
    import json

    results = json.loads(
        Path(
            "docs/audits/2026-08-27-h-xsec-official-evidence/discovery_results.json"
        ).read_text(encoding="utf-8")
    )
    meta = mod.build_review_metadata(
        cells=results["cells"],
        pre_registered_cells=9,
        family_id="H-XSEC-4H",
    )
    assert meta["reported_cells"] == 9
    assert meta["multiplicity"]["tests_conducted"] == 9
    assert meta["multiplicity"]["correction_required"] is True
    assert meta["raw_cell_eligible_ids"] == ["H-XSEC-4H-k24-h24"]
    assert meta["evidence_level"] == "replication_eligibility"
