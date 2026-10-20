"""Directional Return Claim producer / adapter (A2 contract, approved 2026-09-30).

Wires REAL research evidence through the EXISTING Claim Plane — nothing is
re-implemented:

```text
ResearchRun -> directional measurement (AlphaEvidence + EvidenceIdentityV1)
            -> ClaimSubmission(DIRECTIONAL_RETURN) -> EvaluationLedger
            -> existing evaluate_claim -> existing ClaimVerdict
            -> existing build_qualification_result
```

Reused primitives: ``canonical_research_measurement.build_directional_evidence``
(canonical directional evidence builder), ``claim_stats._bootstrap_ci`` /
``derive_window_seed`` (circular block bootstrap + single-sided percentile),
``ClaimPolicy`` (R = 5000, ci_level = 0.95), ``claim_verdict.evaluate_claim``,
``qualification_result_producer.build_qualification_result``.

Approved boundaries enforced here: R1/R2 stay DEFERRED (robustness/replication
remain NOT_RUN, so QUALIFIED is unreachable); direction is a Claim-level
dimension and mints no identity; no Certification / execution / ledger-schema
change; ``EvaluationLedger`` stores the directional measurement under its own
kind through the existing generic ledger API.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from sigforge.application.canonical_research_measurement import (
    _read_bars,
    build_directional_evidence,
    measure_oos,
)
from sigforge.application.dataset_manifest import verify_dataset_identity
from sigforge.application.qualification_result_producer import build_qualification_result
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.layer7_evolution.alpha.claim_evidence import (
    DIRECTIONAL_CLAIM_TYPE,
    DIRECTIONAL_MEASUREMENT_KIND,
    ClaimSubmission,
)
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_stats import _bootstrap_ci, derive_window_seed
from sigforge.layer7_evolution.alpha.claim_verdict import evaluate_claim
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger

# 17 bps = research CONSERVATIVE_MODEL (never realized cost; never 22 bps).
DIRECTIONAL_RESEARCH_COST_BPS = float(PRODUCTION_CONSERVATIVE_TCA_BPS)
DIRECTION_LONG = 1
DIRECTION_SHORT = -1


class DirectionalClaimError(RuntimeError):
    """The directional claim path failed closed."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def directional_points(points: Sequence[Any], *, direction: int) -> list[Any]:
    """The one direction's OOS subset (reuses the producer's own split rule)."""
    if direction not in (DIRECTION_LONG, DIRECTION_SHORT):
        raise DirectionalClaimError(
            f"direction must be +1 (LONG) or -1 (SHORT), got {direction!r}"
        )
    wanted_long = direction == DIRECTION_LONG
    subset = []
    for point in points:
        raw_prob = getattr(point, "raw_prob", None)
        if raw_prob is None:
            raise DirectionalClaimError("DIRECTIONAL_CLAIM_RAW_PROB_MISSING")
        if (float(raw_prob) > 0.5) == wanted_long:
            subset.append(point)
    if not subset:
        raise DirectionalClaimError("DIRECTIONAL_CLAIM_NO_POINTS")
    return subset


