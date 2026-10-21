"""Sprint 11: model validation evidence bound to model_id + manifest_fingerprint."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import parse_envelope
from sigforge.layer2_factor.schema import FactorICResult
from sigforge.layer2_forecast.validation import (
    ModelValidationReport,
    build_model_validation_report,
    emit_validation_envelopes,
    from_alpha_scorecard,
    from_factor_ic,
    from_risk_evidence,
    from_walk_forward,
)
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.promotion.gate import FileEvidenceProvider, promote
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6
MID = "model_abc123"
MFP = "f" * 64


def _report() -> ModelValidationReport:
    return build_model_validation_report(
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizon=HORIZON,
        oos_ic_mean=0.04,
        oos_ic_ir=0.9,
        walk_forward_passed=True,
        stability=0.7,
        decay=0.0,
        governance_verdict="passed",
    )


def test_report_binds_identity_and_serializes() -> None:
    report = _report()
    assert report.model_id == MID
    assert report.manifest_fingerprint == MFP
    payload = report.to_dict()
    assert payload["oos_ic_mean"] == 0.04
    assert payload["walk_forward_passed"] is True
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        ModelValidationReport.from_dict(payload).to_dict(), sort_keys=True
    )


def test_from_alpha_scorecard_adapter() -> None:
    card = AlphaScorecard(
        hypothesis_id="H01",
        ic_mean=0.03,
        ic_ir=0.8,
        sharpe=1.2,
        max_dd=-0.04,
        calmar=1.0,
        stability=0.65,
        decay=0.1,
        execution_quality=None,
        sample_n=250,
        is_oos="OOS",
    )
    verdict = GateVerdict(status="passed", judgment="validated")
    report = from_alpha_scorecard(
        card,
        verdict=verdict,
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizon=HORIZON,
    )
    assert report.oos_ic_mean == 0.03
    assert report.stability == 0.65
    assert report.decay == 0.1
    assert report.governance_verdict == "passed"


def test_from_factor_ic_adapter() -> None:
    result = FactorICResult(
        factor_id="ob_ofi_1m",
        horizon="1m",
        window_days=30,
        ic_mean=0.02,
        ic_ir=0.7,
        hit_rate=0.55,
        sample_n=120,
    )
    report = from_factor_ic(
        result,
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizon=HORIZON,
    )
    assert report.oos_ic_mean == 0.02
    assert report.oos_ic_ir == 0.7


def test_from_walk_forward_and_risk_adapters() -> None:
    report = from_walk_forward(
        {"passed": True, "std_win_rate": 0.5, "mean_avg_return": 0.01},
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizon=HORIZON,
    )
    assert report.walk_forward_passed is True
    report = from_risk_evidence(
        report,
        risk={"mc_var_95": -0.05, "mc_max_drawdown_p95": -0.12},
    )
    assert report.risk["mc_var_95"] == -0.05


def test_emit_envelopes_are_bound_and_promotion_consumable(tmp_path) -> None:
    report = _report()
    evidence_dir = tmp_path / "evidence"
    written = emit_validation_envelopes(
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

    # Promotion gate consumes the emitted evidence (manifest + disclosure + validation)
    ev = tmp_path / "evidence"
    (ev / "run_manifest-000000000001.json").write_text(
        json.dumps(
            {
                "model_id": MID,
                "symbol": SYMBOL,
                "horizon": HORIZON,
                "manifest_fingerprint": MFP,
            }
        ),
        encoding="utf-8",
    )
    from sigforge.contracts.evidence_envelope import make_envelope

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
        emit_validation_envelopes(_report(), stage=stage, evidence_dir=ev)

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
        if stage == "paper":
            assert record.evidence_refs["oos_ic"]
        if stage == "dry_run":
            assert record.evidence_refs["governance_pass"]


def test_simulated_report_blocks_small_live(tmp_path) -> None:
    simulated = build_model_validation_report(
        model_id=MID,
        manifest_fingerprint=MFP,
        symbol=SYMBOL,
        horizon=HORIZON,
        oos_ic_mean=0.02,
        walk_forward_passed=True,
        simulated=True,
    )
    evidence_dir = tmp_path / "evidence"
    emit_validation_envelopes(simulated, stage="small_live", evidence_dir=evidence_dir)
    envelope = parse_envelope(
        (evidence_dir / "oos_ic.json").read_text(encoding="utf-8")
    )
    assert envelope.research_only is True


def _tree_snapshot(path: Path):
    """(relpath, size, mtime_ns) of every file under ``path``; None if absent.

    Isolation is "this test did not create or modify it": the repo's own
    data/promotion may legitimately exist from real operator promotions.
    """
    if not path.exists():
        return None
    return sorted(
        (str(p.relative_to(path)), p.stat().st_size, p.stat().st_mtime_ns)
        for p in path.rglob("*")
        if p.is_file()
    )


def test_write_evidence_dir_isolated(tmp_path) -> None:
    repo_promotion = Path("data") / "promotion"
    before = _tree_snapshot(repo_promotion)
    report = _report()
    evidence_dir = tmp_path / "evidence"
    emit_validation_envelopes(report, stage="paper", evidence_dir=evidence_dir)
    assert (evidence_dir / "oos_ic.json").exists()
    assert (evidence_dir / "governance_pass.json").exists()
    assert _tree_snapshot(repo_promotion) == before


def test_cli_model_validation_writes_envelopes(tmp_path, capsys) -> None:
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
            str(HORIZON),
            "--stage",
            "paper",
            "--data-dir",
            str(data_dir),
            "--evidence-dir",
            str(evidence_dir),
            "--oos-ic-mean",
            "0.03",
            "--walk-forward-passed",
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["report"]["model_id"] == MID
    assert set(payload["written"]) == {"oos_ic", "governance_pass"}
    assert (evidence_dir / "oos_ic.json").exists()
    assert (evidence_dir / "governance_pass.json").exists()
    assert not (tmp_path / "data" / "promotion").exists()
