"""Production wiring harness (factor + signal paths).

Wires the generic IC measurement bridge into the validation chain:

    SourceSpec -> measure -> scorecard -> spec gate -> evidence
    -> lifecycle transition

Validation-engine components (build_scorecard / evaluate_hypothesis_gate /
record_validation_evidence / registry transitions) are REUSED unchanged
(ADR-EP1 + B1-B5 zero-change freeze). This module adds only the measurement
adapter, window_returns derivation and the guardrails.

Guardrails:
- Phase-1: factor hypotheses with effective_regime != "all" are NOT
  auto-validated (factor panel has no regime slicing yet) - skipped, no writes.
- Terminal hypotheses (passed / killed) are not re-validated by default
  (allow_terminal_revalidation=False) - skipped, no writes.
- No IC points measured -> skipped (no_ic_points).
- IC points measured but no window_returns derivable -> skipped
  (no_window_returns), instead of silently backlogging on missing
  sharpe/max_dd/calmar (ADR-0506 AD-2/AD-3).

window_returns semantics (ADR-0506 AD-2):
- factor path: per-ts net return of the factor long-short portfolio (top 30%
  long / bottom 30% short by factor value, flipped for expected_direction
  "short", 2 x PRODUCTION_CONSERVATIVE_TCA_BPS charged per period), aligned
  with the IC series ts (factor_long_short_q30_v2: ties held fractionally,
  OI-42 / HG-EVOLVE-1103; v1, OI-26 / HG-OPEN-1025, broke ties by the forward
  return).
  Until 2026-10-25 it was the equal-weight cross-sectional forward-return mean
  (equal_weight_cross_sectional_v0.1), i.e. the market, the same for every
  factor; that evidence keeps its label and is not recomputed.
- signal path: per-bucket mean return_pct aligned with the per-bucket IC
  series (signal_bucket_mean_v0.1); serialization per ADR-0506 AD-1.
- Explicit window_returns overrides derivation (window_returns_source=explicit).

trace_id (ADR-0506 AD-4): default is per-run unique
(val-<hypothesis_id>-<UTC microseconds>) so multi-round validation records
stay distinguishable; idempotency is guaranteed by the guardrails, not by
trace_id.

Entry points:
- run_validation: measure + gate + evidence + lifecycle in one call.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Callable, Literal

from sigforge.layer7_evolution.alpha.governance import evaluate_hypothesis_gate
from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import (
    LONG_SHORT_QUANTILE,
    factor_ic_series_with_returns,
    factor_long_short_returns,
    measure_ic_series,
    signal_ic_series_with_returns,
)
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import build_scorecard
from sigforge.layer7_evolution.alpha.spec import SourceSpec, ValidationSpec

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        AlphaHypothesis,
        HypothesisRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

_TERMINAL_STATUSES = frozenset({"passed", "killed"})

# Killed-reason mapping shared with experiment.py (B3 parity): sample-class
# failures -> SAMPLE_INSUFFICIENT; everything else -> IC_BELOW_RANGE.
_SAMPLE_CLASS_CHECKS = frozenset({"sample_n", "sample_quality"})

WINDOW_RETURNS_FACTOR_LEGACY = "equal_weight_cross_sectional_v0.1"  # before OI-26
# v1 (OI-26) broke factor ties by the forward return; v2 holds a tied group
# fractionally (OI-42, HG-EVOLVE-1103 D1). Recorded v1 evidence is not recomputed;
# measure.TIES_BY_FORWARD_RETURN reproduces it.
WINDOW_RETURNS_FACTOR_V1 = f"factor_long_short_q{int(LONG_SHORT_QUANTILE * 100)}_v1"
WINDOW_RETURNS_FACTOR = f"factor_long_short_q{int(LONG_SHORT_QUANTILE * 100)}_v2"
WINDOW_RETURNS_SIGNAL = "signal_bucket_mean_v0.1"
WINDOW_RETURNS_EXPLICIT = "explicit"


@dataclass(frozen=True)
class ValidationRun:
    """Outcome of one production-wiring validation attempt.

    skipped_reason is non-empty when the run did NOT touch any store
    (guardrail rejection, no IC points, or no window_returns).
    """

    hypothesis_id: str
    measured: int
    gate_status: Literal["passed", "killed", "backlog", "skipped"]
    judgment: str | None
    ic_mean: float | None
    normalized_ic_mean: float | None
    sample_n: int
    status_after: str | None
    reason_primary: str | None
    window_returns_source: str = ""
    skipped_reason: str = ""

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "measured": self.measured,
            "gate_status": self.gate_status,
            "judgment": self.judgment,
            "ic_mean": self.ic_mean,
            "normalized_ic_mean": self.normalized_ic_mean,
            "sample_n": self.sample_n,
            "status_after": self.status_after,
            "reason_primary": self.reason_primary,
            "window_returns_source": self.window_returns_source,
            "skipped_reason": self.skipped_reason,
        }


def _killed_reason(failed_checks: list[str]) -> str:
    if any(check in _SAMPLE_CLASS_CHECKS for check in failed_checks):
        return "SAMPLE_INSUFFICIENT"
    return "IC_BELOW_RANGE"


def _trace_id_for(hypothesis_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    return f"val-{hypothesis_id}-{stamp}"


def build_ics(
    source_spec: SourceSpec,
    *,
    factor_store=None,
    exchange: str = "binance",
) -> list[float]:
    """Measure a FACTOR-path IC series via the generic bridge (Phase 1 API).

    Returns [] when no IC points could be measured (insufficient data).
    """
    points = measure_ic_series(source_spec, factor_store=factor_store, exchange=exchange)
    return [p.ic for p in points]


def factor_window_returns(
    factor_store,
    *,
    exchange: str,
    horizon: str,
    ics_ts: list[str],
) -> list[float]:
    """Derive per-ts equal-weight cross-sectional forward-return means.

    ADR-0506 AD-2 (factor branch): aligned with the measured IC series - every
    IC ts has forward returns (IC computation required len(forward) >= 3), so
    a mean is always present.

    Kept as the legacy/reference implementation and P4 parity
    oracle (zero-deletion discipline). Production callers (``_measure``) now
    use ``factor_ic_series_with_returns``; this function is retained for
    oracle tests and any legacy consumers.
    """
    returns: list[float] = []
    for ts in ics_ts:
        fwd = factor_store.load_forward_returns(ts=ts, exchange=exchange, horizon=horizon)
        vals = [v for v in fwd.values() if v is not None]
        returns.append(sum(vals) / len(vals) if vals else 0.0)
    return returns


def can_auto_validate(
    *,
    effective_regime: str,
    current_status: str,
    allow_terminal_revalidation: bool = False,
) -> tuple[bool, str]:
    """Guardrails. Returns (ok, skip_reason).

    ADR-0509 AD-8: regime is no longer a skip reason - regime-specific
    hypotheses enter auto-validation (sliced by point-in-time labels).
    Terminal hypotheses are still not re-validated by default.
    """
    if current_status in _TERMINAL_STATUSES and not allow_terminal_revalidation:
        return False, "already_terminal"
    return True, ""


def _median_spacing_hours(timestamps: list[str]) -> float | None:
    parsed = []
    for ts in timestamps:
        try:
            parsed.append(datetime.fromisoformat(str(ts).replace("Z", "+00:00")))
        except ValueError:
            return None
    gaps = sorted(abs((b - a).total_seconds()) / 3600 for a, b in zip(parsed, parsed[1:]))
    gaps = [g for g in gaps if g > 0]
    return gaps[len(gaps) // 2] if gaps else None


def _horizon_hours(horizon: str) -> float | None:
    """'4h' / '1d' -> hours; anything else is unknown (never guessed)."""
    text = str(horizon or "").strip().lower()
    unit = {"h": 1, "d": 24}.get(text[-1:]) if text else None
    try:
        return float(text[:-1]) * unit if unit else None
    except ValueError:
        return None


def _measure(
    source_spec: SourceSpec,
    *,
    factor_store=None,
    signals=None,
    signal_store=None,
    symbol: str = "",
    since_iso: str | None = None,
    exchange: str = "binance",
    bucket_width: str = "1d",
    regime: str = "all",
    label_provider=None,
    min_oos_samples: int | None = None,
    expected_direction: str = "long",
) -> tuple[list[float], list[float] | None, str | None, float | None]:
    """Measure IC series + derive aligned window_returns for any SourceSpec.

    Returns (ics, window_returns, window_returns_source, sample_spacing_hours).
    window_returns is None only when measurement produced no IC points (nothing
    to align); the spacing (median gap between IC timestamps) is None when it
    cannot be measured.
    """
    if source_spec.factor_id is not None:
        if factor_store is None:
            raise RuntimeError("factor_store is required for factor source specs")
        points, returns = factor_ic_series_with_returns(
            factor_store,
            exchange=exchange,
            factor_id=source_spec.factor_id,
            horizon=source_spec.horizon,
            window_days=source_spec.window_days,
            regime=regime,
            label_provider=label_provider,
            since_iso=since_iso,
            min_points=min_oos_samples if since_iso is not None else None,
        )
        ics = [p.ic for p in points]
        if not ics:
            return [], None, None, None
        timestamps = [p.ts for p in points]
        long_short = factor_long_short_returns(
            factor_store,
            exchange=exchange,
            factor_id=source_spec.factor_id,
            horizon=source_spec.horizon,
            timestamps=timestamps,
            expected_direction=expected_direction,
            cost_bps=PRODUCTION_CONSERVATIVE_TCA_BPS,
        )
        return ics, long_short, WINDOW_RETURNS_FACTOR, _median_spacing_hours(timestamps)

    if source_spec.signal_spec is not None:
        if signals is None:
            if signal_store is None or not symbol:
                raise RuntimeError(
                    "signals or (signal_store, symbol) are required for signal source specs"
                )
            since = since_iso or (
                datetime.now(timezone.utc) - timedelta(days=source_spec.window_days)
            ).isoformat()
            signals = signal_store.evaluated_in_window(symbol=symbol, since_iso=since)
        if regime != "all" and label_provider is not None:
            # ADR-0509 AD-3: keep only signals whose PIT label matches the
            # declared regime (label ts granularity = calendar day, matching
            # signal buckets). analysis_signals.regime is NEVER read here (AD-1).
            signals = [
                s for s in signals
                if label_provider(str(getattr(s, "created_at", ""))[:10]) == regime
            ]
        points, bucket_returns = signal_ic_series_with_returns(
            signals, bucket_width=bucket_width
        )
        ics = [p.ic for p in points]
        if not ics:
            return [], None, None, None
        return ics, bucket_returns, WINDOW_RETURNS_SIGNAL, 24.0  # one bucket per calendar day

    raise RuntimeError("source spec must declare factor_id or signal_spec")


def run_validation(
    registry: "HypothesisRegistry",
    evaluation: "EvaluationLedger",
    *,
    hypothesis_id: str,
    source_spec: SourceSpec,
    factor_store=None,
    signals=None,
    signal_store=None,
    symbol: str = "",
    since_iso: str | None = None,
    window_returns: list[float] | None = None,
    exchange: str = "binance",
    trace_id: str = "",
    is_oos: str = "OOS",
    allow_terminal_revalidation: bool = False,
    bucket_width: str = "1d",
    regime: str | None = None,
    label_provider=None,
    ics: list[float] | None = None,
    min_oos_samples: int = 200,
    evidence_type: str = "",
    policy: ValidationPolicy | None = None,
) -> ValidationRun:
    """One production-wiring validation run (measure -> gate -> evidence -> state).

    Only effective_regime == "all" hypotheses are validated (regime slicing
    lands later). Writes mirror the canonical chain (ADR-0511): backlog
    verdicts record evidence and move the hypothesis to validating; passed /
    killed additionally append a terminal lifecycle event.
    """
    hypothesis = registry.get(hypothesis_id)
    if hypothesis is None:
        raise RuntimeError(f"hypothesis {hypothesis_id} not registered")
    effective_regime = regime if regime is not None else hypothesis.effective_regime
    # Injected Measurement Evidence / Test Override (ADR-0511 AD-1):
    # ics=None -> real _measure; ics=[] is a VALID injected empty sequence
    # (None != empty) that flows through the exact same canonical path.
    injected = ics is not None
    ok, skip_reason = can_auto_validate(
        effective_regime=hypothesis.effective_regime,
        current_status=hypothesis.status,
        allow_terminal_revalidation=allow_terminal_revalidation,
    )
    if not ok:
        return ValidationRun(
            hypothesis_id=hypothesis_id, measured=0, gate_status="skipped",
            judgment=None, ic_mean=None, normalized_ic_mean=None, sample_n=0,
            status_after=hypothesis.status, reason_primary=None,
            skipped_reason=skip_reason,
        )

    if injected:
        # ADR-0511 AD-3: injected evidence requires explicit window_returns
        # with length == len(ics) (hard error, never silently aligned).
        if window_returns is None:
            raise ValueError("injected ics requires explicit window_returns")
        if len(window_returns) != len(ics):
            raise ValueError(
                f"injected ics/window_returns length mismatch: "
                f"{len(ics)} != {len(window_returns)}"
            )
        measurement_ics = ics
        derived_returns = None
        derived_source = None
        sample_spacing = None
    else:
        measurement_ics, derived_returns, derived_source, sample_spacing = _measure(
            source_spec,
            factor_store=factor_store,
            signals=signals,
            signal_store=signal_store,
            symbol=symbol,
            since_iso=since_iso,
            exchange=exchange,
            bucket_width=bucket_width,
            regime=effective_regime,
            label_provider=label_provider,
            min_oos_samples=min_oos_samples,
            expected_direction=hypothesis.expected_direction,
        )
    if not measurement_ics:
        return ValidationRun(
            hypothesis_id=hypothesis_id, measured=0, gate_status="skipped",
            judgment=None, ic_mean=None, normalized_ic_mean=None, sample_n=0,
            status_after=hypothesis.status, reason_primary=None,
            skipped_reason="no_ic_points",
        )

    # H07 OOS campaign guard: a cutoff-filtered factor run must fail closed
    # (zero writes) until it can measure >= min_oos_samples post-cutoff IC
    # points. Only applies to real factor measurements with an explicit
    # since_iso; default (since_iso=None) and injected-evidence paths are
    # byte-for-byte unchanged.
    if (
        since_iso is not None
        and source_spec.factor_id is not None
        and not injected
        and len(measurement_ics) < min_oos_samples
    ):
        return ValidationRun(
            hypothesis_id=hypothesis_id,
            measured=len(measurement_ics),
            gate_status="skipped",
            judgment=None,
            ic_mean=None,
            normalized_ic_mean=None,
            sample_n=0,
            status_after=hypothesis.status,
            reason_primary=None,
            skipped_reason=(
                f"insufficient_oos_samples:{len(measurement_ics)}<{min_oos_samples}"
            ),
        )

    if window_returns is not None:
        wr_source = WINDOW_RETURNS_EXPLICIT
        wr = window_returns
    else:
        wr_source = derived_source or ""
        wr = derived_returns or []
    if not wr:
        return ValidationRun(
            hypothesis_id=hypothesis_id, measured=len(measurement_ics), gate_status="skipped",
            judgment=None, ic_mean=None, normalized_ic_mean=None, sample_n=0,
            status_after=hypothesis.status, reason_primary=None,
            skipped_reason="no_window_returns",
        )

    spec = ValidationSpec(
        hypothesis=hypothesis, source_spec=source_spec, policy=policy or ValidationPolicy()
    )
    card = build_scorecard(
        hypothesis_id=hypothesis_id,
        ics=measurement_ics,
        window_returns=wr,
        is_oos=is_oos,
        # OI-28 / HG-OI02-1026: annualized metrics, judged by the gate unless
        # the policy's risk_metric_basis is "per_period".
        return_horizon_hours=_horizon_hours(source_spec.horizon),
        sample_spacing_hours=sample_spacing,
    )
    verdict = evaluate_hypothesis_gate(card, spec)
    evidence = ValidationEvidence.from_validation(
        hypothesis=hypothesis, card=card, verdict=verdict, spec=spec,
        window_returns_source=wr_source,
        measured_regime=effective_regime,
        measurement_source="injected" if injected else "measured",
        window_returns=wr,
        horizon=source_spec.horizon,
        evidence_type=evidence_type,
    )
    record_validation_evidence(
        evaluation, evidence,
        trace_id=trace_id or _trace_id_for(hypothesis_id),
        regime=effective_regime,  # ledger top-level = measured_regime (ADR-0509 HR-2)
    )

    registry.update_status(
        hypothesis_id, "validating", reason_primary="SAMPLE_INSUFFICIENT",
        evidence="validation started",
    )
    reason_primary: str | None = None
    if verdict.status == "passed":
        registry.update_status(
            hypothesis_id, "passed", reason_primary="GATE_PASSED",
            evidence="gate verdict=passed",
        )
        reason_primary = "GATE_PASSED"
    elif verdict.status == "killed":
        reason = _killed_reason(verdict.failed_checks)
        registry.update_status(
            hypothesis_id, "killed", reason_primary=reason,
            evidence="gate verdict=killed",
        )
        reason_primary = reason
    after = registry.get(hypothesis_id)
    return ValidationRun(
        hypothesis_id=hypothesis_id,
        measured=len(measurement_ics),
        gate_status=verdict.status,
        judgment=verdict.judgment,
        ic_mean=card.ic_mean,
        normalized_ic_mean=evidence.normalized_ic_mean,
        sample_n=card.sample_n,
        status_after=after.status if after else None,
        reason_primary=reason_primary,
        window_returns_source=wr_source,
    )



def canonical_source_identity(
    source_type: str, source: str
) -> tuple[str, str] | None:
    """Canonical (source_type, normalized_source) for contract identity (ADR-0508 C2).

    signal sources strip the legacy 'signal:' prefix; explicit factor combined
    with a legacy signal prefix is a contract conflict (C1) and returns None.
    symbol never participates in the canonical identity (validation execution
    context only). Legacy (empty source_type) infers: 'signal:' prefix ->
    signal, bare string -> factor (D4=A).
    """
    if source_type == "factor":
        if source.startswith("signal:"):
            return None
        return ("factor", source)
    if source_type == "signal":
        if source.startswith("signal:"):
            return ("signal", source[len("signal:"):])
        return ("signal", source)
    if source_type == "":
        if source.startswith("signal:"):
            return ("signal", source[len("signal:"):])
        return ("factor", source)
    return None

def resolve_auto_validation_source(
    hypothesis: "AlphaHypothesis",
) -> tuple[SourceSpec | None, str]:
    """Source resolution for round-start auto-validation (ADR-0508 AD-4 / C1).

    Four-level precedence (deterministic pure function):
    1. explicit source_type: factor -> for_factor; signal -> for_signal
       (legacy 'signal:' prefix stripped); model/unknown -> unsupported.
    2. canonical bare source (no prefix) -> factor (default mapping).
    3. legacy: empty source_type + 'signal:' prefix -> signal (stripped).
    4. explicit source_type conflicting with legacy prefix
       (factor + 'signal:...') -> contract_source_conflict; anything else
       unparseable -> unsupported_source.

    Every skip here is NOT a kill: it never writes evidence/lifecycle and
    never changes status; the round simply reports the reason (C3/C6).
    """
    source_type = getattr(hypothesis, "source_type", "") or ""
    source = hypothesis.source
    if source_type == "factor":
        if source.startswith("signal:"):
            return None, "contract_source_conflict"
        return SourceSpec.for_factor(source), ""
    if source_type == "signal":
        normalized = source[len("signal:"):] if source.startswith("signal:") else source
        if not normalized:
            return None, "unsupported_source"
        return SourceSpec.for_signal(normalized), ""
    if source_type:
        # explicit model or unknown value: no automatic validation path
        return None, "unsupported_source"
    # legacy: empty source_type (D4=A read-time inference)
    if source.startswith("signal:"):
        normalized = source[len("signal:"):]
        if not normalized:
            return None, "unsupported_source"
        return SourceSpec.for_signal(normalized), ""
    if ":" in source:
        return None, "unsupported_source"
    return SourceSpec.for_factor(source), ""


def make_validate_hook(
    registry: "HypothesisRegistry",
    evaluation: "EvaluationLedger",
    factor_store,
    *,
    signal_store=None,
    default_symbol: str = "BTC/USDT",
    exchange: str = "binance",
    label_provider=None,
) -> Callable[["AlphaHypothesis"], ValidationRun]:
    """Return the canonical round validation hook (ADR-0507 AD-2 / ADR-0508 AD-3).

    Truth-write chain: validate_hook -> run_validation -> EvaluationLedger /
    LifecycleLedger. The hook is the sole writer of validation truth inside a
    round; run_round never writes verdict/lifecycle events itself.

    Factor path: source_spec.factor_id -> run_validation(factor_store=...).
    Signal path: source_spec.signal_spec -> run_validation(signal_store=...,
    symbol=...). symbol coverage chain (ADR-0508 C4/C5): hypothesis.symbol >
    default_symbol; missing symbol or un-wired signal_store ->
    signal_auto_validation_deferred (zero writes). factor never consumes symbol.

    Skips (guardrail / deferred / unsupported / contract_source_conflict /
    no_ic_points / no_window_returns) write nothing (C3/C6).
    """
    def hook(hypothesis: "AlphaHypothesis") -> ValidationRun:
        spec, reason = resolve_auto_validation_source(hypothesis)
        if spec is None:
            return ValidationRun(
                hypothesis_id=hypothesis.hypothesis_id,
                measured=0,
                gate_status="skipped",
                judgment=None,
                ic_mean=None,
                normalized_ic_mean=None,
                sample_n=0,
                status_after=hypothesis.status,
                reason_primary=None,
                skipped_reason=reason,
            )
        if spec.signal_spec is not None:
            if signal_store is None:
                return _skip_run(hypothesis, "signal_auto_validation_deferred")
            symbol = getattr(hypothesis, "symbol", "") or default_symbol
            if not symbol:
                return _skip_run(hypothesis, "signal_auto_validation_deferred")
            return run_validation(
                registry,
                evaluation,
                hypothesis_id=hypothesis.hypothesis_id,
                source_spec=spec,
                signal_store=signal_store,
                symbol=symbol,
                exchange=exchange,
                regime=hypothesis.effective_regime,
                label_provider=label_provider,
            )
        return run_validation(
            registry,
            evaluation,
            hypothesis_id=hypothesis.hypothesis_id,
            source_spec=spec,
            factor_store=factor_store,
            exchange=exchange,
            regime=hypothesis.effective_regime,
            label_provider=label_provider,
        )

    return hook


def _skip_run(
    hypothesis: "AlphaHypothesis", reason: str
) -> ValidationRun:
    """Zero-write skipped ValidationRun (shared by hook skip branches)."""
    return ValidationRun(
        hypothesis_id=hypothesis.hypothesis_id,
        measured=0,
        gate_status="skipped",
        judgment=None,
        ic_mean=None,
        normalized_ic_mean=None,
        sample_n=0,
        status_after=hypothesis.status,
        reason_primary=None,
        skipped_reason=reason,
    )