def build_directional_claim_measurement(
    *,
    run: Any,
    points: Sequence[Any],
    direction: int,
    dataset_ref: str,
    hypothesis_id: str,
    horizon_bars: int,
    evaluation_contract_ref: str,
    ledger: EvaluationLedger,
    symbol: str,
    cost_bps: float = DIRECTIONAL_RESEARCH_COST_BPS,
    seed: int = 0,
) -> dict[str, Any]:
    """Measure one direction and record it on the existing EvaluationLedger.

    statistic ``edge_bps = mean(direction-signed forward returns bps) - cost_bps``
    CI        circular block bootstrap (block = max(1, int(sqrt(n))),
              R = ClaimPolicy.bootstrap_r, window seed = derive_window_seed(seed, 0)),
              single-sided q(1 - ci_level) / q(ci_level).
    """
    if not str(symbol).strip():
        raise DirectionalClaimError("DIRECTIONAL_CLAIM_SYMBOL_MISSING")
    subset = directional_points(points, direction=direction)
    produced = build_directional_evidence(
        points=subset,
        direction=direction,
        run=run,
        dataset_ref=dataset_ref,
        hypothesis_id=hypothesis_id,
        horizon_bars=int(horizon_bars),
        cost_bps=float(cost_bps),
    )
    identity = produced["identity"]
    trace_id = str(produced["record"]["_evidence_trace_id"])
    signed_returns_bps = [
        direction * float(getattr(point, "forward_return")) * 10000.0 for point in subset
    ]
    sample_n = len(signed_returns_bps)
    if sample_n < 2:
        raise DirectionalClaimError(f"DIRECTIONAL_CLAIM_INSUFFICIENT_POINTS:{sample_n}")

    policy = ClaimPolicy()
    window_seed = derive_window_seed(int(seed), 0)
    gross_edge_bps = sum(signed_returns_bps) / sample_n
    edge_bps = gross_edge_bps - float(cost_bps)
    try:
        from sigforge.layer7_evolution.research.deflated_sharpe import (
            evaluate_deflated_sharpe,
        )

        # Informational DSR (per-period returns in bps, single registered trial):
        # evidence enrichment only — never a gate input (claim semantics unchanged).
        dsr_block: dict[str, Any] = evaluate_deflated_sharpe(
            [r / 10000.0 for r in signed_returns_bps],
            number_of_trials=1,
        ).to_dict()
    except Exception:  # noqa: BLE001 - non-computable DSR is omitted, never fabricated
        dsr_block = {}
    lower_gross, upper_gross = _bootstrap_ci(
        signed_returns_bps,
        ci_level=policy.ci_level,
        r=policy.bootstrap_r,
        window_seed=window_seed,
    )
    payload: dict[str, Any] = {
        "claim_type": DIRECTIONAL_CLAIM_TYPE,
        "hypothesis_id": hypothesis_id,
        "direction": direction,
        "run_id": run.research_run_id,
        "evidence_id": identity.evidence_identity_fingerprint,
        "sequence": identity.sequence_id,
        "evidence_trace_id": trace_id,
        "measurement_source": "measured",
        "evidence_type": produced["record"]["evidence_type"],
        "horizon": int(horizon_bars),
        "sample_n": sample_n,
        "signed_returns_bps": signed_returns_bps,
        "returns_std_bps": statistics.stdev(signed_returns_bps),
        "cost_bps": float(cost_bps),
        "cost_source_class": "CONSERVATIVE_MODEL",
        "gross_edge_bps": gross_edge_bps,
        "edge_bps": edge_bps,
        "research_gross_edge_bps": gross_edge_bps,
        "research_ci_low_bps": lower_gross,
        "research_ci_high_bps": upper_gross,
        "ci_low_bps": lower_gross - float(cost_bps),
        "ci_high_bps": upper_gross - float(cost_bps),
        "ci_level": policy.ci_level,
        "bootstrap_r": policy.bootstrap_r,
        "window_seed": window_seed,
        "deflated_sharpe": dsr_block,
        "claim_policy_version": policy.version,
        "evaluation_contract_ref": evaluation_contract_ref,
        "produced_at_utc": _utc_now(),
    }
    _append_measurement(ledger, payload=payload, trace_id=trace_id, symbol=symbol)
    return {
        "measurement": payload,
        "evidence": produced["evidence"],
        "identity": identity,
        "record": produced["record"],
    }


def _append_measurement(
    ledger: EvaluationLedger, *, payload: dict[str, Any], trace_id: str, symbol: str
) -> None:
    """Idempotent append: an identical binding is never duplicated."""
    binding = (
        payload["claim_type"],
        payload["hypothesis_id"],
        payload["direction"],
        payload["run_id"],
        payload["evidence_id"],
        payload["sequence"],
    )
    for row in ledger.by_kind(DIRECTIONAL_MEASUREMENT_KIND):
        existing = row["payload"]
        if binding == (
            existing.get("claim_type"),
            existing.get("hypothesis_id"),
            existing.get("direction"),
            existing.get("run_id"),
            existing.get("evidence_id"),
            existing.get("sequence"),
        ):
            return
    ledger.append(
        trace_id=trace_id,
        symbol=symbol,
        kind=DIRECTIONAL_MEASUREMENT_KIND,
        payload=payload,
    )


def build_directional_submission(
    *,
    measurement: dict[str, Any],
    data_cutoff: str,
    window_end: str,
    seed: int = 0,
) -> ClaimSubmission:
    """The directional ClaimSubmission (explicit binding; no implicit defaults)."""
    payload = measurement["measurement"] if "measurement" in measurement else measurement
    return ClaimSubmission(
        hypothesis_id=str(payload["hypothesis_id"]),
        claim_type=DIRECTIONAL_CLAIM_TYPE,
        data_cutoff=str(data_cutoff),
        window_end=str(window_end),
        # IC-only fields: not applicable to a directional claim (never read).
        universe_version="",
        fingerprint="",
        panel_db="",
        direction=int(payload["direction"]),
        run_id=str(payload["run_id"]),
        evidence_id=str(payload["evidence_id"]),
        sequence=str(payload["sequence"]),
        seed=int(seed),
    )


