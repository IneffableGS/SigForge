"""EVALUATION IDENTITY + CROSS-RUN COMPARISON READ-ONLY LAYER.

Research Plane / application read-only projection (not an owner).

Reads existing canonical research artifacts (run manifests, replay manifests,
AlphaEvidence, EvidenceIdentityV1), computes a deterministic content-addressed
evaluation identity, and computes a deterministic cross-run comparison.

Hard prohibitions (enforced by tests via AST, see
tests/test_research_evaluation_identity.py):

* no EvaluationLedger read/write/migration
* no EvolutionService / EvolutionPlanner / EvolutionRegistry /
  ControlledConfigPipeline / PromotionRegistry contact
* no config write, no threshold change, no promotion, no candidate creation,
  no certification, no TradeIntent, no OMS, no execution contact
* no ranking / winner / recommendation output
* no new governance semantics; no new identity namespaces for
  ResearchRun / Dataset / Replay (all reused as-is)

Real-data rule: comparison consumes only persisted run-root artifacts.
A missing second comparable run is reported as NOT_COMPARABLE, never
synthesized.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    fingerprint,
)
from sigforge.layer7_evolution.alpha.evidence_validation import EDGE_DERIVATION

EVALUATION_IDENTITY_VERSION = "research-evaluation-identity-v1"
COMPARISON_VERSION = "research-cross-run-comparison-v1"
EVALUATION_ID_PREFIX = "revi-"
MEASURED_SOURCE = "measured"


class ComparisonStatus(StrEnum):
    COMPARABLE = "COMPARABLE"
    NOT_COMPARABLE = "NOT_COMPARABLE"


class NotComparableReason(StrEnum):
    INCOMPLETE_RUN = "INCOMPLETE_RUN"
    SYNTHETIC_INPUT = "SYNTHETIC_INPUT"
    DATASET_MISMATCH = "DATASET_MISMATCH"
    REPLAY_MISMATCH = "REPLAY_MISMATCH"
    METRIC_VERSION_MISMATCH = "METRIC_VERSION_MISMATCH"
    WINDOW_MISMATCH = "WINDOW_MISMATCH"
    COST_MODEL_MISMATCH = "COST_MODEL_MISMATCH"
    MISSING_MEASUREMENT = "MISSING_MEASUREMENT"
    MISSING_PROVENANCE = "MISSING_PROVENANCE"


class EvaluationIdentityError(RuntimeError):
    """Evaluation identity / comparison input invalid (fail-closed)."""


class RunFactsError(RuntimeError):
    """Run-root facts unreadable or incomplete (fail-closed)."""


def _require_text(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvaluationIdentityError(f"EVALUATION_IDENTITY_BAD_{field_name.upper()}")
    return value.strip()


def _require_horizon(value: Any) -> int:
    if isinstance(value, bool):
        raise EvaluationIdentityError("EVALUATION_IDENTITY_BAD_HORIZON")
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, float) and value.is_integer() and int(value) > 0:
        return int(value)
    if isinstance(value, str):
        try:
            parsed = int(value.strip())
        except ValueError:
            raise EvaluationIdentityError("EVALUATION_IDENTITY_BAD_HORIZON") from None
        if parsed > 0:
            return parsed
    raise EvaluationIdentityError("EVALUATION_IDENTITY_BAD_HORIZON")


def _canonical_cost(tca_bps: Any) -> str:
    try:
        return canonical_decimal(str(tca_bps), field="tca_bps")
    except Exception as exc:
        raise EvaluationIdentityError("EVALUATION_IDENTITY_BAD_COST") from exc


@dataclass(frozen=True)
class ResearchEvaluationIdentity:
    """Content-addressed projection identity (read side only)."""

    evaluation_id: str
    research_run_id: str
    dataset_ref: str
    replay_ref: str
    metric_version: str
    horizon_bars: int
    tca_bps: str
    evidence_type: str
    identity_version: str = EVALUATION_IDENTITY_VERSION


def build_research_evaluation_identity(
    *,
    research_run_id: str,
    dataset_ref: str,
    replay_ref: str,
    horizon_bars: int,
    tca_bps: float,
    metric_version: str = EDGE_DERIVATION,
    evidence_type: str = "RESEARCH_OOS_EDGE",
) -> ResearchEvaluationIdentity:
    """Pure, deterministic, side-effect free identity builder.

    Reuses existing canonical fields only (no new namespaces):
    research_run_id (content-addressed), dataset_ref (canonical range),
    replay_ref (ReplayManifest), metric_version (EDGE_DERIVATION),
    horizon_bars + tca_bps (measurement inputs).
    """
    run_id = _require_text(research_run_id, field_name="research_run_id")
    dataset = _require_text(dataset_ref, field_name="dataset_ref")
    replay = _require_text(replay_ref, field_name="replay_ref")
    metric = _require_text(metric_version, field_name="metric_version")
    evidence = _require_text(evidence_type, field_name="evidence_type")
    horizon = _require_horizon(horizon_bars)
    cost = _canonical_cost(tca_bps)
    payload = {
        "identity_version": EVALUATION_IDENTITY_VERSION,
        "research_run_id": run_id,
        "dataset_ref": dataset,
        "replay_ref": replay,
        "metric_version": metric,
        "horizon_bars": horizon,
        "tca_bps": cost,
        "evidence_type": evidence,
    }
    return ResearchEvaluationIdentity(
        evaluation_id=EVALUATION_ID_PREFIX + fingerprint(payload),
        research_run_id=run_id,
        dataset_ref=dataset,
        replay_ref=replay,
        metric_version=metric,
        horizon_bars=horizon,
        tca_bps=cost,
        evidence_type=evidence,
    )


@dataclass(frozen=True)
class RunEvaluationFacts:
    """Facts read from one persisted run-root (no computation)."""

    research_run_id: str
    dataset_ref: str
    replay_ref: str
    metric_version: str
    horizon_bars: int
    tca_bps: float
    evidence_type: str
    measurement_source: str
    net_edge_bps: float | None = None
    gross_edge_bps: float | None = None
    ci_low_bps: float | None = None
    ci_high_bps: float | None = None
    sample_n: int | None = None


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RunFactsError(f"RUN_FACTS_UNREADABLE:{path.name}") from exc


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    import math as _math
    return number if _math.isfinite(number) else None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def read_run_facts(run_root: Path | str) -> RunEvaluationFacts:
    """Read-only loader: run-root artifacts -> facts (no writes, no compute)."""
    root = Path(run_root)
    manifest = _read_json(root / "run_manifest.json")
    replay = _read_json(root / "replay_manifest.json")
    alpha = _read_json(root / "evidence" / "alpha_evidence.json")
    identity_doc = _read_json(root / "evidence_identity.json")
    if not isinstance(manifest, dict) or not isinstance(replay, dict):
        raise RunFactsError("RUN_FACTS_BAD_MANIFEST")
    if not isinstance(alpha, dict) or not isinstance(identity_doc, dict):
        raise RunFactsError("RUN_FACTS_BAD_EVIDENCE")
    evidence = alpha.get("evidence")
    if not isinstance(evidence, dict):
        raise RunFactsError("RUN_FACTS_BAD_EVIDENCE")
    provenance = evidence.get("provenance")
    source = provenance.get("measurement_source") if isinstance(provenance, dict) else None
    try:
        research_run_id = str(manifest["research_run_id"]).strip()
        dataset_ref = str(manifest["dataset_ref"]).strip()
        replay_ref = str(replay["replay_ref"]).strip()
        metric_version = str(evidence["derivation"]).strip()
        evidence_type = str(evidence.get("evidence_type") or "").strip()
        horizon = identity_doc.get("horizon")
        tca = evidence.get("tca_bps")
    except KeyError as exc:
        raise RunFactsError(f"RUN_FACTS_MISSING_FIELD:{exc}") from exc
    if not research_run_id or not dataset_ref or not replay_ref or not metric_version:
        raise RunFactsError("RUN_FACTS_MISSING_PROVENANCE")
    horizon_int = _as_int(horizon)
    tca_float = _as_float(tca)
    if horizon_int is None or horizon_int <= 0 or tca_float is None:
        raise RunFactsError("RUN_FACTS_BAD_MEASUREMENT_INPUT")
    return RunEvaluationFacts(
        research_run_id=research_run_id,
        dataset_ref=dataset_ref,
        replay_ref=replay_ref,
        metric_version=metric_version,
        horizon_bars=horizon_int,
        tca_bps=tca_float,
        evidence_type=evidence_type or "RESEARCH_OOS_EDGE",
        measurement_source=str(source or "").strip(),
        net_edge_bps=_as_float(evidence.get("net_edge_bps")),
        gross_edge_bps=_as_float(evidence.get("gross_edge_bps")),
        ci_low_bps=_as_float(evidence.get("ci_low")),
        ci_high_bps=_as_float(evidence.get("ci_high")),
        sample_n=_as_int(evidence.get("sample_count")),
    )


def _canon_num(value, *, field_name):
    if value is None:
        return None
    if isinstance(value, bool):
        raise EvaluationIdentityError('EVALUATION_IDENTITY_BAD_METRIC')
    if isinstance(value, int):
        return canonical_decimal(value, field=field_name)
    try:
        return canonical_decimal(repr(float(value)), field=field_name)
    except Exception as exc:
        raise EvaluationIdentityError('EVALUATION_IDENTITY_BAD_METRIC') from exc


@dataclass(frozen=True)
class ComparisonResult:
    """Fact projection only: metrics + deltas (b - a). Never a ranking."""

    status: ComparisonStatus
    reason: NotComparableReason | None
    run_a: str
    run_b: str
    evaluation_id_a: str | None
    evaluation_id_b: str | None
    metrics_a: dict[str, float | int | None] = field(default_factory=dict)
    metrics_b: dict[str, float | int | None] = field(default_factory=dict)
    deltas: dict[str, float | None] = field(default_factory=dict)
    result_hash: str = ""
    comparison_version: str = COMPARISON_VERSION


_METRIC_FIELDS = ("net_edge_bps", "gross_edge_bps", "ci_low_bps", "ci_high_bps")


def _metrics_of(facts: RunEvaluationFacts) -> dict[str, float | int | None]:
    return {
        "net_edge_bps": facts.net_edge_bps,
        "gross_edge_bps": facts.gross_edge_bps,
        "ci_low_bps": facts.ci_low_bps,
        "ci_high_bps": facts.ci_high_bps,
        "sample_n": facts.sample_n,
    }


def _hash_result(payload: dict[str, Any]) -> str:
    return fingerprint(payload)


def compare_runs(
    run_a: RunEvaluationFacts | None,
    run_b: RunEvaluationFacts | None,
) -> ComparisonResult:
    """Deterministic read-only comparison (same input -> same result)."""

    def _not_comparable(
        reason: NotComparableReason,
        name_a: str = "",
        name_b: str = "",
    ) -> ComparisonResult:
        return ComparisonResult(
            status=ComparisonStatus.NOT_COMPARABLE,
            reason=reason,
            run_a=name_a,
            run_b=name_b,
            evaluation_id_a=None,
            evaluation_id_b=None,
            result_hash=_hash_result({
                "comparison_version": COMPARISON_VERSION,
                "status": ComparisonStatus.NOT_COMPARABLE.value,
                "reason": reason.value,
                "run_a": name_a,
                "run_b": name_b,
            }),
        )

    if run_a is None or run_b is None:
        return _not_comparable(
            NotComparableReason.INCOMPLETE_RUN,
            getattr(run_a, "research_run_id", ""),
            getattr(run_b, "research_run_id", ""),
        )
    name_a, name_b = run_a.research_run_id, run_b.research_run_id
    for facts in (run_a, run_b):
        if facts.measurement_source != MEASURED_SOURCE:
            return _not_comparable(NotComparableReason.SYNTHETIC_INPUT, name_a, name_b)
    for facts in (run_a, run_b):
        if not facts.research_run_id or not facts.dataset_ref or not facts.replay_ref:
            return _not_comparable(NotComparableReason.MISSING_PROVENANCE, name_a, name_b)
    if run_a.dataset_ref != run_b.dataset_ref:
        return _not_comparable(NotComparableReason.DATASET_MISMATCH, name_a, name_b)
    if run_a.replay_ref != run_b.replay_ref:
        return _not_comparable(NotComparableReason.REPLAY_MISMATCH, name_a, name_b)
    if run_a.metric_version != run_b.metric_version:
        return _not_comparable(NotComparableReason.METRIC_VERSION_MISMATCH, name_a, name_b)
    if run_a.horizon_bars != run_b.horizon_bars:
        return _not_comparable(NotComparableReason.WINDOW_MISMATCH, name_a, name_b)
    if _canonical_cost(run_a.tca_bps) != _canonical_cost(run_b.tca_bps):
        return _not_comparable(NotComparableReason.COST_MODEL_MISMATCH, name_a, name_b)
    metrics_a, metrics_b = _metrics_of(run_a), _metrics_of(run_b)
    if any(metrics_a[k] is None or metrics_b[k] is None for k in _METRIC_FIELDS):
        return _not_comparable(NotComparableReason.MISSING_MEASUREMENT, name_a, name_b)
    identity_a = build_research_evaluation_identity(
        research_run_id=run_a.research_run_id,
        dataset_ref=run_a.dataset_ref,
        replay_ref=run_a.replay_ref,
        horizon_bars=run_a.horizon_bars,
        tca_bps=run_a.tca_bps,
        metric_version=run_a.metric_version,
        evidence_type=run_a.evidence_type,
    )
    identity_b = build_research_evaluation_identity(
        research_run_id=run_b.research_run_id,
        dataset_ref=run_b.dataset_ref,
        replay_ref=run_b.replay_ref,
        horizon_bars=run_b.horizon_bars,
        tca_bps=run_b.tca_bps,
        metric_version=run_b.metric_version,
        evidence_type=run_b.evidence_type,
    )
    deltas: dict[str, float | None] = {}
    for key in _METRIC_FIELDS:
        deltas[key] = float(metrics_b[key] - metrics_a[key])  # type: ignore[operator]
    hash_metrics_a = {k: _canon_num(v, field_name=k) for k, v in metrics_a.items()}
    hash_metrics_b = {k: _canon_num(v, field_name=k) for k, v in metrics_b.items()}
    hash_deltas = {k: _canon_num(v, field_name=k) for k, v in deltas.items()}
    result_hash = _hash_result({
        "comparison_version": COMPARISON_VERSION,
        "status": ComparisonStatus.COMPARABLE.value,
        "run_a": name_a,
        "run_b": name_b,
        "evaluation_id_a": identity_a.evaluation_id,
        "evaluation_id_b": identity_b.evaluation_id,
        "metrics_a": hash_metrics_a,
        "metrics_b": hash_metrics_b,
        "deltas": hash_deltas,
    })
    return ComparisonResult(
        status=ComparisonStatus.COMPARABLE,
        reason=None,
        run_a=name_a,
        run_b=name_b,
        evaluation_id_a=identity_a.evaluation_id,
        evaluation_id_b=identity_b.evaluation_id,
        metrics_a=metrics_a,
        metrics_b=metrics_b,
        deltas=deltas,
        result_hash=result_hash,
    )


def compare_run_roots(
    root_a: Path | str,
    root_b: Path | str,
) -> ComparisonResult:
    """Convenience wrapper: read two run-roots then compare (read-only).

    Unreadable artifacts map to NOT_COMPARABLE (never synthesized).
    Artifact persistence is deferred: only the ComparisonResult is returned.
    """
    try:
        facts_a = read_run_facts(root_a)
    except RunFactsError:
        return ComparisonResult(
            status=ComparisonStatus.NOT_COMPARABLE,
            reason=NotComparableReason.INCOMPLETE_RUN,
            run_a=str(root_a),
            run_b=str(root_b),
            evaluation_id_a=None,
            evaluation_id_b=None,
            result_hash=_hash_result({
                "comparison_version": COMPARISON_VERSION,
                "status": ComparisonStatus.NOT_COMPARABLE.value,
                "reason": NotComparableReason.INCOMPLETE_RUN.value,
                "run_a": str(root_a),
                "run_b": str(root_b),
            }),
        )
    try:
        facts_b = read_run_facts(root_b)
    except RunFactsError:
        return ComparisonResult(
            status=ComparisonStatus.NOT_COMPARABLE,
            reason=NotComparableReason.INCOMPLETE_RUN,
            run_a=facts_a.research_run_id,
            run_b=str(root_b),
            evaluation_id_a=None,
            evaluation_id_b=None,
            result_hash=_hash_result({
                "comparison_version": COMPARISON_VERSION,
                "status": ComparisonStatus.NOT_COMPARABLE.value,
                "reason": NotComparableReason.INCOMPLETE_RUN.value,
                "run_a": facts_a.research_run_id,
                "run_b": str(root_b),
            }),
        )
    return compare_runs(facts_a, facts_b)
