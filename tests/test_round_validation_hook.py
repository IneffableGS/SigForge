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
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.persistence.signal_store import SignalStore
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore
from sigforge.layer7_evolution.alpha.experiment import (
    ExperimentConfig,
    _contract_exists,
    _snapshot_plan,
    run_round,
    simulate_experiment,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
    restore_from_ledger,
)
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)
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
    source_type: str = "",
    symbol: str = "",
) -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=hypothesis_id,
        name=source,
        source=source,
        expected_direction=direction,  # type: ignore[arg-type]
        effective_regime=regime,  # type: ignore[arg-type]
        source_type=source_type,
        symbol=symbol,
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="IC inside range for 200+ samples OOS",
    )


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p5_hook")
    store = FactorPanelStore(str(tmp / "panel.db"))
    _seed_panel(store)
    return store


@pytest.fixture(scope="module")
def signal_store(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p6_signal")
    store = SignalStore(str(tmp / "signals.db"))
    _seed_signals(store, symbol="ETH/USDT", n_days=60)
    return store


def _seed_signals(store: SignalStore, symbol: str, n_days: int = 60) -> None:
    """Seed outcome_checked signals spread across days (per-bucket IC computable)."""
    random.Random(SEED)
    base = datetime(2026, 5, 1, tzinfo=timezone.utc)
    for d in range(n_days):
        ts = (base + timedelta(days=d, hours=8)).isoformat()
        price = 100.0 + d * 0.5
        for k in range(4):
            bias = "long" if (d + k) % 2 == 0 else "short"
            sid = store.record(
                trace_id=f"p6sig-{d}-{k}",
                symbol=symbol,
                regime="all",
                bias=bias,
                confidence=0.7,
                price_at_signal=price,
                agent_votes={"default": {"bias": bias, "confidence": 0.7}},
            )
            ret = 0.01 if bias == "long" else -0.008
            store.mark_outcome(
                sid, price_after=price * (1 + ret), return_pct=ret, correct=bias == "long"
            )
            with sqlite3.connect(str(store.db_path)) as conn:
                conn.execute(
                    "UPDATE analysis_signals SET created_at = ? WHERE id = ?", (ts, sid)
                )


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

def test_resolve_auto_validation_source_quad_state():
    # C1-1 legacy bare string -> factor
    spec, reason = resolve_auto_validation_source(_h("H1", "return_7d"))
    assert spec is not None and spec.factor_id == "return_7d" and reason == ""
    # C1-2 legacy signal: prefix -> signal (stripped)
    spec, reason = resolve_auto_validation_source(_h("H2", "signal:ob_imbalance"))
    assert spec is not None and spec.signal_spec == "ob_imbalance" and reason == ""
    # C1-3 explicit signal + legacy prefix -> same normalized spec
    spec, reason = resolve_auto_validation_source(
        _h("H3", "signal:ob_imbalance", source_type="signal")
    )
    assert spec is not None and spec.signal_spec == "ob_imbalance"
    # C1-4 explicit signal + bare source
    spec, reason = resolve_auto_validation_source(
        _h("H4", "ob_imbalance", source_type="signal")
    )
    assert spec is not None and spec.signal_spec == "ob_imbalance"
    # C1-5 explicit factor + legacy signal prefix -> contract_source_conflict
    spec, reason = resolve_auto_validation_source(
        _h("H5", "signal:ob_imbalance", source_type="factor")
    )
    assert spec is None and reason == "contract_source_conflict"
    # C1-6 explicit model / unknown -> unsupported
    spec, reason = resolve_auto_validation_source(_h("H6", "whatever", source_type="model"))
    assert spec is None and reason == "unsupported_source"
    # C1-7 legacy model: prefix -> unsupported
    spec, reason = resolve_auto_validation_source(_h("H7", "model:whatever"))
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
    # signal candidates are auto-validatable (ADR-0508); regime-specific
    # hypotheses enter candidates too (ADR-0509 AD-8 - guardrail no longer
    # skips regime != all); model: prefix -> unsupported
    assert [h.hypothesis_id for h in plan.candidates] == [
        "H-A", "H-B", "H-REGIME", "H-SIGNAL",
    ]
    assert plan.counts == {"deferred": 0, "unsupported": 1, "guardrail_skipped": 0}
    assert plan.total == 5  # 4 candidates + 1 skip bucket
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
    assert result.deferred == 0 and result.unsupported == 1 and result.guardrail_skipped == 0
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
    assert round_result.deferred == 0
    assert len(round_result.per_candidate) == 2  # factor + signal both planned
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
    # Every lifecycle outcome comes from the hook's own evidence (run_validation),
    # never from run_round. Under the factor long-short risk returns (OI-26) this
    # noisy panel can legitimately be killed by the risk gate.
    from sigforge.layer7_evolution.alpha.memory import load_validation_evidence

    evidence = load_validation_evidence(evaluation)
    for h in registry.all():
        assert h.hypothesis_id in evidence, h.hypothesis_id
        if h.status == "killed":
            assert evidence[h.hypothesis_id][-1].verdict_status == "killed"


# ---------------- EP1 Phase 6: C2 canonical identity ----------------


def test_canonical_identity_contract_exists(tmp_path):
    def _draft(source, *, source_type="", symbol=""):
        return DraftHypothesis(
            draft_id="D1",
            source=source,
            source_type=source_type,
            symbol=symbol,
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC inside range for 200+ samples OOS",
        )

    registry, _ledger = _registry(
        _h("H1", "ob_imbalance", source_type="signal", symbol="ETH/USDT"),
        tmp_path=tmp_path,
    )
    # legacy signal:foo vs explicit signal+foo -> same canonical identity
    assert _contract_exists(_draft("signal:ob_imbalance"), registry) is True
    # different symbol -> SAME contract (symbol never enters the hash, C2)
    assert (
        _contract_exists(
            _draft("ob_imbalance", source_type="signal", symbol="BTC/USDT"), registry
        )
        is True
    )
    # explicit factor + legacy signal prefix -> conflict, never matches
    assert (
        _contract_exists(_draft("signal:ob_imbalance", source_type="factor"), registry)
        is False
    )
    # legacy factor identity does not drift
    registry2, _ledger2 = _registry(_h("H2", "return_7d"), tmp_path=tmp_path)
    assert _contract_exists(_draft("return_7d"), registry2) is True


# ---------------- EP1 Phase 6: C4/C5 symbol chain + factor isolation ----------------


def test_signal_hook_symbol_coverage_chain(tmp_path, signal_store):
    registry, ledger = _registry(
        _h("H-SIG-ETH", "ob_imbalance", source_type="signal", symbol="ETH/USDT"),
        _h("H-SIG-DEFAULT", "funding_reversal", source_type="signal", symbol=""),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(
        registry, evaluation, None,
        signal_store=signal_store, default_symbol="ETH/USDT", exchange=EXCHANGE,
    )
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    # per-hypothesis symbol and experiment default both resolve to ETH data
    assert result.auto_validated == 2
    assert result.deferred == 0
    assert evaluation.count(kind="alpha_validation") == 2


def test_factor_ignores_symbol(tmp_path, panel):
    registry, ledger = _registry(
        _h("H-F", "return_7d", symbol="ETH/USDT"),  # symbol set but factor type
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(registry, evaluation, panel, exchange=EXCHANGE)
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 1  # symbol never consumed by factor path (C5)


def test_signal_store_unwired_deferred(tmp_path):
    registry, ledger = _registry(
        _h("H-SIG", "ob_imbalance", source_type="signal", symbol="ETH/USDT"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(registry, evaluation, None, exchange=EXCHANGE)
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 0
    assert result.per_candidate[0]["skipped_reason"] == "signal_auto_validation_deferred"
    assert evaluation.count(kind="alpha_validation") == 0
    assert registry.get("H-SIG").status == "backlog"


def test_signal_symbol_missing_deferred(tmp_path, signal_store):
    registry, ledger = _registry(
        _h("H-SIG", "ob_imbalance", source_type="signal", symbol=""),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(
        registry, evaluation, None,
        signal_store=signal_store, default_symbol="", exchange=EXCHANGE,
    )
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 0
    assert result.per_candidate[0]["skipped_reason"] == "signal_auto_validation_deferred"
    assert evaluation.count(kind="alpha_validation") == 0


# ---------------- EP1 Phase 6: C6 no_ic_points vs unsupported ----------------


def test_signal_no_ic_points_vs_unsupported(tmp_path):
    registry, ledger = _registry(
        _h("H-SIG-EMPTY", "ob_imbalance", source_type="signal", symbol="ETH/USDT"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    empty_store = SignalStore(str(tmp_path / "empty_signals.db"))
    hook = make_validate_hook(
        registry, evaluation, None,
        signal_store=empty_store, default_symbol="ETH/USDT", exchange=EXCHANGE,
    )
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 0
    per = result.per_candidate[0]
    # data-insufficient (no IC points) is no_ic_points, NOT unsupported (C6)
    assert per["skipped_reason"] == "no_ic_points"
    assert result.unsupported == 0


# ---------------- EP1 Phase 6: C7 signal/factor unified run_validation ----------------


def test_signal_factor_parity_same_run_validation(tmp_path, panel, signal_store):
    registry, ledger = _registry(
        _h("H-F", "return_7d"),
        _h("H-SIG", "ob_imbalance", source_type="signal", symbol="ETH/USDT"),
        tmp_path=tmp_path,
    )
    evaluation = _eval(tmp_path)
    hook = make_validate_hook(
        registry, evaluation, panel,
        signal_store=signal_store, default_symbol="ETH/USDT", exchange=EXCHANGE,
    )
    result = _run_round(registry, evaluation, validate_hook=hook, tmp_path=tmp_path)
    assert result.auto_validated == 2
    assert evaluation.count(kind="alpha_validation") == 2
    for cand in result.per_candidate:
        # both paths share the same run_validation shape: measured > 0, verdict present
        assert cand["measured"] > 0
        assert cand["gate_status"] in ("passed", "killed", "backlog")
    # lifecycle parity: both hypotheses left backlog (validating or terminal)
    assert all(h.status != "backlog" for h in registry.all())


# ---------------- EP1 Phase 6: legacy contract revival (D4=A read-time inference) ----------------


def test_legacy_signal_contract_revival_infers_source_type(tmp_path):
    import json

    ledger = LifecycleLedger(str(tmp_path / "legacy.db"))
    ledger.append(
        HypothesisTransitionEvent(
            hypothesis_id="H9",
            from_status="",
            to_status="backlog",
            reason=TransitionReason(
                primary="",
                evidence=json.dumps(
                    {
                        "event": "draft_approved",
                        "contract": {
                            "source": "signal:ob_imbalance",  # pre-0508, no source_type
                            "expected_direction": "long",
                            "effective_regime": "all",
                            "falsifiable_ic_range": [-0.02, 0.02],
                            "invalidation_condition": "IC inside range for 200+ samples OOS",
                            "name": "legacy signal",
                            "description": "",
                        },
                    },
                    ensure_ascii=False,
                ),
            ),
        )
    )
    registry = restore_from_ledger(ledger)
    h = registry.get("H9")
    assert h is not None
    # read-time inference: legacy signal: prefix -> source_type signal, no conflict
    assert h.source_type == "signal"
    spec, reason = resolve_auto_validation_source(h)
    assert spec is not None and spec.signal_spec == "ob_imbalance" and reason == ""
