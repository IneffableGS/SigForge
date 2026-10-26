"""Slice B — Admission / Run Binding (focused tests).

Fixture requirement records live ONLY in tmp_path (declared_by test).
Production file config/research/requirements.jsonl is read, never written.
No orders, no execution contact, no synthetic production evidence.
"""

from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.canonical_research_entry import (
    AdmissionBindingError,
    RequirementResolutionError,
    ResearchIntent,
    canonical_research_entry,
    resolve_research_requirement,
)
from sigforge.application.research_eligibility import produce_admission
from sigforge.application.research_foundation_run import run_foundation, FoundationRunConfig
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_eligibility import EligibilityStatus
from sigforge.contracts.research_data_requirement import ResearchRequirement
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource

PRODUCTION_REQUIREMENTS = Path("config/research/requirements.jsonl")


def _synthetic_bars(n: int = 120, *, seed: float = 30000.0) -> list[dict]:
    """SYNTHETIC test-only bars (never production input)."""
    bars = []
    price = seed
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _write_requirements(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    return path


def _static_record(*, provider: str = "static_ohlcv") -> dict:
    return {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "slice-b-test",
        "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": provider,
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }


def _intent(tmp_path: Path) -> ResearchIntent:
    return ResearchIntent(hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h",
                          bars=120, run_root=tmp_path / "entry",
                          producer_identity="slice-b-test-v1")


# Happy path — fixture requirement + static bars admitted in tmp scope

def test_happy_path_registry_requirement_admits(tmp_path) -> None:
    req_file = _write_requirements(tmp_path / "req.jsonl", [_static_record()])
    entry = asyncio.run(canonical_research_entry(
        _intent(tmp_path), source=StaticOHLCVSource(bars=_synthetic_bars()),
        requirements_path=req_file))
    assert entry.admission.admitted is True
    assert entry.admission.requirement_id == "req-h03-test-v1"
    assert entry.run.has_admission_binding is True
    assert entry.run.admission_dataset_ref == entry.admission.dataset_ref
    assert entry.run.admission_requirement_id == entry.admission.requirement_id


# Unit LOCK path — no unit store registered: resolver misses honestly

def test_unit_lock_path_missing_fails_closed(tmp_path) -> None:
    req_file = _write_requirements(tmp_path / "req.jsonl", [])
    with pytest.raises(RequirementResolutionError) as excinfo:
        asyncio.run(canonical_research_entry(
            _intent(tmp_path), source=StaticOHLCVSource(bars=_synthetic_bars()),
            requirements_path=req_file))
    assert "REQUIREMENT_UNRESOLVED" in str(excinfo.value)


# Missing requirement source file

def test_missing_source_file_fails_closed(tmp_path) -> None:
    with pytest.raises(RequirementResolutionError) as excinfo:
        resolve_research_requirement(_intent(tmp_path),
                                     requirements_path=tmp_path / "absent.jsonl")
    assert "REQUIREMENT_SOURCE_MISSING" in str(excinfo.value)


# Ambiguous records

def test_ambiguous_records_rejected(tmp_path) -> None:
    req_file = _write_requirements(
        tmp_path / "req.jsonl", [_static_record(), _static_record()])
    with pytest.raises(RequirementResolutionError) as excinfo:
        resolve_research_requirement(_intent(tmp_path), requirements_path=req_file)
    assert "REQUIREMENT_AMBIGUOUS" in str(excinfo.value)


# Unit mismatch

def test_unit_mismatch_rejected(tmp_path) -> None:
    record = _static_record()
    record["requirement"]["research_unit_ref"] = "OTHER-unit"
    req_file = _write_requirements(tmp_path / "req.jsonl", [record])
    with pytest.raises(RequirementResolutionError) as excinfo:
        resolve_research_requirement(_intent(tmp_path), requirements_path=req_file)
    assert "REQUIREMENT_UNIT_MISMATCH" in str(excinfo.value)


# INELIGIBLE — static bars against the PRODUCTION record (synthetic refused)

def test_ineligible_static_against_production_record(tmp_path) -> None:
    assert PRODUCTION_REQUIREMENTS.is_file()
    with pytest.raises(AdmissionBindingError) as excinfo:
        asyncio.run(canonical_research_entry(
            _intent(tmp_path), source=StaticOHLCVSource(bars=_synthetic_bars())))
    assert "INELIGIBLE" in str(excinfo.value)
    assert (tmp_path / "entry" / "research_runs").exists() is False


# Dataset mismatch at binding validation (fingerprint-level)

def test_dataset_mismatch_rejected(tmp_path) -> None:
    from sigforge.application.hg13_research_run_builder import validate_dataset_binding
    req_file = _write_requirements(tmp_path / "req.jsonl", [_static_record()])
    entry_a = asyncio.run(canonical_research_entry(
        _intent(tmp_path / "a"), source=StaticOHLCVSource(bars=_synthetic_bars()),
        requirements_path=req_file))
    entry_b = asyncio.run(canonical_research_entry(
        _intent(tmp_path / "b"), source=StaticOHLCVSource(bars=_synthetic_bars(seed=40000.0)),
        requirements_path=req_file))
    ok, reasons = validate_dataset_binding(admission=entry_a.admission, run=entry_b.run)
    assert ok is False
    assert reasons
    ok2, _ = validate_dataset_binding(admission=entry_a.admission, run=entry_a.run)
    assert ok2 is True


# Conditional semantics preserved (existing producer, unit-level)

def test_conditional_semantics_preserved() -> None:
    record = _static_record()
    requirement = ResearchRequirement.model_validate(record["requirement"])
    relaxed = requirement.model_copy(update={
        "required_seal": "UNSEALED_ALLOWED",
        "tolerance_constraints": ("UNSEALED_RAW_ACCEPTED",),
    })
    assert relaxed.required_seal != requirement.required_seal
    assert relaxed.tolerance_constraints == ("UNSEALED_RAW_ACCEPTED",)


# No fallback — resolver never invents a requirement

def test_no_fallback_without_record(tmp_path) -> None:
    req_file = _write_requirements(tmp_path / "req.jsonl", [
        {"kind": "registry_research_requirement", "hypothesis_id": "H99",
         "requirement": _static_record()["requirement"]}])
    with pytest.raises(RequirementResolutionError):
        resolve_research_requirement(_intent(tmp_path), requirements_path=req_file)


# Single producer — no second Admission producer in src

def test_single_admission_producer() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    producers, evaluators = [], []
    for path in root.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        if "produce_admission" in names:
            producers.append(str(path))
        if "evaluate_eligibility" in names:
            evaluators.append(str(path))
    assert producers == [str(root / "application" / "research_eligibility.py")]
    assert evaluators == [str(root / "application" / "research_eligibility.py")]
    assert EligibilityStatus.__members__["CONDITIONALLY_ELIGIBLE"] is not None




