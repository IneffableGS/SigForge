"""Sprint 13: Alpha <-> Model promotion closure via hypothesis linkage."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.evidence_envelope import make_envelope
from sigforge.core.config.settings import ForecastSettings
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.manifest import (
    model_id as derive_model_id,
)
from sigforge.layer2_forecast.validation import (
    from_alpha_scorecard,
    emit_validation_envelopes,
)
from sigforge.layer7_evolution.alpha.governance import GateVerdict
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
from sigforge.layer7_evolution.alpha.model_hypothesis import (
    ModelHypothesisLinkRegistry,
    link_model_to_hypothesis,
    resolve_model_hypothesis,
)
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.promotion.gate import FileEvidenceProvider, promote
from sigforge.layer2_forecast.training.manifest import manifests_for_current_artifacts
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry
from tests.test_ml_direction_admission import _setup_artifact_dir

SYMBOL = "BTC/USDT"
HORIZON = 6
CFG = "cfg_fingerprint_v1"
MID = derive_model_id(SYMBOL, HORIZON, CFG)
MFP = "f" * 64


def _hypothesis() -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id="H01",
        name="Funding Extreme Mean Reversion",
        source="funding_zscore",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="ic_mean inside range for 3 windows",
        symbol=SYMBOL,
        status="backlog",
    )


def _link_registry(tmp_path: Path) -> ModelHypothesisLinkRegistry:
    return ModelHypothesisLinkRegistry(
        tmp_path / "data" / "model_governance" / "model_hypothesis_links.db"
    )


def test_link_is_deterministic_append_only_and_resolvable(tmp_path) -> None:
    registry = _link_registry(tmp_path)
    link1 = link_model_to_hypothesis(
        model_id=MID,
        hypothesis=_hypothesis(),
        registry=registry,
        linked_at="2026-01-01T00:00:00+00:00",
    )
    link2 = link_model_to_hypothesis(
        model_id=MID,
        hypothesis=_hypothesis(),
        registry=registry,
        linked_at="2026-08-09T00:00:00+00:00",
    )
    assert link1.link_fingerprint == link2.link_fingerprint  # linked_at excluded
    assert len(registry.history(MID)) == 2
    resolved = resolve_model_hypothesis(registry, MID)
    assert resolved is not None
    assert resolved.hypothesis_id == "H01"
    assert resolved.expected_direction == "long"
    assert not hasattr(registry, "delete")


def _write_promotion_evidence(ev: Path, stage: str, mfp: str = MFP) -> None:
    (ev / "run_manifest-000000000001.json").write_text(
        json.dumps(
            {
                "model_id": MID,
                "symbol": SYMBOL,
                "horizon": HORIZON,
                "manifest_fingerprint": mfp,
            }
        ),
        encoding="utf-8",
    )
    disclosure = make_envelope(
        model_id=MID,
        manifest_fingerprint=mfp,
        evidence_name="backtest_disclosure",
        stage=stage,
        data={"trust_label": "INDICATIVE"},
    )
    (ev / "backtest_disclosure.json").write_text(
        json.dumps(disclosure.to_dict()), encoding="utf-8"
    )
    card = AlphaScorecard(
        hypothesis_id="H01",
        ic_mean=0.04,
        ic_ir=0.9,
        sharpe=1.4,
        max_dd=-0.05,
        calmar=1.1,
        stability=0.7,
        decay=0.0,
        execution_quality=None,
        sample_n=250,
        is_oos="OOS",
    )
    report = from_alpha_scorecard(
        card,
        verdict=GateVerdict(status="passed", judgment="validated"),
        model_id=MID,
        manifest_fingerprint=mfp,
        symbol=SYMBOL,
        horizon=HORIZON,
    )
    emit_validation_envelopes(report, stage=stage, evidence_dir=ev)


def test_full_closure_hypothesis_to_runtime(tmp_path) -> None:
    """Hypothesis -> alpha validation -> model -> promotion -> admission -> runtime."""
    artifact_dir = _setup_artifact_dir(tmp_path, mid=MID)
    # Promote the run manifest that lists the artifact: admission only honours
    # promotions bound to it (HG-AUDIT-1025-01).
    mfp = manifests_for_current_artifacts(artifact_dir)[MID]
    ev = tmp_path / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    link_registry = _link_registry(tmp_path)
    link_model_to_hypothesis(model_id=MID, hypothesis=_hypothesis(), registry=link_registry)

    promo_registry = PromotionRegistry(
        tmp_path / "data" / "promotion" / "promotion_registry.db"
    )
    provider = FileEvidenceProvider(ev)
    for stage in ("research", "backtest", "paper", "dry_run"):
        _write_promotion_evidence(ev, stage, mfp)
        verdict, record = promote(
            MID, stage, registry=promo_registry, evidence_provider=provider
        )
        assert verdict.allowed is True, (stage, verdict.reasons)
        assert record is not None
        if stage == "dry_run":
            assert record.evidence_refs["governance_pass"]

    engine = ForecastEngine()
    settings = ForecastSettings(
        default_horizon=HORIZON,
        multi_horizon={"horizons": [HORIZON]},
        models=["ml-direction"],
        prediction={"enabled": True, "artifact_dir": str(artifact_dir)},
    )
    hints = register_forecast_models(
        engine,
        settings,
        data_dir=str(tmp_path / "data"),
        config_dir="config/dry_run",
        config_fingerprint_value=CFG,
    )
    model = engine._models.get("ml-direction")  # noqa: SLF001
    assert model is not None, hints
    loaded = model._resolve_artifact(SYMBOL, HORIZON)
    assert loaded is not None
    assert model._last_admission.allowed is True
    # full trace is recoverable: hypothesis link + promotion receipt + admission
    resolved = resolve_model_hypothesis(link_registry, MID)
    assert resolved is not None and resolved.hypothesis_id == "H01"
    assert promo_registry.current_stage(MID) == "dry_run"


def test_cli_model_hypothesis_link(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "model-hypothesis-link",
            "--model-id",
            MID,
            "--hypothesis-id",
            "H01",
            "--source",
            "funding_zscore",
            "--expected-direction",
            "long",
            "--effective-regime",
            "all",
            "--symbol",
            SYMBOL,
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["hypothesis_id"] == "H01"
    rc = cli_main(
        [
            "admin",
            "model-hypothesis-links",
            "--model-id",
            MID,
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    status = json.loads(capsys.readouterr().out)
    assert status["count"] == 1
    assert status["latest"]["hypothesis_id"] == "H01"
    assert not (Path("data") / "model_governance").exists()