def evaluate_directional_claim(
    submission: ClaimSubmission,
    ledger: EvaluationLedger,
    *,
    policy: ClaimPolicy | None = None,
):
    """Call the existing evaluator (the directional branch is additive)."""
    return evaluate_claim(
        submission,
        ledger,
        policy=policy or ClaimPolicy(),
        expected_direction=(
            "long" if int(submission.direction or 0) == DIRECTION_LONG else "short"
        ),
    )


def directional_claim_to_qualification(
    *,
    submission: ClaimSubmission,
    verdict: Any,
    measurement_artifact: Path,
    research_unit_ref: str,
    research_unit_identity_sha256: str,
    research_unit_lock_sha256: str,
    evaluation_contract_ref: str,
    multiplicity_governance: Any | None = None,
    producer_identity: str,
    produced_at_utc: str = "",
):
    """Feed the REAL verdict through the EXISTING qualification producer.

    Only the claim's own OOS measurement artifact is supplied as a criterion; the
    deferred R1/R2 criteria (robustness / replication) are deliberately absent, so
    they stay NOT_RUN and QUALIFIED remains unreachable.
    """
    from sigforge.contracts.qualification_result import QUALIFICATION_CRITERIA

    entries: dict[str, tuple[str, str]] = {}
    if "oos" in QUALIFICATION_CRITERIA:
        entries["oos"] = (str(measurement_artifact), _sha256_file(measurement_artifact))
    return build_qualification_result(
        research_unit_ref=research_unit_ref,
        research_unit_identity_sha256=research_unit_identity_sha256,
        research_unit_lock_sha256=research_unit_lock_sha256,
        hypothesis_ref=submission.hypothesis_id,
        evaluation_contract_ref=evaluation_contract_ref,
        claim_verdict_fingerprint=_sha256_json(verdict.to_dict()),
        claim_status=verdict.status,
        criterion_artifacts=entries,
        evidence_refs={
            "directional_claim_measurement": str(measurement_artifact),
            "direction": str(submission.direction),
            "run_id": submission.run_id,
            "evidence_id": submission.evidence_id,
            "sequence": submission.sequence,
            "verdict_provenance": str(getattr(verdict, "provenance_fingerprint", "")),
        },
        multiplicity_governance=multiplicity_governance,
        producer_identity=producer_identity,
        produced_at_utc=produced_at_utc or _utc_now(),
    )


