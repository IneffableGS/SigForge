"""C4.5 — provenance chain: data→schema→config/code→evaluation→ledger→telemetry."""
from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.observability.ledger_metrics import latest_validation_stats
from sigforge.persistence.manifest import build_run_manifest


def test_manifest_schema_identity_covers_persistence(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = build_run_manifest(
        root=root,
        config_files=("config/governance.yaml",),
        model_artifact_dir="models",
        schema_files=("src/sigforge/persistence/decision_ledger.py",),
        mode="paper",
    )
    assert manifest["schema"]
    assert manifest["code"]["git_head"]
    assert len(manifest["reproducible_hash"]) == 64


def test_ledger_telemetry_chain_real_evidence(tmp_path: Path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    ledger.append(
        trace_id="e1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={"ic_mean": 0.07, "ic_ir": 0.85, "decay": 0.2},
    )
    stats = latest_validation_stats(ledger)
    assert stats["ic"] == 0.07
    assert stats["ic_ir"] == 0.85
    assert stats["decay_halflife_days"] == 0.2
