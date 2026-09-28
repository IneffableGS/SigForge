"""Slice C — Measurement -> ResearchEvidence (focused Tests 1-10).

Static bars are SYNTHETIC test-only scaffolding. No orders, no execution
contact, no certification gating, no synthetic production evidence.
"""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    canonical_research_entry,
)
from sigforge.application.canonical_research_measurement import (
    CanonicalMeasurementError,
    build_evidence,
    measure_admitted_run,
    measure_oos,
)
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource


def _synthetic_bars(n: int = 120, *, seed: float = 30000.0) -> list[dict]:
    """SYNTHETIC test-only bars (never production input)."""
    bars = []
    price = seed
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _req_file(directory: Path) -> Path:
    import json as _json
    Path(directory).mkdir(parents=True, exist_ok=True)
    path = Path(directory) / 'req.jsonl'
    record = {
        "kind": "registry_research_requirement", "hypothesis_id": "H03",
        "declared_by": "slice-c-test", "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    path.write_text(_json.dumps(record, sort_keys=True) + chr(10), encoding='utf-8')
    return path


def _entry(tmp_path: Path, *, seed: float = 30000.0, tag: str = ''):
    directory = tmp_path / tag if tag else tmp_path
    intent = ResearchIntent(hypothesis_id='H03', symbol='BTC/USDT', timeframe='1h',
                            bars=120, run_root=directory / 'entry',
                            producer_identity='slice-c-test-v1')
    return __import__('asyncio').run(canonical_research_entry(
        intent, source=StaticOHLCVSource(bars=_synthetic_bars(seed=seed)),
        requirements_path=_req_file(directory)))


# Test 1 — happy path: Run -> Measurement -> Evidence

def test_1_happy_path(tmp_path) -> None:
    entry = _entry(tmp_path)
    measured = measure_admitted_run(
        run=entry.run, dataset_dir=tmp_path / "entry" / "dataset",
        run_root=tmp_path / "entry", hypothesis_id="H03",
        dataset_ref=entry.dataset_ref)
    assert len(measured.points) > 0
    assert measured.evidence.sample_count > 0
    assert measured.identity.research_run_id == entry.run.research_run_id
    assert (tmp_path / "entry" / "evidence" / "alpha_evidence.json").is_file()
    assert (tmp_path / "entry" / "evidence_identity.json").is_file()


# Test 2 — measurement bound to run (re-verified bytes, own files)

def test_2_measurement_run_binding(tmp_path) -> None:
    entry = _entry(tmp_path)
    measured = measure_admitted_run(
        run=entry.run, dataset_dir=tmp_path / "entry" / "dataset",
        run_root=tmp_path / "entry", hypothesis_id="H03",
        dataset_ref=entry.dataset_ref)
    assert measured.identity.dataset_identity_fingerprint == (
        entry.dataset_identity.dataset_identity_fingerprint)


# Test 3 — evidence bound to measurement (trace + stats consistent)

def test_3_evidence_measurement_binding(tmp_path) -> None:
    entry = _entry(tmp_path)
    measured = measure_admitted_run(
        run=entry.run, dataset_dir=tmp_path / "entry" / "dataset",
        run_root=tmp_path / "entry", hypothesis_id="H03",
        dataset_ref=entry.dataset_ref)
    assert measured.record["hypothesis_id"] == "H03"
    assert measured.record["sample_n"] == measured.evidence.sample_count
    assert measured.identity.sample_n == measured.evidence.sample_count
    assert measured.evidence.net_edge_bps == round(
        float(measured.stats["long"]["edge_bps"]), 4)


# Test 4 — missing measurement (empty dataset dir) fails closed

def test_4_missing_measurement_rejected(tmp_path) -> None:
    entry = _entry(tmp_path)
    with pytest.raises(CanonicalMeasurementError):
        measure_admitted_run(
            run=entry.run, dataset_dir=tmp_path / "entry" / "nope",
            run_root=tmp_path / "entry", hypothesis_id="H03",
            dataset_ref=entry.dataset_ref)


# Test 5 — tampered dataset fails closed (byte re-verification)

def test_5_tampered_dataset_rejected(tmp_path) -> None:
    entry = _entry(tmp_path)
    bars_path = tmp_path / "entry" / "dataset" / "bars.jsonl"
    with bars_path.open("a", encoding="utf-8") as handle:
        handle.write("{}\n")
    with pytest.raises(CanonicalMeasurementError) as excinfo:
        measure_admitted_run(
            run=entry.run, dataset_dir=tmp_path / "entry" / "dataset",
            run_root=tmp_path / "entry", hypothesis_id="H03",
            dataset_ref=entry.dataset_ref)
    assert "UNVERIFIED" in str(excinfo.value)


# Test 6 — mismatched run rejected (foreign run object)

def test_6_mismatched_run_rejected(tmp_path) -> None:
    entry = _entry(tmp_path)
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    other = _entry(tmp_path, seed=40000.0, tag='other')
    with pytest.raises(CanonicalMeasurementError):
        measure_admitted_run(
            run=other.run, dataset_dir=tmp_path / "entry" / "dataset",
            run_root=tmp_path / "entry", hypothesis_id="H03",
            dataset_ref=entry.dataset_ref)


# Test 7 — N/A by contract (AlphaEvidence carries no measurement_id)

def test_7_no_measurement_id_by_contract() -> None:
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    import dataclasses
    fields = {f.name for f in dataclasses.fields(AlphaEvidence)}
    assert "measurement_id" not in fields


# Test 8 — existing validator used (no reimplementation)

def test_8_existing_validator_used(tmp_path) -> None:
    entry = _entry(tmp_path)
    with pytest.raises(CanonicalMeasurementError):
        build_evidence([], run=entry.run, dataset_ref=entry.dataset_ref,
                       hypothesis_id="H03", horizon_bars=6, cost_bps=17.0)
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    text = (root / "application" / "canonical_research_measurement.py").read_text(encoding="utf-8")
    assert "validate_alpha_evidence" in text
    assert "def is_valid_evidence" not in text
    assert "def build_valid_evidence" not in text


# Test 9 — no synthetic fallback (missing fields raise, never default)

def test_9_no_synthetic_fallback(tmp_path) -> None:
    entry = _entry(tmp_path)
    points = measure_oos(_synthetic_bars())
    broken = [p for p in points]
    import dataclasses
    tampered = dataclasses.replace(broken[0], forward_return=float("nan"))
    with pytest.raises(CanonicalMeasurementError):
        build_evidence([tampered] + broken[1:], run=entry.run,
                       dataset_ref=entry.dataset_ref, hypothesis_id="H03",
                       horizon_bars=6, cost_bps=17.0)


# Test 10 — single producer (AST: one measurement orchestrator)

def test_10_single_producer() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    definers = []
    for path in (root / "application").rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        if "measure_admitted_run" in names:
            definers.append(str(path))
    assert definers == [str(root / "application" / "canonical_research_measurement.py")]
    text = (root / "application" / "canonical_research_measurement.py").read_text(encoding="utf-8")
    for token in ("C06", "C07", "C08", "execute_intent", "submit_order",
                  "REAL_TRADING_ELIGIBLE", "22", "210"):
        assert token not in text, token