def _sha256_json(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def directional_family_multiplicity(
    *,
    measurements: dict[int, dict[str, Any]],
    correction_method: str = "holm-bonferroni",
    alpha: float = 0.05,
) -> dict[str, Any]:
    """M1-A: both directions of one hypothesis share ONE multiplicity family.

    Counting is claim-level (attempt x direction), so two tested directions give
    ``tests_conducted = 2`` while the family still declares a single attempt — the
    declared ``ResearchAttempt`` identity has no direction axis and none is minted.
    Uses the existing ``one_sided_p_value`` (i.i.d. normal approximation, accepted
    by P5-A) and the existing Holm step-down.
    """
    from sigforge.application.multiplicity_governance import (
        evaluate_multiplicity,
        holm_step_down,
        one_sided_p_value,
    )

    items = sorted(measurements.items())
    p_values = [
        one_sided_p_value(
            float(payload["edge_bps"]),
            float(payload["returns_std_bps"]),
            int(payload["sample_n"]),
        )
        for _, payload in items
    ]
    governance = evaluate_multiplicity(
        tests_conducted=len(items),
        enumerated_attempt_count=1,
        correction_method=correction_method,
    )
    return {
        "directions": [direction for direction, _ in items],
        "tests_conducted": len(items),
        "enumerated_attempt_count": 1,
        "p_values": p_values,
        "holm_reject": holm_step_down(list(p_values), alpha=alpha),
        "correction_method": correction_method,
        "correction_required": governance.correction_required,
        "multiplicity_status": governance.status,
    }


def build_directional_evaluation_contract(
    *,
    run: Any,
    points: Sequence[Any],
    horizon_bars: int,
    run_root: Path | str,
    base_contract: dict[str, Any] | None = None,
) -> tuple[Path, str]:
    """Per-run directional evaluation boundary artifact (new file; history untouched).

    The existing ``evaluation_contract.json`` is historical evidence whose sha256 is
    already referenced by a committed QualificationResult, so it is never rewritten;
    the directional boundary is carried by this sibling artifact instead.
    """
    root = Path(run_root)
    last_point_ts = str(getattr(points[-1], "ts"))
    first_point_ts = str(getattr(points[0], "ts"))
    doc = {
        "kind": "directional-claim-evaluation-contract-v1",
        "research_run_id": run.research_run_id,
        "claim_plane": "DIRECTIONAL_RETURN",
        "evaluation_cutoff": last_point_ts,
        "evaluation_window": {"start": first_point_ts, "end": last_point_ts},
        "purge_bars": int(horizon_bars),
        "rules": dict(
            (base_contract or {}).get("rules")
            or {
                "min_samples": 10,
                "cost_bps": DIRECTIONAL_RESEARCH_COST_BPS,
                "cert_bar_bps": 22.0,
                "horizon_bars": int(horizon_bars),
            }
        ),
        "frozen_at_utc": _utc_now(),
    }
    path = _write_json(root / "directional_claim" / "evaluation_contract.json", doc)
    return path, _sha256_file(path)


def run_directional_claim(
    *,
    run_root: Path | str,
    direction: int,
    hypothesis_id: str,
    horizon_bars: int,
    ma_fast: int = 20,
    ma_slow: int = 50,
    seed: int = 0,
    cost_bps: float = DIRECTIONAL_RESEARCH_COST_BPS,
) -> dict[str, Any]:
    """Read-only re-measurement of an existing real run for one direction.

    Reuses the verified run + its own dataset bytes (byte identity re-verified);
    writes only under ``run_root/directional_claim/`` — never over existing artifacts.
    """
    root = Path(run_root)
    manifest = json.loads((root / "run_manifest.json").read_text(encoding="utf-8"))
    manifest_symbol = manifest.get("symbol")
    if manifest_symbol is None or not str(manifest_symbol).strip():
        raise DirectionalClaimError("DIRECTIONAL_CLAIM_SYMBOL_MISSING")
    run = ResearchRunStore.from_root(root / "research_runs").find_run(
        str(manifest["research_run_id"])
    )
    dataset_dir = root / "dataset"
    byte_ok, reasons = verify_dataset_identity(run.dataset_identity, root=dataset_dir)
    if not byte_ok:
        raise DirectionalClaimError(
            "DIRECTIONAL_CLAIM_DATASET_UNVERIFIED:" + ",".join(reasons)
        )
    bars = _read_bars(dataset_dir)
    points = measure_oos(
        bars, ma_fast=int(ma_fast), ma_slow=int(ma_slow), horizon_bars=int(horizon_bars)
    )
    base_contract = json.loads(
        (root / "evaluation_contract.json").read_text(encoding="utf-8")
    )
    contract_path, contract_ref = build_directional_evaluation_contract(
        run=run,
        points=points,
        horizon_bars=int(horizon_bars),
        run_root=root,
        base_contract=base_contract,
    )
    out_dir = root / "directional_claim" / ("long" if direction == DIRECTION_LONG else "short")
    ledger = EvaluationLedger(root / "directional_claim" / "evaluation.db")
    measured = build_directional_claim_measurement(
        run=run,
        points=points,
        direction=direction,
        dataset_ref=str(manifest["dataset_ref"]),
        hypothesis_id=hypothesis_id,
        horizon_bars=int(horizon_bars),
        evaluation_contract_ref=contract_ref,
        ledger=ledger,
        symbol=str(manifest_symbol),
        cost_bps=cost_bps,
        seed=seed,
    )
    submission = build_directional_submission(
        measurement=measured,
        data_cutoff=str(points[-1].ts),
        window_end=str(points[-1].ts),
        seed=seed,
    )
    verdict = evaluate_directional_claim(submission, ledger)
    artifact = _write_json(out_dir / "measurement.json", measured["measurement"])
    _write_json(
        out_dir / "submission.json",
        {
            "hypothesis_id": submission.hypothesis_id,
            "claim_type": submission.claim_type,
            "direction": submission.direction,
            "run_id": submission.run_id,
            "evidence_id": submission.evidence_id,
            "sequence": submission.sequence,
            "data_cutoff": submission.data_cutoff,
            "window_end": submission.window_end,
            "seed": submission.seed,
            "evaluation_contract_ref": contract_ref,
        },
    )
    _write_json(out_dir / "verdict.json", verdict.to_dict())
    return {
        "run": run,
        "points": points,
        "measurement": measured["measurement"],
        "evidence": measured["evidence"],
        "identity": measured["identity"],
        "submission": submission,
        "verdict": verdict,
        "measurement_artifact": artifact,
        "evaluation_contract_path": contract_path,
        "evaluation_contract_ref": contract_ref,
        "ledger_path": ledger.db_path,
        "out_dir": out_dir,
    }


# ---------------------------------------------------------------------------
# R1 canonical robustness criterion
#
# Adopted 2026-10-01 by DEC-VS02D-QUAL-CRITERIA-2026-10-01 (CHG-2026-09-071):
#   pass condition  : net edge > 0 AND CI lower bound > 0, per partition
#   minimum sample  : n >= 10 per PIT regime partition
#   under-populated : n < 10 -> partition NOT_RUN (never FAIL, never dropped)
#
# The statistic / CI pairing and the PIT regime primitive are REUSED:
#   alpha.evidence_pipeline._edge_stats  (existing canonical edge statistic)
#   alpha.regime_label.label_regime_from_bars  (pure, PIT; 60-bar lookback)
#   canonical_research_measurement.filter_events_by_regime (cross-check)
#
# No new identity, no new threshold, no new statistical method. The artifact is
# deliberately NOT wired into `criterion_artifacts` here: that step is gated on
# the R3 independent verification (see qualification_result_verifier).
# ---------------------------------------------------------------------------

ROBUSTNESS_ARTIFACT_KIND = "directional-pit-regime-robustness-v1"
ROBUSTNESS_CRITERION_REF = "r1-pit-regime-robustness-v1"
ROBUSTNESS_MIN_PARTITION_SAMPLES = 10
ROBUSTNESS_LOOKBACK_BARS = 60
ROBUSTNESS_PRODUCER_IDENTITY = "sigforge.application.directional_claim.robustness"
ROBUSTNESS_COST_SOURCE_CLASS = "CONSERVATIVE_MODEL"


class DirectionalRobustnessError(RuntimeError):
    """The R1 robustness producer failed closed."""


@dataclass(frozen=True)
class _EventReference:
    """Minimal event handle for the canonical regime filter cross-check."""

    index: int
    ts: str


def _signal_bar_index(bars: Sequence[dict[str, Any]], timestamp: str) -> int:
    """Index of the signal bar for one observation timestamp (exact, else last <= ts)."""
    text = str(timestamp).replace("Z", "+00:00")
    try:
        wanted = int(datetime.fromisoformat(text).timestamp() * 1000)
    except ValueError as exc:
        raise DirectionalRobustnessError("ROBUSTNESS_TIMESTAMP_INVALID") from exc
    fallback: int | None = None
    for position, bar in enumerate(bars):
        bar_ms = int(bar["timestamp"])
        if bar_ms == wanted:
            return position
        if bar_ms < wanted:
            fallback = position
    if fallback is None:
        raise DirectionalRobustnessError("ROBUSTNESS_SIGNAL_BAR_MISSING")
    return fallback


def pit_regime_labels(
    *,
    bars: Sequence[dict[str, Any]],
    point_timestamps: Sequence[str],
    symbol: str = "",
    lookback: int = ROBUSTNESS_LOOKBACK_BARS,
    label_fn: Any | None = None,
) -> list[str]:
    """PIT regime label per observation (window ends at the signal bar; no future data)."""
    from sigforge.layer7_evolution.alpha.regime_label import label_regime_from_bars

    if not isinstance(lookback, int) or isinstance(lookback, bool) or lookback <= 0:
        raise DirectionalRobustnessError(f"ROBUSTNESS_LOOKBACK_INVALID:{lookback!r}")
    fn = label_fn or label_regime_from_bars
    labels: list[str] = []
    for timestamp in point_timestamps:
        index = _signal_bar_index(bars, timestamp)
        if index + 1 < lookback:
            raise DirectionalRobustnessError("ROBUSTNESS_LOOKBACK_WINDOW_UNAVAILABLE")
        window = list(bars[index - lookback + 1 : index + 1])
        try:
            labels.append(str(fn(window, symbol=symbol)))
        except DirectionalRobustnessError:
            raise
        except Exception as exc:  # noqa: BLE001 - label failure fails closed
            raise DirectionalRobustnessError("ROBUSTNESS_REGIME_LABEL_FAILED") from exc
    return labels


def _partition_verdict(stats: dict[str, Any], sample_count: int, minimum: int) -> tuple[str, str]:
    if sample_count < minimum:
        return "NOT_RUN", "UNDER_POPULATED_PARTITION"
    edge = stats.get("edge_bps")
    interval = stats.get("confidence_interval")
    low = interval.get("low") if isinstance(interval, dict) else None
    if edge is None or low is None:
        return "NOT_RUN", "STATISTIC_UNAVAILABLE"
    if float(edge) > 0.0 and float(low) > 0.0:
        return "PASS", "EDGE_AND_CI_LOW_POSITIVE"
    return "FAIL", "ROBUSTNESS_CRITERION_NOT_MET"


def build_directional_robustness_artifact(
    *,
    bars: Sequence[dict[str, Any]],
    point_timestamps: Sequence[str],
    signed_returns_bps: Sequence[float],
    direction: int,
    research_run_id: str,
    dataset_ref: str,
    evidence_id: str,
    measurement_ref: str,
    symbol: str = "",
    cost_bps: float = DIRECTIONAL_RESEARCH_COST_BPS,
    lookback: int = ROBUSTNESS_LOOKBACK_BARS,
    min_partition_samples: int = ROBUSTNESS_MIN_PARTITION_SAMPLES,
    label_fn: Any | None = None,
    producer_identity: str = ROBUSTNESS_PRODUCER_IDENTITY,
    created_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build the canonical R1 robustness artifact for one direction.

    The artifact carries the partition table, the criterion status and full
    provenance; it mints no identity. It is not consumed by Qualification until
    the R3 verifier has confirmed it.
    """
    from sigforge.application.canonical_research_measurement import (
        filter_events_by_regime,
    )
    from sigforge.application.statistical_contract import contract_fingerprint
    from sigforge.contracts.canonical_serialization import canonical_decimal
    from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
    from sigforge.layer7_evolution.alpha.regime_label import (
        DEFAULT_LABEL_VERSION,
        label_regime_from_bars,
    )

    def stat_text(value: Any) -> str | None:
        """Canonical fixed-point text (the canonical serializer forbids floats)."""
        if value is None:
            return None
        return canonical_decimal(f"{float(value):.6f}", field="statistic")

    if direction not in (DIRECTION_LONG, DIRECTION_SHORT):
        raise DirectionalRobustnessError(f"ROBUSTNESS_DIRECTION_INVALID:{direction!r}")
    timestamps = [str(ts) for ts in point_timestamps]
    returns = [float(value) for value in signed_returns_bps]
    if len(timestamps) != len(returns):
        raise DirectionalRobustnessError(
            f"ROBUSTNESS_INPUT_LENGTH_MISMATCH:{len(timestamps)}!={len(returns)}"
        )
    if not timestamps:
        raise DirectionalRobustnessError("ROBUSTNESS_NO_OBSERVATIONS")
    if (
        not isinstance(min_partition_samples, int)
        or isinstance(min_partition_samples, bool)
        or min_partition_samples <= 0
    ):
        raise DirectionalRobustnessError(
            f"ROBUSTNESS_MIN_SAMPLES_INVALID:{min_partition_samples!r}"
        )

    fn = label_fn or label_regime_from_bars
    labels = pit_regime_labels(
        bars=bars, point_timestamps=timestamps, symbol=symbol, lookback=lookback, label_fn=fn
    )

    grouped: dict[str, list[tuple[str, float]]] = {}
    for label, timestamp, value in zip(labels, timestamps, returns):
        grouped.setdefault(label, []).append((timestamp, value))

    references = [
        _EventReference(index=_signal_bar_index(bars, ts), ts=ts) for ts in timestamps
    ]
    for label, members in grouped.items():
        kept = filter_events_by_regime(
            list(bars),
            list(references),
            label_fn=fn,
            regimes=(label,),
            lookback=lookback,
            symbol=symbol,
        )
        if {int(getattr(event, "index")) for event in kept} != {
            event.index for event in references if event.ts in {ts for ts, _ in members}
        }:
            raise DirectionalRobustnessError(f"ROBUSTNESS_PARTITION_MISMATCH:{label}")

    partitions: list[dict[str, Any]] = []
    for label in sorted(grouped):
        members = grouped[label]
        values = [value for _, value in members]
        stats = _edge_stats(list(values), float(cost_bps), int(min_partition_samples), 0.0)
        status, reason = _partition_verdict(stats, len(values), int(min_partition_samples))
        interval = stats.get("confidence_interval")
        partitions.append(
            {
                "regime": label,
                "sample_count": len(values),
                "status": status,
                "reason": reason,
                "edge_bps": stat_text(stats.get("edge_bps")),
                "mean_return_bps": stat_text(stats.get("mean_return_bps")),
                "confidence_interval": (
                    None
                    if not isinstance(interval, dict)
                    else {
                        "low": stat_text(interval.get("low")),
                        "high": stat_text(interval.get("high")),
                    }
                ),
                "observation_timestamps": [timestamp for timestamp, _ in members],
            }
        )

    statuses = {partition["status"] for partition in partitions}
    if "NOT_RUN" in statuses:
        criterion_status, criterion_reason = "NOT_RUN", "UNDER_POPULATED_PARTITION_PRESENT"
    elif statuses == {"PASS"}:
        criterion_status, criterion_reason = "PASS", "ALL_PARTITIONS_PASS"
    else:
        criterion_status, criterion_reason = "FAIL", "ROBUSTNESS_PARTITION_FAILED"

    content: dict[str, Any] = {
        "kind": ROBUSTNESS_ARTIFACT_KIND,
        "criterion_ref": ROBUSTNESS_CRITERION_REF,
        "research_run_id": str(research_run_id),
        "dataset_ref": str(dataset_ref),
        "evidence_id": str(evidence_id),
        "measurement_ref": str(measurement_ref),
        "direction": int(direction),
        "direction_tag": "long" if direction == DIRECTION_LONG else "short",
        "symbol": str(symbol),
        "cost_bps": stat_text(cost_bps),
        "cost_source_class": ROBUSTNESS_COST_SOURCE_CLASS,
        "lookback_bars": int(lookback),
        "label_version": str(DEFAULT_LABEL_VERSION),
        "min_partition_samples": int(min_partition_samples),
        "observation_count": len(timestamps),
        "partition_count": len(partitions),
        "partitions": partitions,
        "criterion_status": criterion_status,
        "criterion_reason": criterion_reason,
        "producer": str(producer_identity),
        "created_at_utc": str(created_at_utc or _utc_now()),
    }
    artifact = dict(content)
    artifact["content_fingerprint"] = contract_fingerprint(content)
    return artifact


# ---------------------------------------------------------------------------
# R2 — Temporal Replication artifact (VS-02T2 U4 A1/A2)
#
# A per-direction artifact. It compares the CANONICAL directional edge statistic of the PRIMARY
# window with the same statistic measured on a separately declared, NON-OVERLAPPING temporal
# window, and records the adopted acceptance verdict.
#
# Adopted semantics (not re-decided here):
#   DEC-VS02D-QUAL-CRITERIA-2026-10-01 §R2
#     R2-1  Temporal replication only: same strategy / symbol / interval + a separately declared
#           NON-OVERLAPPING window. No window may be invented. NO DATA ACQUISITION.
#     R2-2  metric = the canonical directional edge statistic + sign agreement (no new method)
#     R2-3  acceptance = same sign (primary edge > 0 AND replication edge > 0); explicitly NOT an
#           absolute delta, NOT a relative deviation and NOT a CI-overlap rule
#     R2-4  minimum sample: Temporal = 10
#     R2-5  under-populated -> NOT_RUN (never FAIL, never a silent exclusion, never vacuous PASS)
#     R2-6  spot <-> spot AND same quote asset only
#     R2-7  provider identity binding YES · same provider NO · same venue NO
#     R2-8  composition = Temporal only (Cross-Market does not enter this criterion)
#   DEC-VS02S / DEC-VS02T1 (window) / DEC-VS02T2 (U4 A1, A2)
#
# Scope guards:
#   * per direction, no cross-direction aggregation (the qualification store is per direction);
#   * no regime partition and no `label_fn` (this criterion is not regime-sliced);
#   * no new identity, namespace, binding or status token — `criterion_status` reuses the
#     existing CRITERION_STATUSES vocabulary (PASS / FAIL / NOT_RUN);
#   * fingerprint = `contract_fingerprint(content)` (the existing helper, unmodified), with
#     `content_fingerprint` excluded from `content`;
#   * every statistic is canonical fixed-point TEXT — raw float serialization is rejected by the
#     canonical serializer.
#
# Capability only. This producer mints NO criterion PASS by itself: the criterion becomes PASS at
# the qualification boundary only after the R2 verifier has independently recomputed this artifact
# and a positive verification record exists (A3/A4/A5, a separate slice). Legacy run-defined
# artifacts (`cycle-agreement-v1`, which carry no `criterion_status`) are NOT promoted and cannot
# satisfy this artifact's contract.
# ---------------------------------------------------------------------------

REPLICATION_ARTIFACT_KIND = "directional-temporal-replication-v1"
REPLICATION_CRITERION_REF = "r2-temporal-replication-v1"
REPLICATION_MIN_SAMPLES = 10
REPLICATION_PRODUCER_IDENTITY = "sigforge.application.directional_claim.replication"
REPLICATION_COST_SOURCE_CLASS = ROBUSTNESS_COST_SOURCE_CLASS


class DirectionalReplicationError(RuntimeError):
    """The R2 temporal replication producer failed closed."""


def _replication_verdict(
    primary_sample_count: int,
    replication_sample_count: int,
    primary_edge_bps: Any,
    replication_edge_bps: Any,
    min_samples: int,
) -> tuple[str, str]:
    """R2-4 / R2-5 / R2-3 verdict for one direction (fail-closed, never a vacuous PASS).

    under-populated (either side)          -> NOT_RUN / INSUFFICIENT_SAMPLES
    both edges strictly positive           -> PASS    / SAME_SIGN_SATISFIED
    otherwise                              -> FAIL    / SAME_SIGN_FAILED
    """
    if primary_sample_count < min_samples or replication_sample_count < min_samples:
        return "NOT_RUN", "INSUFFICIENT_SAMPLES"
    if (
        primary_edge_bps is not None
        and replication_edge_bps is not None
        and float(primary_edge_bps) > 0.0
        and float(replication_edge_bps) > 0.0
    ):
        return "PASS", "SAME_SIGN_SATISFIED"
    return "FAIL", "SAME_SIGN_FAILED"


def build_directional_replication_artifact(
    *,
    primary_signed_returns_bps: Sequence[float],
    replication_signed_returns_bps: Sequence[float],
    direction: int,
    research_run_id: str,
    dataset_ref: str,
    evidence_id: str,
    measurement_ref: str,
    primary_research_run_id: str,
    primary_dataset_ref: str,
    primary_measurement_ref: str,
    symbol: str = "",
    cost_bps: float = DIRECTIONAL_RESEARCH_COST_BPS,
    min_samples: int = REPLICATION_MIN_SAMPLES,
    producer_identity: str = REPLICATION_PRODUCER_IDENTITY,
    created_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build the canonical R2 temporal replication artifact for one direction.

    ``primary_*`` describes the ALREADY MEASURED primary window (its run, dataset and measurement
    artifact are recorded as provenance, never re-derived here); the unprefixed arguments describe
    the replication window. The artifact carries both edges, the sign agreement and the declared
    criterion status. It mints no identity and is not consumed by Qualification until the R2
    verifier has confirmed it.
    """
    from sigforge.application.statistical_contract import contract_fingerprint
    from sigforge.contracts.canonical_serialization import canonical_decimal
    from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats

    def stat_text(value: Any) -> str | None:
        """Canonical fixed-point text (the canonical serializer forbids floats)."""
        if value is None:
            return None
        return canonical_decimal(f"{float(value):.6f}", field="statistic")

    if direction not in (DIRECTION_LONG, DIRECTION_SHORT):
        raise DirectionalReplicationError(f"REPLICATION_DIRECTION_INVALID:{direction!r}")
    primary_returns = [float(value) for value in primary_signed_returns_bps]
    replication_returns = [float(value) for value in replication_signed_returns_bps]
    if not primary_returns:
        raise DirectionalReplicationError("REPLICATION_NO_PRIMARY_OBSERVATIONS")
    if not replication_returns:
        raise DirectionalReplicationError("REPLICATION_NO_OBSERVATIONS")
    if (
        not isinstance(min_samples, int)
        or isinstance(min_samples, bool)
        or min_samples <= 0
    ):
        raise DirectionalReplicationError(
            f"REPLICATION_MIN_SAMPLES_INVALID:{min_samples!r}"
        )
    # R2-1: the comparison needs a declared other side; an artifact with no primary provenance
    # could not evidence "same strategy / symbol / interval on a declared window".
    for field_name, value in (
        ("primary_research_run_id", primary_research_run_id),
        ("primary_dataset_ref", primary_dataset_ref),
        ("primary_measurement_ref", primary_measurement_ref),
    ):
        if not str(value).strip():
            raise DirectionalReplicationError(
                f"REPLICATION_PRIMARY_PROVENANCE_MISSING:{field_name}"
            )

    primary_stats = _edge_stats(list(primary_returns), float(cost_bps), int(min_samples), 0.0)
    replication_stats = _edge_stats(
        list(replication_returns), float(cost_bps), int(min_samples), 0.0
    )
    primary_edge = primary_stats.get("edge_bps")
    replication_edge = replication_stats.get("edge_bps")
    criterion_status, criterion_reason = _replication_verdict(
        len(primary_returns),
        len(replication_returns),
        primary_edge,
        replication_edge,
        int(min_samples),
    )

    content: dict[str, Any] = {
        "kind": REPLICATION_ARTIFACT_KIND,
        "criterion_ref": REPLICATION_CRITERION_REF,
        "research_run_id": str(research_run_id),
        "dataset_ref": str(dataset_ref),
        "evidence_id": str(evidence_id),
        "measurement_ref": str(measurement_ref),
        "primary_research_run_id": str(primary_research_run_id),
        "primary_dataset_ref": str(primary_dataset_ref),
        "primary_measurement_ref": str(primary_measurement_ref),
        "direction": int(direction),
        "direction_tag": "long" if direction == DIRECTION_LONG else "short",
        "symbol": str(symbol),
        "cost_bps": stat_text(cost_bps),
        "cost_source_class": REPLICATION_COST_SOURCE_CLASS,
        "min_samples": int(min_samples),
        "primary_sample_count": len(primary_returns),
        "replication_sample_count": len(replication_returns),
        "primary_edge_bps": stat_text(primary_edge),
        "replication_edge_bps": stat_text(replication_edge),
        "sign_agreement": criterion_status == "PASS",
        "criterion_status": criterion_status,
        "criterion_reason": criterion_reason,
        "producer": str(producer_identity),
        "created_at_utc": str(created_at_utc or _utc_now()),
    }
    artifact = dict(content)
    artifact["content_fingerprint"] = contract_fingerprint(content)
    return artifact
