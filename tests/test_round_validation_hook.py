"""EP1 Phase 5 - round validation hook tests (ADR-0507 B1..B7).

Covers the frozen boundary assertions:
- B1 hook_error isolation (no state transition, round continues)
- B2 snapshot frozen + at-most-once per round
- B3 source tri-state priority + deterministic ordering
- B4 skip zero-write (deferred / unsupported / guardrail / hook_error)
- B5 dry-run plan mode (no hook call, no measurement, zero writes)
- B6 terminal-event conservation formula
- B7 validate_hook=None legacy path fully compatible
- write-ownership: run_round never writes verdict/lifecycle itself
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    _snapshot_plan,
    run_round,
    simulate_experiment,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective
from sigforge.layer7_evolution.alpha.validation_runner import (
    make_validate_hook,
    resolve_auto_validation_source,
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
            panel[sym] = {"return_7d": factor_val}
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})


def _h(
    hypothesis_id: str,
    source: str,
    *,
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
def panel(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p5_hook")
    store = FactorPanelStore(str(tmp / "panel.db"))
    _seed_panel(store)
    return store


def _registry(*hypotheses: AlphaHypothesis, tmp_path) -> tuple[HypothesisRegistry, LifecycleLedger]:
    ledger = LifecycleLedger(str(tmp_path / "lifecycle.db"))
    registry = HypothesisRegistry(hypotheses=list(hypotheses), ledger=ledger)
    return registry, ledger


def _eval(tmp_path) -> EvaluationLedger:
    return EvaluationLedger(str(tmp_path / "eval.db"))


def _directive() -> ResearchDirective:
    return ResearchDirective(symbols=["BTC/USDT"], sources=["return_7d"], contexts=[], budget=1)


def _run_round(registry, evaluation, *, validate_hook=None, store=None, tmp_path, seed=7):
    if store is None:
        store = DraftStore(str(tmp_path / "drafts.db"))
    return run_round(
        directive=_directive(),
        registry=registry,
        evaluation=evaluation,
        config=ExperimentConfig(max_rounds=1),
        store=store,
        cycle_id="B3C-1",
        round_index=1,
        seed=seed,
        validate_hook=validate_hook,
    )


# ---------------- B3: source tri-state + deterministic ordering ----------------

def test_resolve_auto_validation_source_tri_state():
    spec, reason = resolve_auto_validation_source(_h("H1", "return_7d"))
    assert spec is not None and spec.factor_id == "return_7d" and reason == ""
    spec, reason = resolve_auto_validation_source(_h("H2", "signal:ob_imbalance"))
    assert spec is None and reason == "signal_auto_validation_deferred"
    spec, reason = resolve_auto_validation_source(_h("H3", "model:whatever"))
    assert spec is None and reason == "unsupported_source"


def test_snapshot_plan_categorization_and_determinism(tmp_path):
    registry, _ledger = _registry(
        _h("H-B", "return_7d"),
        _h("H-SIGNAL", "signal:x"),
        _h("H-UNKNOWN", "model:y"),
        _h("H-REGIME", "return_7d", regime="trending"),
        _h("H-A", "return_7d"),
        tmp_path=tmp_path,
    )
    plan = _snapshot_plan(registry)
    assert [h.hypothesis_id for h in plan.candidates] == ["H-A", "H-B"]  # stable order
    assert plan.counts == {"deferred": 1, "unsupported": 1, "guardrail_skipped": 1}
    assert plan.total == 5  # 2 candidates + 3 skip buckets
    assert _snapshot_plan(registry) == plan  # deterministic


# ---------------- B4: skip zero-write (no hook) ----------------

def test_skips_write_nothing_without_hook(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-F", "return_7d"),
        _h("H-SIGNAL", "signal:x"),
        _h("H-UNKNOWN", "model:y"),
        _h("H-REGIME", "return_7d", regime="trending"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    result = _run_round(registry, evaluation, tmp_path=tmp_path)
    assert result.snapshot_total == 4
    assert result.auto_validated == 0
    assert result.deferred == 1 and result.unsupported == 1 and result.guardrail_skipped == 1
    assert evaluation.count(kind="alpha_validation") == 0
    assert all(h.status == "backlog" for h in registry.all())


# ---------------- B2: frozen snapshot + at-most-once ----------------

def test_snapshot_frozen_and_at_most_once(tmp_path, panel):
    registry, _ledger = _registry(_h("H-A", "return_7d"), tmp_path=tmp_path)
    evaluation = _eval(tmp_path)
    calls: list[str] = []

    def hook(hypothesis):
        # register a NEW backlog hypothesis mid-round: must NOT enter this round
        if "H-A" not in [c for c in calls]:
            registry.register(_h("H-LATE", "return_7d"))
        calls.append(hypothesis.hypothesis_id)
        return run_validation(
            registry, evaluation, hypothesis_id=hypothesis.hypothesis_id,
            source_spec=__import__("sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]).SourceSpec.for_factor("return_7d"),
            factor_store=panel, exchange=EXCHANGE,
        )

    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert calls == ["H-A"]  # at-most-once; H-LATE never validated this round
    assert result.auto_validated == 1
    assert registry.get("H-LATE") is not None
    assert "H-LATE" not in result.validated_ids
    assert result.snapshot_total == 1  # frozen before H-LATE existed


# ---------------- B1: hook_error isolation ----------------

def test_hook_error_isolated_no_state_transition(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-OK", "return_7d"),
        _h("H-BAD", "return_7d"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)

    def hook(hypothesis):
        if hypothesis.hypothesis_id == "H-BAD":
            raise RuntimeError("boom")
        return run_validation(
            registry, evaluation, hypothesis_id=hypothesis.hypothesis_id,
            source_spec=__import__("sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]).SourceSpec.for_factor("return_7d"),
            factor_store=panel, exchange=EXCHANGE,
        )

    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.hook_errors == (("H-BAD", "RuntimeError: boom"),)
    assert result.auto_validated == 1
    assert result.validated_ids == ("H-OK",)
    # B1: H-BAD untouched - no evidence, no lifecycle, status unchanged, not killed
    assert registry.get("H-BAD").status == "backlog"
    assert evaluation.count(kind="alpha_validation") == 1  # only H-OK wrote
    assert all(e["payload"]["hypothesis_id"] != "H-BAD" for e in evaluation.by_kind("alpha_validation"))


# ---------------- B6: terminal-event conservation ----------------

def test_terminal_event_conservation(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-A", "return_7d"),
        _h("H-B", "return_7d"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)

    def hook(hypothesis):
        # explicit window_returns with drawdowns -> calmar present -> passed
        return run_validation(
            registry, evaluation, hypothesis_id=hypothesis.hypothesis_id,
            source_spec=__import__("sigforge.layer7_evolution.alpha.spec", fromlist=["SourceSpec"]).SourceSpec.for_factor("return_7d"),
            factor_store=panel, exchange=EXCHANGE, window_returns=RETURNS,
        )

    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 2
    terminal = [m for m in registry.all() if m.status in ("passed", "killed")]
    assert len(terminal) == 2  # terminal_events_created == candidates executed
    assert registry.get("H-A").status == "passed"
    assert registry.get("H-B").status == "passed"


# ---------------- B5: dry-run plan mode ----------------

def test_dry_run_plan_mode_zero_write(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-F", "return_7d"),
        _h("H-SIGNAL", "signal:x"),
        tmp_path=tmp_path,
    )
    result = simulate_experiment(
        directive=_directive(),
        registry=registry,
        config=ExperimentConfig(max_rounds=1),
        cycle_id="B3C-1",
        seed=7,
        evaluation=None,
    )
    round_result = result.rounds[0]
    assert round_result.auto_validated == 0  # B5: hooks never execute
    assert round_result.snapshot_total == 2
    assert round_result.deferred == 1
    assert all(c["gate_status"] == "planned" for c in round_result.per_candidate)
    assert not (tmp_path / "eval.db").exists()  # no EvaluationLedger created
    assert all(h.status == "backlog" for h in registry.all())


# ---------------- B7: validate_hook=None legacy compat ----------------

def test_none_hook_full_legacy_compat(tmp_path, panel):
    registry, _ledger = _registry(_h("H-F", "return_7d"), tmp_path=tmp_path)
    evaluation = _eval(tmp_path)
    result = _run_round(registry, evaluation, tmp_path=tmp_path)
    assert result.snapshot_total == 1
    assert result.auto_validated == 0
    assert result.validated_ids == ()
    assert result.per_candidate == ()
    assert result.hook_errors == ()
    assert evaluation.count(kind="alpha_validation") == 0
    assert registry.get("H-F").status == "backlog"


# ---------------- write-ownership: hook path ----------------

def test_write_ownership_hook_only(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-A", "return_7d"),
        _h("H-B", "return_7d"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(registry, evaluation, panel, exchange=EXCHANGE)
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    ev = evaluation.count(kind="alpha_validation")
    # write-ownership: only the hook (run_validation) wrote evidence; run_round
    # itself never writes verdict/lifecycle. Evidence == executed candidates.
    assert ev == result.auto_validated
    assert result.auto_validated == 2  # both factor candidates executed
    assert result.deferred == 0 and result.unsupported == 0 and result.guardrail_skipped == 0
    assert result.snapshot_total == 2
    assert all(h.status != "killed" for h in registry.all())
