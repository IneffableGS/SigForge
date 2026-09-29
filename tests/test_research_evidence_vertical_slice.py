"""Canonical ResearchRun -> persisted AlphaEvidence vertical slice.

Static bars are isolated test fixtures; real-data verification is performed
separately through the configured Binance source.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from pathlib import Path

import pytest

from sigforge.application.alpha_evidence_store import (
    AlphaEvidenceStore,
    AlphaEvidenceStoreError,
)
from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    canonical_research_entry,
)
from sigforge.application.canonical_research_evidence import (
    CanonicalResearchEvidenceError,
    produce_canonical_research_evidence,
)
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource


def _synthetic_bars(n: int = 120, *, seed: float = 30_000.0) -> list[dict]:
    bars = []
    price = seed
    for i in range(n):
        price = max(1_000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({
            "timestamp": 1_700_000_000_000 + i * 3_600_000,
            "open": price - 1.0,
            "high": price + 2.0,
            "low": price - 2.0,
            "close": price,
            "volume": 10.0,
        })
    return bars


def _requirement_file(directory: Path, *, requirement_id: str = "req-h03-test-v1") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "requirements.jsonl"
    row = {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "test-only",
        "declared_at": "2026-09-28",
        "declared_reason": "static source isolated to tests",
        "requirement": {
            "requirement_id": requirement_id,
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
    path.write_text(json.dumps(row, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _entry(tmp_path: Path, *, seed: float = 30_000.0):
    run_root = tmp_path / "entry"
    requirements_path = _requirement_file(tmp_path / "registry")
    intent = ResearchIntent(
        hypothesis_id="H03",
        symbol="BTC/USDT",
        timeframe="1h",
        bars=120,
        run_root=run_root,
        producer_identity="research-evidence-test-v1",
    )
    entry = asyncio.run(canonical_research_entry(
        intent,
        source=StaticOHLCVSource(bars=_synthetic_bars(seed=seed)),
        requirements_path=requirements_path,
    ))
    return entry, requirements_path


def _produce(entry, requirements_path: Path, **overrides):
    args = {
        "research_run_id": entry.run.research_run_id,
        "dataset_ref": entry.dataset_ref,
        "hypothesis_id": "H03",
        "run_root": entry.run_root,
        "requirements_path": requirements_path,
    }
    args.update(overrides)
    return produce_canonical_research_evidence(**args)


def test_admitted_run_produces_append_only_reloadable_evidence(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)

    first = _produce(entry, requirements_path)
    second = _produce(entry, requirements_path)

    assert first.identity.identity_id == second.identity.identity_id
    assert first.identity.research_run_id == entry.run.research_run_id
    assert first.evidence.sample_count == first.identity.sample_n
    assert first.store_path.is_file()
    assert second.store_path == first.store_path
    assert not (entry.run_root / "evidence" / "alpha_evidence.json").exists()
    assert not (entry.run_root / "evidence_identity.json").exists()

    stored = AlphaEvidenceStore(
        entry.run_root / "evidence" / "store",
        run_root=entry.run_root,
    ).find_by_id(
        first.identity.identity_id,
        run=entry.run,
    )
    assert stored.identity == first.identity
    assert stored.evidence.edge_bps == first.evidence.edge_bps
    assert stored.record["window_returns"] == first.measurement.record["window_returns"]


@pytest.mark.parametrize(
    ("override", "value"),
    [
        ("dataset_ref", "another-dataset"),
        ("hypothesis_id", "H04"),
    ],
)
def test_wrong_explicit_dataset_or_hypothesis_fails_before_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, override: str, value: str
) -> None:
    entry, requirements_path = _entry(tmp_path)
    import sigforge.application.canonical_research_evidence as producer

    measured = False

    def must_not_measure(**_kwargs):
        nonlocal measured
        measured = True
        raise AssertionError("measurement ran before binding verification")

    monkeypatch.setattr(producer, "measure_admitted_run", must_not_measure)
    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, requirements_path, **{override: value})
    assert measured is False


def test_wrong_requirement_fails_before_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry, requirements_path = _entry(tmp_path)
    wrong_requirement = _requirement_file(
        tmp_path / "wrong-registry", requirement_id="different-requirement"
    )
    import sigforge.application.canonical_research_evidence as producer

    measured = False

    def must_not_measure(**_kwargs):
        nonlocal measured
        measured = True
        raise AssertionError("measurement ran before requirement verification")

    monkeypatch.setattr(producer, "measure_admitted_run", must_not_measure)
    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, wrong_requirement)
    assert measured is False


def test_wrong_replay_manifest_fails_before_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry, requirements_path = _entry(tmp_path)
    manifest_path = entry.run_root / "replay_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["replay_ref"] = "wrong-replay"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    import sigforge.application.canonical_research_evidence as producer

    measured = False

    def must_not_measure(**_kwargs):
        nonlocal measured
        measured = True
        raise AssertionError("measurement ran before replay verification")

    monkeypatch.setattr(producer, "measure_admitted_run", must_not_measure)
    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, requirements_path)
    assert measured is False


def test_unbound_run_is_not_consumed_as_canonical_evidence(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    run_path = Path(entry.persisted_path)
    document = json.loads(run_path.read_text(encoding="utf-8"))
    document["run"]["admission"] = None
    document["run"]["admission_dataset_ref"] = ""
    document["run"]["admission_requirement_id"] = ""
    document["run"]["replay_manifest_ref"] = ""
    run_path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, requirements_path)


def test_invalid_admission_is_rejected_before_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry, requirements_path = _entry(tmp_path)
    run_path = Path(entry.persisted_path)
    document = json.loads(run_path.read_text(encoding="utf-8"))
    document["run"]["admission"]["verdict"]["status"] = "INELIGIBLE"
    document["run"]["admission"]["verdict"]["reasons"] = ["test-invalid"]
    run_path.write_text(json.dumps(document), encoding="utf-8")
    import sigforge.application.canonical_research_evidence as producer

    measured = False

    def must_not_measure(**_kwargs):
        nonlocal measured
        measured = True
        raise AssertionError("measurement ran before admission verification")

    monkeypatch.setattr(producer, "measure_admitted_run", must_not_measure)
    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, requirements_path)
    assert measured is False


def test_store_rejects_tampered_alpha_evidence_and_identity(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    result = _produce(entry, requirements_path)
    artifact = result.store_path
    store = AlphaEvidenceStore(artifact.parent, run_root=entry.run_root)

    document = json.loads(artifact.read_text(encoding="utf-8"))
    document["evidence"]["net_edge_bps"] += 1.0
    artifact.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(AlphaEvidenceStoreError):
        store.find_by_id(result.identity.identity_id, run=entry.run)

    other_entry, other_requirements_path = _entry(tmp_path / "identity")
    other_result = _produce(other_entry, other_requirements_path)
    other_artifact = other_result.store_path
    other_store = AlphaEvidenceStore(other_artifact.parent, run_root=other_entry.run_root)
    document = json.loads(other_artifact.read_text(encoding="utf-8"))
    document["identity"]["sample_n"] += 1
    other_artifact.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(AlphaEvidenceStoreError):
        other_store.find_by_id(other_result.identity.identity_id, run=other_entry.run)


def test_store_rejects_wrong_run_and_sequence_identity(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    result = _produce(entry, requirements_path)
    store = AlphaEvidenceStore(result.store_path.parent, run_root=entry.run_root)

    other_entry, _ = _entry(tmp_path / "other", seed=40_000.0)
    with pytest.raises(AlphaEvidenceStoreError):
        store.find_by_id(result.identity.identity_id, run=other_entry.run)

    document = json.loads(result.store_path.read_text(encoding="utf-8"))
    document["identity"]["sequence_id"] = "a" * 64
    document["identity"]["sequence_fingerprint"] = "a" * 64
    result.store_path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(AlphaEvidenceStoreError):
        store.find_by_id(result.identity.identity_id, run=entry.run)


def test_store_rejects_coherently_tampered_record_and_evidence(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    result = _produce(entry, requirements_path)
    record = dict(result.measurement.record)
    returns = list(record["window_returns"])
    returns[0] += 0.01
    record["window_returns"] = returns
    from sigforge.layer7_evolution.alpha.evidence_validation import (
        validate_alpha_evidence,
    )

    evidence = validate_alpha_evidence(
        record,
        hypothesis_id="H03",
        tca_bps=result.evidence.tca_bps,
    )
    assert evidence is not None
    document = json.loads(result.store_path.read_text(encoding="utf-8"))
    document["record"] = record
    document["evidence"] = dataclasses.asdict(evidence)
    result.store_path.write_text(json.dumps(document), encoding="utf-8")

    store = AlphaEvidenceStore(result.store_path.parent, run_root=entry.run_root)
    with pytest.raises(AlphaEvidenceStoreError):
        store.find_by_id(result.identity.identity_id, run=entry.run)


def test_tampered_dataset_bytes_produce_no_new_evidence(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    (entry.run_root / "dataset" / "bars.jsonl").write_text(
        (entry.run_root / "dataset" / "bars.jsonl").read_text(encoding="utf-8")
        + "{}\n",
        encoding="utf-8",
    )

    with pytest.raises(CanonicalResearchEvidenceError):
        _produce(entry, requirements_path)
    assert not (entry.run_root / "evidence" / "store").exists()


def test_store_rejects_same_identity_with_conflicting_evidence_content(
    tmp_path: Path,
) -> None:
    entry, requirements_path = _entry(tmp_path)
    result = _produce(entry, requirements_path)
    store = AlphaEvidenceStore(result.store_path.parent, run_root=entry.run_root)

    changed_record = dict(result.measurement.record)
    changed_returns = list(changed_record["window_returns"])
    changed_returns[0] += 0.01
    changed_record["window_returns"] = changed_returns
    from sigforge.layer7_evolution.alpha.evidence_validation import (
        validate_alpha_evidence,
    )

    changed_evidence = validate_alpha_evidence(
        changed_record,
        hypothesis_id="H03",
        tca_bps=result.evidence.tca_bps,
    )
    assert changed_evidence is not None
    changed_measurement = dataclasses.replace(
        result.measurement,
        evidence=changed_evidence,
        record=changed_record,
    )

    with pytest.raises(AlphaEvidenceStoreError):
        store.append(changed_measurement, run=entry.run)


def test_legacy_evidence_is_not_used_as_canonical_input(tmp_path: Path) -> None:
    entry, requirements_path = _entry(tmp_path)
    legacy = entry.run_root / "legacy" / "alpha_evidence.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(
        json.dumps({"measurement_source": "legacy-analyze", "sample_n": 999}),
        encoding="utf-8",
    )

    result = _produce(entry, requirements_path)

    assert result.evidence.provenance["measurement_source"] == "measured"
    assert result.identity.research_run_id == entry.run.research_run_id
