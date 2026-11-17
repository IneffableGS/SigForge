"""Confirmatory test registry: the DSR number of trials of the layered certification standard."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_EDGE_BUFFER_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)
from sigforge.layer7_evolution.research.confirmatory_registry import (
    DEFAULT_PATH,
    ConfirmatoryRegistryError,
    confirmatory_test_count,
    load_confirmatory_tests,
)

ROOT = Path(__file__).resolve().parents[1]


def test_repo_registry_counts_twenty_two_entries():
    # + HO-FUNDING-7D, HO-TAKER-4H (2026-11-04); S3-FUNDCARRY-1W, S4-NEWPERP-FADE, S3B-OICROWD-1W (2026-11-05);
    # STUDY-DIVREV-1M (2026-11-13)
    assert confirmatory_test_count() == 22


def test_every_evidence_ref_exists():
    data = json.loads((ROOT / DEFAULT_PATH).read_text(encoding="utf-8"))
    missing = [e["evidence_ref"] for e in data["entries"] if not (ROOT / e["evidence_ref"]).exists()]
    assert missing == []


def _write(tmp_path, entries):
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return path


def test_duplicates_are_rejected(tmp_path):
    entry = {"unit_id": "U", "evidence_ref": "README.md"}
    with pytest.raises(ConfirmatoryRegistryError):
        confirmatory_test_count(_write(tmp_path, [entry, entry]), root=ROOT)


def test_missing_evidence_is_rejected(tmp_path):
    with pytest.raises(ConfirmatoryRegistryError):
        confirmatory_test_count(_write(tmp_path, [{"unit_id": "U", "evidence_ref": "no/such/file"}]), root=ROOT)


def test_unreadable_registry_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(ConfirmatoryRegistryError):
        confirmatory_test_count(bad, root=ROOT)
    with pytest.raises(ConfirmatoryRegistryError):
        confirmatory_test_count(tmp_path / "absent.json", root=ROOT)


def test_edge_buffer_is_derived_not_a_new_literal():
    from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS

    assert PRODUCTION_EDGE_BUFFER_BPS == PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS == 5.0
    source = (ROOT / "src/sigforge/layer7_evolution/alpha/production_contract.py").read_text(encoding="utf-8")
    assert "PRODUCTION_EDGE_BUFFER_BPS = PRODUCTION_MIN_EDGE_BPS - PRODUCTION_CONSERVATIVE_TCA_BPS" in source


def test_load_returns_the_validated_entries_and_the_uncounted_units():
    registry = load_confirmatory_tests()
    assert len(registry["entries"]) == confirmatory_test_count()
    assert registry["entries"][0]["unit_id"] == "H-XSEC-4H"
    assert {"unit_id", "reason"} <= set(registry["not_counted"][0])


def test_load_applies_the_same_fail_closed_rules(tmp_path):
    entry = {"unit_id": "U", "evidence_ref": str(DEFAULT_PATH)}
    with pytest.raises(ConfirmatoryRegistryError):
        load_confirmatory_tests(_write(tmp_path, [entry, entry]), root=ROOT)
