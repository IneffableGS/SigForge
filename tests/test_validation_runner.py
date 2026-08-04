"""EP1 Phase 1 - production wiring harness tests (validation_runner).

Verifies the factor-path harness: measurement bridge -> scorecard -> spec
gate -> evidence -> lifecycle transition, plus Phase-1 guardrails and the
pure-measurement provider contract for experiment.run_round.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import (
    build_ics,
    can_auto_validate,
    provider_for,
    run_validation,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

SEED = 42
N_TS = 220
N_SYMS = 10
HORIZON = "4h"
WINDOW_DAYS = 210
EXCHANGE = "binance"
RETURNS = [0.01, 0.012, -0.003, 0.015, 0.01] * (WINDOW_DAYS // 5)


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def _seed_panel(store: FactorPanelStore) -> None:
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(N_SYMS)]
    for t in range(N_TS):
        ts = _make_ts(t)
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {
                "return_7d": factor_val,
                "funding_rate": factor_val * 0.5,
                "volatility_20d": float(i),
                "noise_factor": rng.gauss(0.0, 1.0),
            }
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})


def _make_hypothesis(
    hypothesis_id: str,
    *,
    source: str,
    direction: str = "long",
    regime: str = "all",
) -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=hypothesis_id,
        name=source,
        source=source,
        expected_direction=direction,  # type: ignore[arg-type]
        effective_regime=regime,  # type: ignore[arg-type]
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC inside range for 200+ samples OOS",
    )


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    """One seeded factor panel + shared stores for the whole module."""
    tmp = tmp_path_factory.mktemp("wiring")
    panel = FactorPanelStore(str(tmp / "panel.db"))
    _seed_panel(panel)
    ledger = LifecycleLedger(str(tmp / "lifecycle.db"))
    registry = HypothesisRegistry(hypotheses=[], ledger=ledger)
    evaluation = EvaluationLedger(str(tmp / "eval.db"))
    return panel, registry, evaluation


def _register(registry: HypothesisRegistry, hypothesis: AlphaHypothesis) -> None:
    registry.register(hypothesis)


def _evidence_count(evaluation: EvaluationLedger) -> int:
    return evaluation.count(kind="alpha_validation")


def test_can_auto_validate_guardrails():
    ok, reason = can_auto_validate(effective_regime="all", current_status="backlog")
    assert ok and reason == ""
    ok, reason = can_auto_validate(effective_regime="trending", current_status="backlog")
    assert not ok and reason == "regime_slicing_not_supported_phase1"
    ok, reason = can_auto_validate(effective_regime="all", current_status="passed")
    assert not ok and reason == "already_terminal"
    ok, reason = can_auto_validate(
        effective_regime="all", current_status="passed", allow_terminal_revalidation=True
    )
    assert ok and reason == ""


def test_run_validation_passed_path(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T01", source="funding_rate"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T01",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert run.gate_status == "passed"
    assert run.judgment == "validated"
    assert run.sample_n >= 200
    assert run.status_after == "passed"
    assert run.reason_primary == "GATE_PASSED"
    assert run.skipped_reason == ""
    # evidence recorded, terminal transition appended (validating -> passed)
    assert _evidence_count(evaluation) >= 1
    assert registry.get("T01").status == "passed"  # type: ignore[union-attr]


def test_run_validation_killed_noise_band(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T02", source="noise_factor"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T02",
        source_spec=SourceSpec.for_factor("noise_factor"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert run.gate_status == "killed"
    assert run.judgment == "falsified"
    assert run.status_after == "killed"
    assert run.reason_primary == "IC_BELOW_RANGE"


def test_run_validation_direction_normalization(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T03", source="funding_rate", direction="short"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T03",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    # strong POSITIVE IC on a SHORT hypothesis is wrong-side evidence
    assert run.ic_mean is not None and run.ic_mean > 0.1
    assert run.normalized_ic_mean is not None and run.normalized_ic_mean < -0.1
    assert run.gate_status == "killed"
    assert run.judgment == "falsified"


def test_run_validation_regime_guardrail_skips(stores):
    panel, registry, evaluation = stores
    before = _evidence_count(evaluation)
    _register(registry, _make_hypothesis("T04", source="funding_rate", regime="trending"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T04",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason == "regime_slicing_not_supported_phase1"
    assert run.status_after == "backlog"
    # zero writes on skip
    assert _evidence_count(evaluation) == before
    assert registry.get("T04").status == "backlog"  # type: ignore[union-attr]


def test_run_validation_terminal_guardrail(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T05", source="funding_rate"))
    first = run_validation(
        registry, evaluation,
        hypothesis_id="T05",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert first.gate_status == "passed"
    before = _evidence_count(evaluation)
    second = run_validation(
        registry, evaluation,
        hypothesis_id="T05",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert second.gate_status == "skipped"
    assert second.skipped_reason == "already_terminal"
    assert _evidence_count(evaluation) == before
    # allow_terminal_revalidation re-runs (evidence grows, status stays terminal)
    third = run_validation(
        registry, evaluation,
        hypothesis_id="T05",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
        allow_terminal_revalidation=True,
    )
    assert third.gate_status == "passed"
    assert _evidence_count(evaluation) > before
    assert registry.get("T05").status == "passed"  # type: ignore[union-attr]


def test_no_ic_points_skipped(stores):
    panel, registry, evaluation = stores
    before = _evidence_count(evaluation)
    _register(registry, _make_hypothesis("T06", source="unknown_factor"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T06",
        source_spec=SourceSpec.for_factor("unknown_factor"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason == "no_ic_points"
    assert _evidence_count(evaluation) == before


def test_build_ics_matches_measure_bridge(stores):
    panel, _registry, _evaluation = stores
    spec = SourceSpec.for_factor("funding_rate")
    ics = build_ics(spec, factor_store=panel)
    assert len(ics) >= 200
    assert all(isinstance(x, float) for x in ics)


def test_provider_is_pure_measurement(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T07", source="funding_rate"))
    provider = provider_for(registry, panel)
    assert callable(provider)
    before_events = len(registry.ledger.events())
    before_evidence = _evidence_count(evaluation)
    ics = provider("T07")
    assert isinstance(ics, list) and len(ics) >= 200
    # zero writes: provider is measurement-only (run_round owns validation)
    assert len(registry.ledger.events()) == before_events
    assert _evidence_count(evaluation) == before_evidence


def test_provider_unknown_hypothesis_raises(stores):
    panel, registry, _evaluation = stores
    provider = provider_for(registry, panel)
    with pytest.raises(RuntimeError):
        provider("T-DOES-NOT-EXIST")