"""Sprint 24: regime / HMM detector governance (governance only, no routing)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import parse_envelope
from sigforge.layer2_forecast.regime_governance import (
    RegimeModelRegistry,
    RegimeEvidenceReport,
    build_regime_governance_status,
    emit_regime_evidence_envelope,
)


def _registry(tmp_path: Path) -> RegimeModelRegistry:
    return RegimeModelRegistry(
        tmp_path / "data" / "model_governance" / "regime_models.db"
    )


def test_register_detector_append_only_and_versioned(tmp_path) -> None:
    registry = _registry(tmp_path)
    d1 = registry.register(
        engine_type="regime_engine_v2",
        params_fingerprint="p1",
        trained_on="2026-08-01",
        registered_by="ops",
    )
    d2 = registry.register(
        engine_type="hmm",
        params_fingerprint="p2",
        trained_on="2026-08-02",
        registered_by="ops",
    )
    assert d1.version == 1
    assert d2.version == 2
    assert len(registry.history()) == 2
    assert registry.latest().engine_type == "hmm"
    assert not hasattr(registry, "delete")


def test_detector_fingerprint_deterministic_excluding_created_at(tmp_path) -> None:
    registry = _registry(tmp_path)
    a = registry.register(
        engine_type="regime_engine_v2",
        params_fingerprint="p",
        trained_on="t",
        registered_by="ops",
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = registry.register(
        engine_type="regime_engine_v2",
        params_fingerprint="p",
        trained_on="t",
        registered_by="ops",
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert a.detector_fingerprint == b.detector_fingerprint


def test_hmm_without_evidence_unavailable(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register(
        engine_type="hmm",
        params_fingerprint="p",
        trained_on="t",
        registered_by="ops",
    )
    status = build_regime_governance_status(registry)
    assert status.latest_available is False
    assert any("hmm" in r and "evidence" in r for r in status.reasons)


def test_emit_evidence_envelope_bound_to_detector(tmp_path) -> None:
    registry = _registry(tmp_path)
    detector = registry.register(
        engine_type="regime_engine_v2",
        params_fingerprint="p",
        trained_on="t",
        registered_by="ops",
    )
    report = RegimeEvidenceReport(
        detector_version=detector.version,
        engine_type="regime_engine_v2",
        dominant_regime="trending",
        confidence=0.8,
        regime_probability={"trending": 0.6, "ranging": 0.4},
    )
    evidence_dir = tmp_path / "evidence"
    fingerprint = emit_regime_evidence_envelope(
        report, evidence_dir=evidence_dir
    )
    envelope = parse_envelope(
        (evidence_dir / "regime_evidence.json").read_text(encoding="utf-8")
    )
    assert envelope.envelope_fingerprint == fingerprint
    assert envelope.scope == "system"
    assert envelope.data["detector_version"] == detector.version
    assert envelope.data["dominant_regime"] == "trending"
    assert envelope.data["transition_matrix_fingerprint"] is None
    registry.record_evidence(detector.version, fingerprint)
    status = build_regime_governance_status(registry)
    assert status.latest_available is True


def test_cli_register_emit_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "evidence"
    assert cli_main(["admin", "regime-model", "register", "--engine-type", "regime_engine_v2", "--params-fingerprint", "p", "--trained-on", "2026-08-01", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    rc = cli_main(
        [
            "admin",
            "regime-evidence",
            "emit",
            "--detector-version",
            "1",
            "--dominant",
            "trending",
            "--confidence",
            "0.8",
            "--probabilities-json",
            json.dumps({"trending": 0.6, "ranging": 0.4}),
            "--evidence-dir",
            str(evidence_dir),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    capsys.readouterr()
    rc = cli_main(["admin", "regime-status", "--data-dir", str(data_dir), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["latest_available"] is True
    assert (evidence_dir / "regime_evidence.json").exists()
    assert not (Path("data") / "model_governance").exists()
