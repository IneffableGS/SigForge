from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.sol_evidence import (
    SolEvidenceStatus,
    evaluate_sol_evidence_availability,
)


def test_missing_sol_artifacts_is_not_ready(tmp_path: Path):
    status = evaluate_sol_evidence_availability(tmp_path, symbol="SOL/USDT")
    assert isinstance(status, SolEvidenceStatus)
    assert status.ready is False
    assert status.artifact_ready is False


def test_btc_artifacts_do_not_satisfy_sol(tmp_path: Path):
    models = tmp_path / "data" / "models"
    models.mkdir(parents=True)
    (models / "btc_usdt_h6.joblib").write_bytes(b"x")
    status = evaluate_sol_evidence_availability(tmp_path, symbol="SOL/USDT")
    assert status.ready is False
    assert status.artifact_ready is False

