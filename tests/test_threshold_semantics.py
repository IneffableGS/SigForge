"""Gate 1 / R5: research screening (8 bps) vs production certification (22 bps)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import yaml

from sigforge.application.research_certification import (
    DEFAULT_MIN_SAMPLES,
    evaluate_certification,
)
from sigforge.application.strategy_engine.engine import StrategyEngine
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
    PRODUCTION_MIN_EDGE_BPS,
)

ROOT = Path(__file__).resolve().parents[1]


def _package(*, ci_low: float, sample_count: int, net_edge: float) -> dict:
    criteria = {
        name: "PASS"
        for name in (
            "oos",
            "robustness",
            "replication",
            "multiplicity",
            "evidence_integrity",
            "provenance_integrity",
        )
    }
    return {
        "candidate_id": "cand-1",
        "research_run_id": "run-1",
        "hypothesis_id": "hyp-1",
        "evidence_fingerprint": "f" * 64,
        "qualification_result_ref": "qual-ref-1",
        "criteria": criteria,
        "numbers": {
            "net_ci_low_bps": ci_low,
            "sample_count": sample_count,
            "net_edge_bps": net_edge,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }


def test_production_thresholds_are_pinned() -> None:
    assert PRODUCTION_MIN_EDGE_BPS == 22.0
    assert DEFAULT_MIN_SAMPLES == 50
    governance = yaml.safe_load((ROOT / "config" / "governance.yaml").read_text("utf-8"))
    assert float(governance["thresholds"]["production_min_edge_bps"]) == 22.0
    assert int(governance["thresholds"]["certification_min_samples"]) == 50


def test_strategy_engine_enforces_the_per_trade_edge_buffer() -> None:
    # 22 = 17 cost + 5 buffer: per trade the expected net edge must clear 5 bps (CHG-2026-11-012)
    engine = StrategyEngine()
    assert engine.min_net_edge_buffer_bps == Decimal("5.0")
    assert engine.min_samples == 50


def test_certification_requires_22bps_and_50_samples() -> None:
    assert (
        evaluate_certification(
            _package(ci_low=25.0, sample_count=120, net_edge=30.0),
            evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
        ).decision
        == "CERTIFIED"
    )
    low_edge = evaluate_certification(_package(ci_low=8.5, sample_count=120, net_edge=12.0))
    assert low_edge.decision == "NOT_CERTIFIED"
    assert low_edge.criteria_results["ci_low_ge_22bps"] == "FAIL"
    few = evaluate_certification(_package(ci_low=25.0, sample_count=49, net_edge=30.0))
    assert few.decision == "NOT_CERTIFIED"
    assert few.criteria_results["n_ge_50"] == "FAIL"


def test_research_screening_threshold_is_not_a_production_threshold() -> None:
    """``alpha.min_edge_bps`` is a research/ops screening knob, never production."""
    settings = yaml.safe_load((ROOT / "config" / "sigforge.yaml").read_text("utf-8"))
    screening = float(settings["alpha"]["min_edge_bps"])
    assert screening < PRODUCTION_MIN_EDGE_BPS  # 8 bps screens research only
    assert screening == 8.0

    # an edge that only clears the screening knob can never be certified
    screened_only = evaluate_certification(
        _package(ci_low=screening + 0.5, sample_count=120, net_edge=screening + 1.0)
    )
    assert screened_only.decision == "NOT_CERTIFIED"
    assert screened_only.criteria_results["ci_low_ge_22bps"] == "FAIL"
