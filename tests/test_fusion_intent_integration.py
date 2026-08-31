"""P0-D Step C: analyze wiring - fusion/sizing flag-gated integration (TDD)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.config.settings import (
    AlphaDecisionSettings,
    AlphaSettings,
    AnalysisProfileSettings,
    AnalysisSettings,
    EventSettings,
    ExecutionSettings,
    SigForgeSettings,
)
from sigforge.layer2_factor.opportunity import (
    CandidateOpportunity,
    CandidateSelection,
    UniverseProvenance,
)
from sigforge.layer4_decision.provenance import validate_provenance
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.alpha.signal_production import ProductionAlphaSignal
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _seed_live_profile(data_dir: Path, *, edge_bps: float = 50.0) -> str:
    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        model_id="",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        generation_run_id="gen_x",
        closure_receipt="fc_y",
    )
    for to_state in ("shadow", "live"):
        registry.append_event(
            alpha_ref=record.alpha_ref,
            from_state="research" if to_state == "shadow" else "shadow",
            to_state=to_state,
            reason="production pipeline promotion",
            operator="test",
            human_approved=True,
            evidence_refs={"ic_envelope": "fp_abc"},
        )
    EvaluationLedger(data_dir / "sigforge_evaluation.db").append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "sample_n": 60,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )
    return alpha_ref


def _provider(alpha_ref: str, *, edge_bps: float):
    def provider(_symbol: str, _horizon: int, _regime: str) -> list:
        return [
            ProductionAlphaSignal(
                alpha_ref=alpha_ref,
                symbol="BTC/USDT",
                horizon=12,
                bias="long",
                confidence=0.7,
                composite_score=2.0,
                expected_edge_bps=edge_bps,
                factors={"ob_imbalance": 0.5},
                factor_ids=("ob_imbalance",),
                config_fingerprint="cfp",
                hypothesis_id="ob_alpha_v1",
                model_id="",
                data_provenance={"exchange": "binance_futures"},
                evidence_fingerprints={"ic_envelope": "fp_abc"},
                produced_at="2026-08-10T00:00:00Z",
            )
        ]

    return provider


def _base_settings(*, fusion: bool) -> SigForgeSettings:
    return SigForgeSettings(
        execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True),
        alpha=AlphaSettings(
            decision=AlphaDecisionSettings(integration_mode="enhance")
        ),
        event=EventSettings(
            ledger_projector_v1=True,
            production_event_wiring_v1=True,
        ),
        analysis=AnalysisSettings(
            default_profile="fusion_test",
            profiles={
                "fusion_test": AnalysisProfileSettings(decision_fusion_v0=fusion)
            },
        ),
    )


@pytest.mark.asyncio
async def test_flag_off_keeps_pm_path_and_no_fusion_fields(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir, edge_bps=50.0)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_base_settings(fusion=False),
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref, edge_bps=50.0),
        alpha_authority_approved=True,
    )
    if result.intent is not None:
        block = result.intent.decision_provenance
        assert block is not None
        assert block.direction_reason is None
        assert block.sizing_rationale is None


@pytest.mark.asyncio
async def test_flag_on_fuses_direction_and_sizing(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir, edge_bps=50.0)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_base_settings(fusion=True),
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref, edge_bps=50.0),
        alpha_authority_approved=True,
    )
    # Council (LLM) may hold -> no intent; when an intent exists the fusion
    # wiring must have stamped direction_reason / sizing_rationale and the
    # certified authority edge must be recorded (never derived).
    if result.intent is not None:
        intent = result.intent
        assert intent.intent_type.value in ("open_long", "open_short")
        assert 0.01 <= float(intent.entry.size_pct_equity) <= 0.08
        block = intent.decision_provenance
        assert block is not None
        assert block.direction_reason
        assert block.sizing_rationale is not None
        assert block.sizing_rationale["method"] == "risk_budget_v0"
        assert block.sizing_rationale["edge_bps"] == 50.0
        assert validate_provenance(intent).passed is True
    else:
        # Fusion correctly held (no fabricated trade from a hold decision).
        assert result.state.get("alpha_resolved") is not None


@pytest.mark.asyncio
async def test_flag_on_candidate_seam(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_live_profile(data_dir, edge_bps=50.0)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=True,
        static_data=True,
        settings=_base_settings(fusion=True),
    )
    selection = CandidateSelection(
        profile="universe_momentum",
        ts="2026-08-11T04:00:00+00:00",
        timeframe="4h",
        universe_provenance=UniverseProvenance(
            universe_version="binance_spot_v1",
            fingerprint="fp",
            exchange="binance",
            market_type="spot",
            fresh=True,
        ),
        candidates=[
            CandidateOpportunity(
                symbol="BTC/USDT",
                candidate_rank=1,
                composite_score=2.0,
                factors={"ret_24h": 0.01},
                factor_coverage=1.0,
                selection_reason="rank_top_k",
            )
        ],
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=_provider(alpha_ref, edge_bps=50.0),
        alpha_authority_approved=True,
        candidate_selection=selection,
    )
    if result.intent is not None:
        block = result.intent.decision_provenance
        assert block is not None
        assert block.candidate_rank == 1
        assert block.universe_provenance is not None
        assert "candidate" in block.direction_reason
    else:
        assert result.state.get("alpha_resolved") is not None
