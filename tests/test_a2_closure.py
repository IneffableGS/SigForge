"""A2-CLOSURE focused tests: canonical QualificationResult persistence + honest stop.

Fixtures build A2-shaped results deterministically; the REAL run is exercised
separately (see A2-CLOSURE-IMPLEMENTATION.md).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from sigforge.application.directional_claim_closure import (
    DirectionalClaimClosureError,
    certify_stored_result,
    load_directional_qualification_result,
    persist_qualification_results,
    run_directional_claim_closure,
)
from sigforge.application.qualification_result_producer import build_qualification_result
from sigforge.application.qualification_result_store import (
    QualificationResultStore,
    QualificationResultStoreError,
)
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
    verify_qualification_result_reference,
)

_HEX = "a" * 64
_LOCK = "d" * 64


def _case(tmp_path: Path, direction: str, *, claim_status: str = "NOT_CLAIMED"):
    """One A2-shaped directional case: measurement artifact + qualification.json."""
    d = tmp_path / "directional_claim" / direction
    d.mkdir(parents=True, exist_ok=True)
    artifact = d / "measurement.json"
    artifact.write_text(json.dumps({"direction": direction, "kind": "a2-test"}), encoding="utf-8")
    sha = hashlib.sha256(artifact.read_bytes()).hexdigest()
    result = build_qualification_result(
        research_unit_ref="H03-direct-no-unit",
        research_unit_identity_sha256=_HEX,
        research_unit_lock_sha256=_LOCK,
        hypothesis_ref="H03",
        evaluation_contract_ref="directional-contract-ref",
        claim_verdict_fingerprint=hashlib.sha256(
            f"verdict-{direction}".encode()
        ).hexdigest(),
        claim_status=claim_status,
        criterion_artifacts={"oos": (str(artifact), sha)},
        evidence_refs={
            "directional_claim_measurement": str(artifact),
            "direction": "1" if direction == "long" else "-1",
            "run_id": "50ce0726" + "0" * 56,
            "evidence_id": ("641cc97e" if direction == "long" else "0ce1acbf") + "0" * 56,
            "sequence": "6a2f8908" + "0" * 56,
        },
        producer_identity="a2-closure-test",
    )
    assert result is not None
    (d / "qualification.json").write_text(
        json.dumps(json.loads(result.model_dump_json())), encoding="utf-8"
    )
    return result, artifact


def _both(tmp_path: Path):
    long_result, _ = _case(tmp_path, "long", claim_status="NOT_CLAIMED")
    short_result, _ = _case(tmp_path, "short", claim_status="FALSIFIED")
    return long_result, short_result


# -- T1-T5: persistence + round-trip ----------------------------------------


def test_T1_T2_both_directions_persisted(tmp_path):
    long_result, short_result = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    refs = persisted["refs"]
    assert set(refs) == {"long", "short"}
    assert refs["long"]["result_id"] == long_result.result_id
    assert refs["short"]["result_id"] == short_result.result_id
    # the store can now find both by identity, and they are distinct identities
    assert long_result.result_id != short_result.result_id
    store = persisted["store"]
    assert store.find_by_id(long_result.result_id).qualification_status == "NOT_QUALIFIED"
    assert store.find_by_id(short_result.result_id).qualification_status == "NOT_QUALIFIED"


def test_T3_round_trip_identity_preserved(tmp_path):
    long_result, _ = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    stored = persisted["store"].find_by_id(long_result.result_id)
    assert stored.result_id == long_result.result_id
    assert stored.qualification_result_fingerprint == long_result.qualification_result_fingerprint
    assert stored.research_unit_ref == long_result.research_unit_ref
    assert stored.hypothesis_ref == long_result.hypothesis_ref
    assert stored.evaluation_contract_ref == long_result.evaluation_contract_ref
    assert stored.qualification_status == long_result.qualification_status


def test_T4_round_trip_evidence_binding_preserved(tmp_path):
    long_result, _ = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    stored = persisted["store"].find_by_id(long_result.result_id)
    assert stored.evidence_refs == long_result.evidence_refs
    assert stored.evidence_refs["run_id"] == long_result.evidence_refs["run_id"]
    assert stored.evidence_refs["evidence_id"] == long_result.evidence_refs["evidence_id"]
    # criterion artifact refs still resolve with matching sha256
    ok, reasons, _ = verify_qualification_result_reference(
        long_result.result_id,
        store=persisted["store"],
        expected_research_unit="H03-direct-no-unit",
        expected_hypothesis="H03",
    )
    assert ok is False and reasons == ("QUALIFICATION_STATUS:NOT_QUALIFIED",)


def test_T5_round_trip_claim_verdict_preserved(tmp_path):
    long_result, short_result = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    store = persisted["store"]
    long_stored = store.find_by_id(long_result.result_id)
    short_stored = store.find_by_id(short_result.result_id)
    assert long_stored.claim_status == "NOT_CLAIMED"
    assert short_stored.claim_status == "FALSIFIED"
    assert long_stored.claim_verdict_fingerprint == long_result.claim_verdict_fingerprint
    assert short_stored.claim_verdict_fingerprint == short_result.claim_verdict_fingerprint


# -- T6-T10: honest STOP -----------------------------------------------------


def test_T6_T7_not_qualified_blocks_candidate_and_path_stops(tmp_path):
    long_result, _ = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    out = certify_stored_result(
        store=persisted["store"],
        result_id=long_result.result_id,
        run_root=tmp_path / "closure" / "long",
        expected_research_unit="H03-direct-no-unit",
        expected_hypothesis="H03",
    )
    assert out["qualification_status"] == "NOT_QUALIFIED"
    assert out["reference_ok"] is False
    assert "QUALIFICATION_STATUS:NOT_QUALIFIED" in out["reference_reasons"]
    assert out["candidate"] is None
    assert out["candidate_stage"]["status"] == "NO_CANDIDATE"
    assert out["package_stage"]["status"] == "NOT_BUILT"
    assert out["certification_stage"]["status"] == "NOT_RUN"
    status = json.loads((tmp_path / "closure" / "long" / "candidate_status.json").read_text())
    assert status["status"] == "NO_CANDIDATE"


def test_T8_T9_T10_no_downstream_artifact_is_fabricated(tmp_path):
    _both(tmp_path)
    out = run_directional_claim_closure(run_root=tmp_path)
    for direction in ("long", "short"):
        base = tmp_path / "closure" / direction
        assert not (base / "candidate.json").exists()
        assert not (base / "evidence_package.json").exists()
        assert not (base / "certification_decision.json").exists()
        assert out["stage_result"]["results"][direction]["candidate"] == "NO_CANDIDATE"
        assert out["stage_result"]["results"][direction]["evidence_package"] == "NOT_BUILT"
        assert out["stage_result"]["results"][direction]["certification"] == "NOT_RUN"
    # stage artifacts only
    assert (tmp_path / "closure" / "qualification_store_refs.json").is_file()
    assert (tmp_path / "closure" / "stage_result.json").is_file()


# -- T11-T15: fail-closed ----------------------------------------------------


def test_T11_wrong_qualification_identity_rejected(tmp_path):
    _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    with pytest.raises(QualificationResultStoreError):
        persisted["store"].find_by_id("f" * 64)
    ok, reasons, result = verify_qualification_result_reference(
        "f" * 64, store=persisted["store"]
    )
    assert ok is False and result is None
    assert any("QUALIFICATION_REF_UNVERIFIABLE" in reason for reason in reasons)


def test_T12_wrong_run_or_unit_binding_rejected(tmp_path):
    long_result, _ = _both(tmp_path)
    persisted = persist_qualification_results(run_root=tmp_path)
    ok, reasons, _ = verify_qualification_result_reference(
        long_result.result_id,
        store=persisted["store"],
        expected_research_unit="SOME-OTHER-UNIT",
        expected_hypothesis="H03",
    )
    assert ok is False and "RESEARCH_UNIT_MISMATCH" in reasons
    ok, reasons, _ = verify_qualification_result_reference(
        long_result.result_id,
        store=persisted["store"],
        expected_research_unit="H03-direct-no-unit",
        expected_hypothesis="NOT-H03",
    )
    assert ok is False and "HYPOTHESIS_MISMATCH" in reasons


def test_T13_T14_wrong_evidence_or_tampered_result_rejected(tmp_path):
    # VS-02M: `oos` is resolved only for a CLAIMED direction (the claim verdict owns it), so the
    # tamper-detection property is exercised with a CLAIMED case.
    _case(tmp_path, "short", claim_status="FALSIFIED")
    long_result, _ = _case(tmp_path, "long", claim_status="CLAIMED")
    artifact = tmp_path / "directional_claim" / "long" / "measurement.json"
    persisted = persist_qualification_results(run_root=tmp_path)
    store = persisted["store"]

    # T13: evidence/criterion artifact no longer matches its recorded sha256
    artifact.write_text("tampered", encoding="utf-8")
    ok, reasons, _ = verify_qualification_result_reference(long_result.result_id, store=store)
    assert ok is False and "CRITERION_ARTIFACT_TAMPERED:oos" in reasons

    # T14: tampered stored payload loses its identity -> not found (fail-closed)
    target = (
        tmp_path / "closure" / "qualification" / "long" / "qualification_result.json"
    )
    doc = json.loads(target.read_text(encoding="utf-8"))
    doc["result"]["criterion_results"]["oos"] = "FAIL"
    target.write_text(json.dumps(doc, sort_keys=True, indent=2), encoding="utf-8")
    with pytest.raises(QualificationResultStoreError):
        store.find_by_id(long_result.result_id)


def test_T15_missing_store_record_and_missing_artifact_fail_closed(tmp_path):
    store = QualificationResultStore.from_root(tmp_path / "empty")
    with pytest.raises(QualificationResultStoreError):
        store.find_by_id("a" * 64)
    with pytest.raises(DirectionalClaimClosureError):
        load_directional_qualification_result(tmp_path / "nope")
    with pytest.raises(DirectionalClaimClosureError):
        persist_qualification_results(run_root=tmp_path / "no-run-root")


# -- T16-T17: isolation + frozen zone ---------------------------------------


def test_T16_no_legacy_import_edge():
    source = (
        Path(__file__).resolve().parents[1] / "src" / "sigforge" / "application" / "directional_claim_closure.py"
    ).read_text(encoding="utf-8")
    for legacy in ("freqtrade", "import analyze", "shadow", "paper", "workflow"):
        assert legacy not in source


def test_T17_frozen_zone_unchanged():
    repo = Path(__file__).resolve().parents[1]
    frozen = [
        "src/sigforge/layer5_execution",
        "src/sigforge/core/config/binance_env.py",
        "src/sigforge/core/secrets",
        "src/sigforge/application/live_preflight.py",
        "config/small_live",
        "config/soak_demo",
    ]
    try:
        proc = subprocess.run(
            ["git", "status", "--short", "--", *frozen],
            cwd=repo, capture_output=True, text=True, check=False,
        )
    except OSError:  # pragma: no cover - git unavailable
        pytest.skip("git unavailable")
    assert proc.stdout.strip() == ""
