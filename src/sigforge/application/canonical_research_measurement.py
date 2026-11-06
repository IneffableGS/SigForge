"""Slice C — Canonical Measurement -> ResearchEvidence orchestration.

Single canonical route for signal-research measurement:

    admitted ResearchRun (+ dataset files)
      -> byte-identity re-verification
      -> OOS measurement (H03 MA-crossover rule, vs02b-ma-crossover-v1)
      -> existing edge statistics (untouched)
      -> existing evidence validator (untouched)
      -> AlphaEvidence + EvidenceIdentityV1 (+ persistence)

Not this module'"'"'s job (other planes, honestly blocked elsewhere):

* contracts/ResearchEvidence (M2 economic / validation-run planes: need LOCKED
  unit + REAL_EXCHANGE_FILL samples or a real validation-lifecycle run;
  zero fills exist, so those preconditions fail closed — recorded, not built).
* Claim / Qualification / Certification (Slice D+).

No new identity namespace. No certification gating here.
No execution contact. No synthetic data.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.dataset_manifest import verify_dataset_identity
from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.layer7_evolution.alpha.evidence_pipeline import (
    OosPoint,
    compute_measured_edge,
)
from sigforge.layer7_evolution.alpha.evidence_validation import (
    validate_alpha_evidence,
)

MEASUREMENT_PROTOCOL_VERSION = "vs02b-ma-crossover-v1"
EVIDENCE_TYPE_DECLARED = "RESEARCH_OOS_EDGE"


class CanonicalMeasurementError(RuntimeError):
    """Canonical measurement failed fail-closed (no partial evidence)."""


@dataclass(frozen=True)
class MeasurementResult:
    run: Any
    points: tuple
    evidence: Any
    identity: EvidenceIdentityV1
    stats: dict
    record: dict
    economic_qualified: Any = None
    economic_qualification_error: str | None = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _moving_average(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = []
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= window:
            total -= values[i - window]
        out.append(total / window if i + 1 >= window else None)
    return out


def measure_oos(bars: list[dict[str, Any]], *, ma_fast: int = 20,
                ma_slow: int = 50, horizon_bars: int = 6) -> list[OosPoint]:
    """H03 MA-crossover rule on closes -> OOS points (deterministic)."""
    closes = [float(bar["close"]) for bar in bars]
    fast = _moving_average(closes, ma_fast)
    slow = _moving_average(closes, ma_slow)
    log_returns = [
        math.log(closes[i] / closes[i - 1]) if closes[i - 1] > 0 else 0.0
        for i in range(1, len(closes))
    ]
    vols = []
    for i in range(len(closes)):
        window = log_returns[max(0, i - 24):i] or [0.0]
        mean = sum(window) / len(window)
        vols.append(math.sqrt(sum((x - mean) ** 2 for x in window) / len(window)))
    median_vol = sorted(vols)[len(vols) // 2]
    points: list[OosPoint] = []
    for i in range(ma_slow, len(closes) - horizon_bars):
        fast_value, slow_value = fast[i], slow[i]
        if fast_value is None or slow_value is None:
            continue
        long_signal = fast_value > slow_value
        forward = closes[i + horizon_bars] / closes[i] - 1.0
        timestamp = datetime.fromtimestamp(
            int(bars[i]["timestamp"]) / 1000, tz=timezone.utc
        ).isoformat()
        points.append(OosPoint(
            ts=timestamp,
            raw_prob=1.0 if long_signal else 0.0,
            label=1 if forward > 0.001 else 0,
            forward_return=forward,
            regime="high_volatility" if vols[i] > median_vol else "ranging",
        ))
    if not points:
        raise CanonicalMeasurementError("MEASUREMENT_OOS_EMPTY")
    return points


def _require_finite(points: list[OosPoint]) -> None:
    """Orchestration-boundary guard: statistics receive finite inputs only."""
    import math as _math
    for point in points:
        raw_prob = getattr(point, "raw_prob", None)
        if raw_prob is None:
            raise CanonicalMeasurementError("MEASUREMENT_RAW_PROB_MISSING")
        for value in (raw_prob, point.forward_return):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise CanonicalMeasurementError("MEASUREMENT_NON_FINITE")
            if not _math.isfinite(float(value)):
                raise CanonicalMeasurementError("MEASUREMENT_NON_FINITE")
        if point.label not in (0, 1):
            raise CanonicalMeasurementError("MEASUREMENT_NON_FINITE")


def build_evidence(points: list[OosPoint], *, run: Any, dataset_ref: str,
                   hypothesis_id: str, horizon_bars: int,
                   cost_bps: float) -> dict[str, Any]:
    """OOS points -> measured edge -> AlphaEvidence -> EvidenceIdentityV1."""
    _require_finite(points)
    stats = compute_measured_edge(points, cost_bps=cost_bps, min_samples=10)
    long_returns = [p.forward_return for p in points if p.raw_prob > 0.5]
    trace_id = fingerprint({
        "fingerprint_target": "vs02b-evidence-trace-v1",
        "research_run_id": run.research_run_id,
        "dataset_ref": dataset_ref,
        "hypothesis_id": hypothesis_id,
        "protocol": MEASUREMENT_PROTOCOL_VERSION,
    })
    record = {
        "measurement_source": "measured",
        "hypothesis_id": hypothesis_id,
        "window_returns": long_returns,
        "window_returns_source": dataset_ref,
        "evidence_type": EVIDENCE_TYPE_DECLARED,
        "sample_n": len(long_returns),
        "horizon": str(horizon_bars),
        "timestamp": _utc_now(),
        "_evidence_trace_id": trace_id,
    }
    evidence = validate_alpha_evidence(record, hypothesis_id=hypothesis_id, tca_bps=cost_bps)
    if evidence is None:
        raise CanonicalMeasurementError("MEASUREMENT_EVIDENCE_INVALID")
    identity = _evidence_identity_for_measurement(
        run,
        horizon_bars=horizon_bars,
        sample_n=len(long_returns),
        trace_id=trace_id,
    )
    return {"evidence": evidence, "identity": identity, "stats": stats, "record": record}


def _evidence_identity_for_measurement(
    run: Any, *, horizon_bars: int, sample_n: int, trace_id: str,
) -> EvidenceIdentityV1:
    """Build the existing EvidenceIdentityV1 fields for this measurement."""
    return EvidenceIdentityV1(
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_id=run.sequence_ref.sequence_id,
        sequence_fingerprint=run.sequence_ref.sequence_fingerprint,
        research_unit_ref=run.research_unit_ref,
        lock_sha256=run.lock_sha256,
        dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        production_hypothesis_id="no-production-counterpart",
        economic_unit_version=run.economic_unit_version,
        evidence_type=EVIDENCE_TYPE_DECLARED,
        horizon=horizon_bars,
        sample_n=sample_n,
        validation_trace_ids=(trace_id,),
    )


def measure_event_direction_oos(
    bars: list[dict[str, Any]],
    events: list[Any],
    *,
    direction: int,
    horizon_bars: int,
) -> list[OosPoint]:
    """Directional event-subset OOS measurement (H03 v1 contract).

    One direction only (+1 LONG / -1 SHORT): selects matching crossover
    events, enters at the first bar AFTER the signal bar, and measures the
    forward return over ``horizon_bars`` from entry. Signal-bar return never
    enters the window. Events without enough future bars are skipped
    (fail-closed, no partial points). Regime conditioning (trending filter)
    belongs to a later slice; points carry an empty regime here.
    """
    if direction not in (1, -1):
        raise ValueError(f"direction must be +1 (LONG) or -1 (SHORT), got {direction!r}")
    if not isinstance(horizon_bars, int) or isinstance(horizon_bars, bool) or horizon_bars <= 0:
        raise ValueError(f"horizon_bars must be a positive int, got {horizon_bars!r}")
    points: list[OosPoint] = []
    for event in events:
        if getattr(event, "direction", None) != direction:
            continue
        index = int(getattr(event, "index", -1))
        entry = index + 1
        exit = entry + horizon_bars
        if index < 0 or exit >= len(bars):
            continue
        try:
            entry_close = float(bars[entry]["close"])
            exit_close = float(bars[exit]["close"])
        except (KeyError, TypeError, ValueError):
            continue
        if entry_close <= 0:
            continue
        forward = exit_close / entry_close - 1.0
        if not math.isfinite(forward):
            continue
        timestamp = datetime.fromtimestamp(
            int(bars[index]["timestamp"]) / 1000, tz=timezone.utc
        ).isoformat()
        points.append(OosPoint(
            ts=timestamp,
            raw_prob=1.0 if direction == 1 else 0.0,
            label=1 if forward > 0.001 else 0,
            forward_return=forward,
            regime="",
        ))
    return points


def filter_events_by_regime(
    bars: list[dict[str, Any]],
    events: list[Any],
    *,
    label_fn: Any,
    regimes: tuple[str, ...] = ("trending",),
    lookback: int = 60,
    symbol: str = "",
) -> list[Any]:
    """Keep events whose PIT regime label (window ending at the signal bar) matches.

    ``label_fn(window, symbol=...)`` receives only bars[:signal+1] (never
    future bars). Events without a full lookback window are skipped. Pure.
    """
    if not isinstance(lookback, int) or isinstance(lookback, bool) or lookback <= 0:
        raise ValueError(f"lookback must be a positive int, got {lookback!r}")
    wanted = set(regimes)
    kept: list[Any] = []
    for event in events:
        index = int(getattr(event, "index", -1))
        if index + 1 < lookback or index >= len(bars):
            continue
        window = bars[index - lookback + 1:index + 1]
        if label_fn(window, symbol=symbol) in wanted:
            kept.append(event)
    return kept


def build_directional_evidence(
    *,
    points: list[Any],
    direction: int,
    run: Any,
    dataset_ref: str,
    hypothesis_id: str,
    horizon_bars: int,
    cost_bps: float,
    protocol: str = "h03-v1-event-v1",
) -> dict[str, Any]:
    """One direction subset -> measured edge -> AlphaEvidence -> EvidenceIdentityV1.

    Direction separation is extensional: each call consumes exactly one
    direction subset, and the trace fingerprint binds the direction, so LONG
    and SHORT always yield distinct identities. Reuses the existing edge
    statistics and evidence validator untouched.
    """
    from sigforge.layer7_evolution.alpha.evidence_pipeline import (
        compute_measured_edge,
    )
    from sigforge.layer7_evolution.alpha.evidence_validation import (
        validate_alpha_evidence,
    )

    if direction not in (1, -1):
        raise ValueError(f"direction must be +1 (LONG) or -1 (SHORT), got {direction!r}")
    if not points:
        raise CanonicalMeasurementError("DIRECTIONAL_EVIDENCE_EMPTY")
    for point in points:
        raw_prob = getattr(point, "raw_prob", None)
        if raw_prob is None:
            raise CanonicalMeasurementError("DIRECTIONAL_EVIDENCE_RAW_PROB_MISSING")
        prob = float(raw_prob)
        if (prob > 0.5) != (direction == 1):
            raise CanonicalMeasurementError("DIRECTIONAL_EVIDENCE_MIXED_DIRECTIONS")
    _require_finite(points)
    stats = compute_measured_edge(points, cost_bps=cost_bps, min_samples=10)
    signed = [
        float(p.forward_return) if direction == 1 else -float(p.forward_return)
        for p in points
    ]
    trace_id = fingerprint({
        "fingerprint_target": "h03-v1-directional-evidence-trace-v1",
        "research_run_id": run.research_run_id,
        "dataset_ref": dataset_ref,
        "hypothesis_id": hypothesis_id,
        "protocol": protocol,
        "direction": direction,
        "horizon_bars": int(horizon_bars),
    })
    record = {
        "measurement_source": "measured",
        "hypothesis_id": hypothesis_id,
        "window_returns": signed,
        "window_returns_source": dataset_ref,
        "evidence_type": EVIDENCE_TYPE_DECLARED,
        "sample_n": len(signed),
        "horizon": str(horizon_bars),
        "direction": direction,
        "timestamp": _utc_now(),
        "_evidence_trace_id": trace_id,
    }
    evidence = validate_alpha_evidence(record, hypothesis_id=hypothesis_id, tca_bps=cost_bps)
    if evidence is None:
        raise CanonicalMeasurementError("DIRECTIONAL_EVIDENCE_INVALID")
    identity = EvidenceIdentityV1(
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_id=run.sequence_ref.sequence_id,
        sequence_fingerprint=run.sequence_ref.sequence_fingerprint,
        research_unit_ref=run.research_unit_ref,
        lock_sha256=run.lock_sha256,
        dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        production_hypothesis_id="no-production-counterpart",
        economic_unit_version=run.economic_unit_version,
        evidence_type=EVIDENCE_TYPE_DECLARED,
        horizon=int(horizon_bars),
        sample_n=len(signed),
        validation_trace_ids=(trace_id,),
    )
    return {"evidence": evidence, "identity": identity, "stats": stats, "record": record}


def _read_bars(dataset_dir: Path) -> list[dict[str, Any]]:
    bars_path = dataset_dir / "bars.jsonl"
    if not bars_path.is_file():
        raise CanonicalMeasurementError("MEASUREMENT_DATASET_MISSING")
    try:
        return [json.loads(line) for line in bars_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except Exception as exc:
        raise CanonicalMeasurementError("MEASUREMENT_DATASET_UNREADABLE") from exc


def measure_admitted_run(*, run: Any, dataset_dir: Path | str, run_root: Path | str,
                         hypothesis_id: str, dataset_ref: str,
                         ma_fast: int = 20, ma_slow: int = 50,
                         horizon_bars: int = 6,
                         cost_bps: float = 17.0,
                         persist_artifacts: bool = True) -> MeasurementResult:
    """Measure a canonical run: verify bytes -> read own files -> measure -> evidence.

    The bars measured are ALWAYS re-read from the run'"'"'s dataset files after
    byte-identity re-verification — there is no bars-injection path, so
    measurement cannot detach from the run (fail-closed Cases A/C).
    """
    dataset_dir = Path(dataset_dir)
    run_root = Path(run_root)
    byte_ok, reasons = verify_dataset_identity(run.dataset_identity, root=dataset_dir)
    if not byte_ok:
        raise CanonicalMeasurementError(
            "MEASUREMENT_DATASET_UNVERIFIED:" + ",".join(reasons))
    bars = _read_bars(dataset_dir)
    points = measure_oos(bars, ma_fast=ma_fast, ma_slow=ma_slow, horizon_bars=horizon_bars)
    produced = build_evidence(points, run=run, dataset_ref=dataset_ref,
                              hypothesis_id=hypothesis_id, horizon_bars=horizon_bars,
                              cost_bps=cost_bps)
<<<<<<< HEAD
    _write_json(run_root / "evidence" / "alpha_evidence.json", {
        "evidence": produced["evidence"].to_dict(),
        "record": produced["record"],
        "long_stats": produced["stats"]["long"],
        "short_stats": produced["stats"]["short"],
    })
    _write_json(run_root / "evidence_identity.json",
                json.loads(produced["identity"].model_dump_json()))
    _eq_trace = str(produced["evidence"].evidence_fingerprints.get("validation_trace_id", "") or "")
    _eq_error = None
    _eq = None
    try:
        from sigforge.application.economic_truth_production import (
            build_economic_model,
            economic_qualified_to_artifact_payload,
            qualify_evidence,
        )
        from sigforge.contracts.economic_scenario import conservative_scenario
        _eq_scenario = conservative_scenario()
        _eq_model = build_economic_model(evidence=produced["evidence"], scenario=_eq_scenario)
        _eq = qualify_evidence(evidence=produced["evidence"], scenario=_eq_scenario, model=_eq_model, evidence_ref=str(produced["evidence"].evidence_fingerprints.get("validation_trace_id", "") or ""), validation_scope="research-oos")
        if _eq_model is None:
            _eq_error = "ECONOMIC_MODEL_UNBUILDABLE"
        else:
            _eq = qualify_evidence(evidence=produced["evidence"], scenario=_eq_scenario, model=_eq_model, evidence_ref=_eq_trace, validation_scope="research-oos")
            if _eq is None:
                _eq_error = "ECONOMIC_QUALIFICATION_UNPRODUCIBLE"
    except Exception as exc:
        _eq = None
        _eq_error = "ECONOMIC_QUALIFICATION_EXCEPTION:" + type(exc).__name__
    if _eq is not None:
        _eq_error = None
        _write_json(run_root / "evidence" / "economic_qualified.json", economic_qualified_to_artifact_payload(_eq))
    else:
        _write_json(run_root / "evidence" / "economic_qualified_failure.json", {"kind": "economic_qualified_failure", "reason": _eq_error or "ECONOMIC_QUALIFICATION_UNPRODUCIBLE", "evidence_ref": _eq_trace, "validation_scope": "research-oos", "produced_at_utc": _utc_now()})
=======
    if persist_artifacts:
        _write_json(run_root / "evidence" / "alpha_evidence.json", {
            "evidence": produced["evidence"].to_dict(),
            "record": produced["record"],
            "long_stats": produced["stats"]["long"],
            "short_stats": produced["stats"]["short"],
        })
        _write_json(run_root / "evidence_identity.json",
                    json.loads(produced["identity"].model_dump_json()))
>>>>>>> codex/research-evidence
    return MeasurementResult(run=run, points=tuple(points),
                             evidence=produced["evidence"], identity=produced["identity"],
                             stats=produced["stats"], record=produced["record"],
                             economic_qualified=_eq, economic_qualification_error=_eq_error)

