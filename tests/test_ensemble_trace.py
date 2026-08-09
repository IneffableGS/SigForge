"""Sprint 20: forecast <-> ensemble snapshot <-> admission receipt trace."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_forecast.admission_receipt import AdmissionReceiptRegistry
from sigforge.layer2_forecast.ensemble_governance import (
    EnsembleGovernanceRegistry,
    EnsembleMember,
    build_ensemble_snapshot,
)
from sigforge.layer2_forecast.ensemble_trace import (
    ForecastEnsembleTraceRegistry,
    build_forecast_ensemble_trace,
)

MID_A = "model_a"
MID_B = "model_b"


def _receipts(tmp_path: Path) -> AdmissionReceiptRegistry:
    registry = AdmissionReceiptRegistry(
        tmp_path / "data" / "model_governance" / "admission_receipts.db"
    )
    for mid in (MID_A, MID_B):
        registry.record(
            model_id=mid,
            artifact_fingerprint=f"{mid}_fp",
            manifest_fingerprint="mfp",
            target_stage="paper",
            effective_stage="paper",
            lifecycle_state="active",
            allowed=True,
        )
    return registry


def _snapshot(tmp_path: Path):
    registry = EnsembleGovernanceRegistry(
        tmp_path / "data" / "model_governance" / "ensemble_registry.db"
    )
    snapshot = build_ensemble_snapshot(
        members=(
            EnsembleMember(model_id=MID_A, manifest_fingerprint="mfp", weight=0.6, role="champion"),
            EnsembleMember(model_id=MID_B, manifest_fingerprint="mfp", weight=0.4, role="member"),
        ),
        weights_source="quality",
        config_fingerprint="cfg",
    )
    recorded = registry.record_snapshot(snapshot)
    return registry, recorded


def test_builder_links_forecast_members_to_snapshot_and_receipts(tmp_path) -> None:
    receipts = _receipts(tmp_path)
    registry, snapshot = _snapshot(tmp_path)
    trace = build_forecast_ensemble_trace(
        trace_id="t1",
        symbol="BTC/USDT",
        horizon=6,
        model_ensemble={MID_A: {"trend": "up"}, MID_B: {"trend": "flat"}},
        ensemble_latest=snapshot,
        receipts_by_model={
            mid: receipts.history(mid)[-1] for mid in (MID_A, MID_B)
        },
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert trace.ensemble_snapshot_version == 1
    assert trace.ensemble_fingerprint == snapshot.ensemble_fingerprint
    assert set(trace.model_ids) == {MID_A, MID_B}
    assert trace.reconciled is True
    by_id = {m["model_id"]: m for m in trace.members}
    assert by_id[MID_A]["admission_receipt_hash"]
    assert by_id[MID_B]["role"] == "member"


def test_builder_marks_unreconciled_when_member_missing_receipt(tmp_path) -> None:
    receipts = _receipts(tmp_path)
    registry, snapshot = _snapshot(tmp_path)
    trace = build_forecast_ensemble_trace(
        trace_id="t2",
        symbol="BTC/USDT",
        horizon=6,
        model_ensemble={MID_A: {}, MID_B: {}, "model_c": {}},
        ensemble_latest=snapshot,
        receipts_by_model={mid: receipts.history(mid)[-1] for mid in (MID_A, MID_B)},
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert trace.reconciled is False
    assert any("model_c" in r for r in trace.reasons)


def test_registry_append_only_and_cli(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _receipts(tmp_path)
    _snapshot(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "ensemble-trace",
            "record",
            "--trace-id",
            "t1",
            "--symbol",
            "BTC/USDT",
            "--horizon",
            "6",
            "--model-ensemble",
            json.dumps({"model_a": {}, "model_b": {}}),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["reconciled"] is True
    assert payload["ensemble_snapshot_version"] == 1

    db = data_dir / "model_governance" / "ensemble_trace.db"
    assert db.exists()
    before = db.read_bytes()
    rc = cli_main(
        [
            "admin",
            "ensemble-trace",
            "status",
            "--trace-id",
            "t1",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    status = json.loads(capsys.readouterr().out)
    assert status["trace_id"] == "t1"
    assert status["latest"]["reconciled"] is True
    assert db.read_bytes() == before  # status read-only
    registry = ForecastEnsembleTraceRegistry(db)
    assert len(registry.history()) == 1
    assert not hasattr(registry, "delete")
