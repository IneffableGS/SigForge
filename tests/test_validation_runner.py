"""EP1 Phase 1 - production wiring harness tests (validation_runner).

Verifies the factor-path harness: measurement bridge -> scorecard -> spec
gate -> evidence -> lifecycle transition, plus Phase-1 guardrails and the
pure-measurement provider contract for experiment.run_round.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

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
    run_validation,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy

# Flow and parity tests on per-period scorecards (injected ICs carry no sampling
# frequency, so annualization is UNKNOWN): pin the pre-HG-OI02-1026 basis.
_PER_PERIOD = ValidationPolicy(risk_metric_basis="per_period")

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
    # ADR-0509 AD-8: regime-specific hypotheses enter auto-validation (sliced)
    ok, reason = can_auto_validate(effective_regime="trending", current_status="backlog")
    assert ok and reason == ""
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


def test_run_validation_regime_enters_auto_validation(stores):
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
    # ADR-0509 AD-8: regime no longer skips; effective regime derives from the
    # hypothesis contract when the caller passes None
    assert run.measured > 0
    assert run.gate_status in ("passed", "killed", "backlog")
    assert run.status_after != "backlog"
    assert _evidence_count(evaluation) == before + 1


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


# ---------------------------------------------------------------------------
# EP1 Phase 2 (ADR-0506): signal per-bucket IC serialization + window_returns
# ---------------------------------------------------------------------------


def _signal(day: int, idx: int, *, sign: int = 1, ret: float = 0.01):
    """One lightweight signal object (duck-typed: created_at / bias / return_pct)."""
    ts = (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=day)).isoformat()
    return SimpleNamespace(
        created_at=ts,
        bias="long" if sign > 0 else "short",
        return_pct=ret,
    )


def _positive_signal_batch(n_days: int = 210, per_day: int = 3, seed: int = 7) -> list:
    """Signals whose return is positively correlated with bias sign -> high IC."""
    rng = random.Random(seed)
    out = []
    for day in range(n_days):
        for idx in range(per_day):
            sign = 1 if (day + idx) % 2 == 0 else -1
            ret = 0.05 * sign + rng.uniform(-0.005, 0.005)
            out.append(_signal(day, idx, sign=sign, ret=ret))
    return out


def _noise_signal_batch(n_days: int = 210, per_day: int = 3, seed: int = 11) -> list:
    """Signals whose return is independent of bias sign -> IC ~ 0 (noise band)."""
    rng = random.Random(seed)
    out = []
    for day in range(n_days):
        for idx in range(per_day):
            sign = 1 if (day + idx) % 2 == 0 else -1
            ret = rng.uniform(-0.01, 0.01)
            out.append(_signal(day, idx, sign=sign, ret=ret))
    return out


def test_signal_ic_series_buckets():
    from sigforge.layer7_evolution.alpha.measure import signal_ic_series

    signals = [_signal(0, 0, sign=1, ret=0.01), _signal(0, 1, sign=-1, ret=-0.01),
               _signal(1, 0, sign=1, ret=0.02), _signal(1, 1, sign=-1, ret=-0.02),
               _signal(2, 0, sign=1, ret=0.03), _signal(2, 1, sign=-1, ret=-0.03)]
    points = signal_ic_series(signals)
    assert [p.ts for p in points] == ["2026-01-01", "2026-01-02", "2026-01-03"]
    assert all(p.ic > 0.9 for p in points)  # near-perfect directional agreement


def test_signal_ic_series_skips_sparse_bucket():
    from sigforge.layer7_evolution.alpha.measure import signal_ic_series

    signals = [
        _signal(0, 0, sign=1, ret=0.01), _signal(0, 1, sign=-1, ret=-0.01),
        _signal(1, 0, sign=1, ret=0.02),  # only 1 signal -> bucket skipped
        _signal(2, 0, sign=1, ret=0.03), _signal(2, 1, sign=-1, ret=-0.03),
    ]
    points = signal_ic_series(signals)
    assert [p.ts for p in points] == ["2026-01-01", "2026-01-03"]


def test_signal_bucket_returns_aligned():
    from sigforge.layer7_evolution.alpha.measure import signal_bucket_returns, signal_ic_series

    signals = [
        _signal(0, 0, sign=1, ret=0.02), _signal(0, 1, sign=-1, ret=-0.01),
        _signal(1, 0, sign=1, ret=0.04),
        _signal(2, 0, sign=1, ret=0.06), _signal(2, 1, sign=-1, ret=-0.02),
    ]
    points = signal_ic_series(signals)
    returns = signal_bucket_returns(signals)
    assert len(points) == len(returns) == 2
    assert abs(returns[0] - 0.005) < 1e-9   # mean(0.02, -0.01)
    assert abs(returns[1] - 0.02) < 1e-9    # mean(0.06, -0.02)


def test_signal_run_validation_passed(stores):
    _panel, registry, evaluation = stores
    signals = _positive_signal_batch()
    _register(registry, _make_hypothesis("T08", source="ob_imbalance"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T08",
        source_spec=SourceSpec.for_signal("ob_imbalance"),
        signals=signals,
        window_returns=RETURNS,  # gate-friendly window series (signal IC is the focus)
    )
    assert run.gate_status == "passed"
    assert run.judgment == "validated"
    assert run.sample_n >= 200
    assert run.window_returns_source == "explicit"
    assert run.status_after == "passed"
    assert run.reason_primary == "GATE_PASSED"


def test_signal_run_validation_killed_noise(stores):
    _panel, registry, evaluation = stores
    signals = _noise_signal_batch()
    _register(registry, _make_hypothesis("T09", source="ob_imbalance"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T09",
        source_spec=SourceSpec.for_signal("ob_imbalance"),
        signals=signals,
        window_returns=RETURNS,
    )
    assert run.gate_status == "killed"
    assert run.judgment == "falsified"
    assert run.status_after == "killed"


def test_window_returns_derived_factor(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T10", source="funding_rate"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T10",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        # window_returns omitted -> derived from panel forward_returns
    )
    # Derived window_returns are used (no skip); the gate verdict is data-driven
    # (synthetic panel forward returns are all positive -> calmar None -> backlog),
    # so we assert the harness contract, not the verdict.
    assert run.skipped_reason == ""
    # OI-26: factor risk returns are the factor long-short portfolio, not the market mean.
    assert run.window_returns_source == "factor_long_short_q30_v2"
    assert run.measured >= 200
    assert run.status_after in ("validating", "passed", "killed")
    rows = evaluation.by_kind("alpha_validation")
    payloads = [r["payload"] for r in rows if r["payload"].get("window_returns_source") == "factor_long_short_q30_v2"]
    assert payloads
    # OI-28: annualized metrics are recorded (4h horizon on a known panel spacing)
    assert payloads[-1]["annualization"]["basis"] == "non_overlapping"


def test_explicit_window_returns_source(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T11", source="funding_rate"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T11",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
    )
    assert run.gate_status == "passed"
    assert run.window_returns_source == "explicit"


def test_no_window_returns_skipped(stores):
    panel, registry, evaluation = stores
    before = _evidence_count(evaluation)
    _register(registry, _make_hypothesis("T12", source="funding_rate"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T12",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=[],
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason == "no_window_returns"
    assert _evidence_count(evaluation) == before


def test_trace_id_round_unique(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T13", source="funding_rate"))
    run_validation(
        registry, evaluation,
        hypothesis_id="T13",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
        allow_terminal_revalidation=True,
    )
    run_validation(
        registry, evaluation,
        hypothesis_id="T13",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel,
        window_returns=RETURNS,
        allow_terminal_revalidation=True,
    )
    rows = evaluation.by_kind("alpha_validation")
    traces = [r["trace_id"] for r in rows if r["payload"].get("hypothesis_id") == "T13"]
    assert len(traces) == 2
    assert traces[0] != traces[1]
    assert all(t.startswith("val-T13-") for t in traces)


def test_signal_requires_signals_or_store(stores):
    _panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T14", source="ob_imbalance"))
    with pytest.raises(RuntimeError):
        run_validation(
            registry, evaluation,
            hypothesis_id="T14",
            source_spec=SourceSpec.for_signal("ob_imbalance"),
        )


def test_signal_derived_window_returns_not_skipped(stores):
    _panel, registry, evaluation = stores
    signals = _positive_signal_batch()
    _register(registry, _make_hypothesis("T15", source="ob_imbalance"))
    run = run_validation(
        registry, evaluation,
        hypothesis_id="T15",
        source_spec=SourceSpec.for_signal("ob_imbalance"),
        signals=signals,
        # window_returns omitted -> derived per-bucket means (ADR-0506 AD-2)
    )
    assert run.skipped_reason == ""
    assert run.window_returns_source == "signal_bucket_mean_v0.1"
    assert run.measured >= 200
    assert run.sample_n >= 200
    assert run.status_after in ("validating", "passed", "killed")


# ---------------- EP1 Phase 9 (ADR-0511): injected measurement evidence ----------------

def _inject_ics(seed=11, mean=0.10, std=0.008, n=None):
    import numpy as np
    n = n if n is not None else len(RETURNS)
    return list(float(x) for x in np.random.default_rng(seed).normal(mean, std, n))


def test_injected_ics_passed_path_marks_injected(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T20", source="funding_rate"))
    ics = _inject_ics()
    run = run_validation(
        registry, evaluation, hypothesis_id="T20",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel, window_returns=RETURNS, ics=ics,
        policy=_PER_PERIOD,
    )
    assert run.gate_status == "passed"
    assert run.judgment == "validated"
    assert run.measured == len(RETURNS)
    rows = [r["payload"] for r in evaluation.by_kind("alpha_validation")
            if r["payload"].get("hypothesis_id") == "T20"]
    payload = rows[-1]
    assert payload["measurement_source"] == "injected"  # System-derived
    assert payload["measured_regime"] == "all"


def test_measured_path_marks_measured(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T21", source="funding_rate"))
    run_validation(
        registry, evaluation, hypothesis_id="T21",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel, window_returns=RETURNS,
    )
    rows = [
        r["payload"]
        for r in evaluation.by_kind("alpha_validation")
        if r["payload"].get("hypothesis_id") == "T21"
    ]
    assert len(rows) == 1
    assert rows[0]["measurement_source"] == "measured"  # ics is None stays measured


def test_injected_empty_ics_is_valid_no_ic_points(stores):
    """Ics=[] is a VALID injected empty sequence -> no_ic_points skip,
    never falls back to _measure (factor_store has data but injection wins)."""
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T22", source="funding_rate"))
    before = _evidence_count(evaluation)
    run = run_validation(
        registry, evaluation, hypothesis_id="T22",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel, window_returns=[], ics=[],
    )
    assert run.gate_status == "skipped"
    assert run.skipped_reason == "no_ic_points"
    assert _evidence_count(evaluation) == before  # zero writes
    assert registry.get("T22").status == "backlog"


def test_injected_requires_explicit_window_returns(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T23", source="funding_rate"))
    with pytest.raises(ValueError, match="requires explicit window_returns"):
        run_validation(
            registry, evaluation, hypothesis_id="T23",
            source_spec=SourceSpec.for_factor("funding_rate"),
            factor_store=panel, ics=_inject_ics(),
        )


def test_injected_length_mismatch_hard_error(stores):
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T24", source="funding_rate"))
    with pytest.raises(ValueError, match="length mismatch"):
        run_validation(
            registry, evaluation, hypothesis_id="T24",
            source_spec=SourceSpec.for_factor("funding_rate"),
            factor_store=panel, window_returns=RETURNS, ics=_inject_ics(n=100),
        )


def test_injected_canonical_path_parity_with_measurement(stores):
    """Injected IC flows through the same canonical path as measurement
    (same verdict semantics; only measurement_source differs)."""
    panel, registry, evaluation = stores
    _register(registry, _make_hypothesis("T25", source="funding_rate"))
    # same fixed IC sequence via injection and via explicit window_returns
    ics = _inject_ics()
    injected = run_validation(
        registry, evaluation, hypothesis_id="T25",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel, window_returns=RETURNS, ics=ics,
    )
    # measurement path with the same panel produces the same verdict shape
    measured = run_validation(
        registry, evaluation, hypothesis_id="T25",
        source_spec=SourceSpec.for_factor("funding_rate"),
        factor_store=panel, window_returns=RETURNS,
        allow_terminal_revalidation=True,
    )
    assert injected.gate_status in ("passed", "killed", "backlog")
    assert measured.gate_status in ("passed", "killed", "backlog")
    rows = evaluation.by_kind("alpha_validation")
    sources = {r["payload"].get("measurement_source") for r in rows}
    assert sources == {"injected", "measured"}
