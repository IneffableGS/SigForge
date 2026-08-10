"""Sprint 18: joint model validation evidence closure (multi-horizon envelopes)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import parse_envelope
from sigforge.layer2_forecast.validation import (
    JointModelValidationReport,
    build_joint_validation_report,
    emit_joint_validation_envelopes,
    from_multi_horizon_metrics,
)
from sigforge.layer7_evolution.promotion.gate import FileEvidenceProvider, promote
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZONS = (6, 12, 24)
MID = "model_joint_abc"
MFP = "f" * 64


def _metrics() -> dict:
    return {
        6: {"oos_ic_mean": 0.04, "oos_ic_ir": 0.8, "walk_forward_passed": True},
        12: {"oos_ic_mean": 0.03, "oos_ic_ir": 0.7, "walk_forward_passed": True},
        24: {"oos_ic_mean": 0.02, "oos_ic_ir": 0.6, "walk_forward_passed": True},
    }


def _report() -> JointModelValidationReport:
    return build_joint_validation_report(
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizons=HORIZONS,
        per_horizon=_metrics(),
        governance_verdict="passed",
    )


def test_joint_report_binds_identity_and_serializes() -> None:
    report = _report()
    assert report.model_id == MID
    assert report.horizons == (6, 12, 24)
    assert report.per_horizon["12"]["oos_ic_mean"] == 0.03
    payload = report.to_dict()
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        JointModelValidationReport.from_dict(payload).to_dict(), sort_keys=True
    )


def test_from_multi_horizon_metrics_adapter() -> None:
    report = from_multi_horizon_metrics(
        _metrics(),
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizons=HORIZONS,
    )
    assert report.per_horizon["6"]["oos_ic_ir"] == 0.8
    assert report.horizons == (6, 12, 24)


def test_emit_joint_envelopes_carry_multi_horizon_identity(tmp_path) -> None:
    report = _report()
    evidence_dir = tmp_path / "evidence"
    written = emit_joint_validation_envelopes(
        report, stage="paper", evidence_dir=evidence_dir
    )
    assert set(written) == {"oos_ic", "governance_pass"}
    for name, fingerprint in written.items():
        envelope = parse_envelope(
            (evidence_dir / f"{name}.json").read_text(encoding="utf-8")
        )
        assert envelope.envelope_fingerprint == fingerprint
        assert envelope.model_id == MID
        assert envelope.manifest_fingerprint == MFP
        assert envelope.stage == "paper"
        assert envelope.scope == "model"
        assert envelope.data.get("joint") is True
        assert set(envelope.data.get("horizons") or ()) == set(HORIZONS)


def test_joint_envelopes_promotion_consumable(tmp_path) -> None:
    from sigforge.contracts.evidence_envelope import make_envelope

    ev = tmp_path / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "run_manifest-000000000001.json").write_text(
        json.dumps(
            {
                "model_id": MID,
                "symbol": SYMBOL,
                "horizon": 6,
                "manifest_fingerprint": MFP,
            }
        ),
        encoding="utf-8",
    )

    def _stage_evidence(stage: str) -> None:
        disclosure = make_envelope(
            model_id=MID,
            manifest_fingerprint=MFP,
            evidence_name="backtest_disclosure",
            stage=stage,
            data={"trust_label": "INDICATIVE"},
        )
        (ev / "backtest_disclosure.json").write_text(
            json.dumps(disclosure.to_dict()), encoding="utf-8"
        )
        emit_joint_validation_envelopes(_report(), stage=stage, evidence_dir=ev)

    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    provider = FileEvidenceProvider(ev)
    for stage in ("research", "backtest", "paper", "dry_run"):
        if stage != "research":
            _stage_evidence(stage)
        verdict, record = promote(
            MID, stage, registry=registry, evidence_provider=provider
        )
        assert verdict.allowed is True, (stage, verdict.reasons)
        assert record is not None
        if stage == "dry_run":
            assert record.evidence_refs["governance_pass"]
            assert record.evidence_refs["oos_ic"]


def test_simulated_joint_blocks_small_live(tmp_path) -> None:
    report = build_joint_validation_report(
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizons=HORIZONS,
        per_horizon=_metrics(),
        simulated=True,
    )
    evidence_dir = tmp_path / "evidence"
    emit_joint_validation_envelopes(
        report, stage="small_live", evidence_dir=evidence_dir
    )
    envelope = parse_envelope(
        (evidence_dir / "oos_ic.json").read_text(encoding="utf-8")
    )
    assert envelope.research_only is True


def test_cli_joint_validation(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    evidence_dir = tmp_path / "evidence"
    rc = cli_main(
        [
            "admin",
            "model-validation",
            "--model-id",
            MID,
            "--manifest-fingerprint",
            MFP,
            "--symbol",
            SYMBOL,
            "--horizon",
            "6",
            "--stage",
            "paper",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--joint",
            "--per-horizon-metrics",
            json.dumps(_metrics()),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["report"]["joint"] is True
    assert set(payload["written"]) == {"oos_ic", "governance_pass"}
    assert (evidence_dir / "oos_ic.json").exists()
    assert not (tmp_path / "data" / "promotion").exists()
