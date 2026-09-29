"""EVQ-4: the one canonical Event Qualification producer.

Pipeline:

    Event Evidence (per-direction gross series + provenance)
        -> policy snapshot validation (frozen HD-01..HD-08)
        -> canonical conservative_tca cost (Research-owned, no ExecutionTruth)
        -> directional statistics (EVQ-2, deterministic seed)
        -> directional verdicts + HD-07b aggregation (EVQ-3)
        -> one canonical QualificationResult (claim_status = NOT_APPLICABLE)
        -> intrinsic verification (the one canonical verifier)
        -> return (persistence is the caller's step, via append-only store)

Fail-closed rejections (no ``value or default`` anywhere):

    missing/invalid policy snapshot  -> EventQualificationPolicyError
    missing population identity      -> EVENT_POPULATION_IDENTITY_MISSING/INVALID
    missing event evidence           -> EVENT_EVIDENCE_MISSING
    invalid cost basis               -> EVENT_COST_INVALID
    invalid bootstrap configuration  -> EVENT_BOOTSTRAP_CONFIG_INVALID
    unverifiable result              -> EVENT_PRODUCER_INVALID_RESULT

No legacy producer, no parallel producer, no fallback producer. Single-direction
populations are not supported in MVP: a missing direction is REJECTED, an empty
direction evaluates to INSUFFICIENT via the sample gate. Supporting
single-direction populations would change population semantics and needs a
policy amendment, not producer leniency.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from typing import Any

from sigforge.application.event_qualification_policy import (
    POLICY_REF,
    validate_event_policy,
)
from sigforge.application.event_qualification_statistics import (
    compute_directional_stats,
    derive_event_seed,
)
from sigforge.application.event_qualification_verdict import (
    aggregate_directions,
    build_criterion_results,
    qualify_direction,
)
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
)
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.layer7_evolution.alpha.evidence_pipeline import conservative_tca

PRODUCER_IDENTITY: str = "sigforge.application.event_qualification_producer"
COST_MECHANISM_REF: str = "evidence_pipeline.conservative_tca"
EVIDENCE_FINGERPRINT_KEY: str = "event_evidence_fingerprint"


class EventQualificationError(RuntimeError):
    """Fail-closed producer error (machine-readable reason)."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_text(value: Any, reason: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventQualificationError(reason)
    return value


def _require_hex64(value: Any, reason: str) -> str:
    text = _require_text(value, reason)
    if len(text) != 64 or any(c not in "0123456789abcdef" for c in text):
        raise EventQualificationError(reason)
    return text


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def produce_event_qualification(
    *,
    policy: Mapping[str, Any] | None,
    research_unit_ref: str,
    research_unit_identity_sha256: str,
    research_unit_lock_sha256: str,
    hypothesis_ref: str,
    dataset_ref: str,
    evidence_fingerprint: str,
    cost_notional_usdt: float,
    cost_funding_rate: float | None = None,
    long_returns_bps: list[float] | None,
    short_returns_bps: list[float] | None,
    long_regime_tags: list[str] | None = None,
    short_regime_tags: list[str] | None = None,
    bootstrap_r: int,
    produced_at_utc: str = "",
) -> QualificationResult:
    """Produce one canonical event QualificationResult (fail-closed)."""
    frozen = validate_event_policy(policy)
    unit_ref = _require_text(research_unit_ref, "EVENT_POPULATION_IDENTITY_MISSING")
    identity_sha = _require_hex64(
        research_unit_identity_sha256, "EVENT_POPULATION_IDENTITY_INVALID"
    )
    lock_sha = _require_hex64(
        research_unit_lock_sha256, "EVENT_POPULATION_IDENTITY_INVALID"
    )
    hypothesis = _require_text(hypothesis_ref, "EVENT_POPULATION_IDENTITY_MISSING")
    dataset = _require_text(dataset_ref, "EVENT_POPULATION_IDENTITY_MISSING")
    evidence_fp = _require_text(evidence_fingerprint, "EVENT_EVIDENCE_MISSING")
    if long_returns_bps is None or short_returns_bps is None:
        raise EventQualificationError("EVENT_EVIDENCE_MISSING")
    if not _is_number(cost_notional_usdt) or not math.isfinite(cost_notional_usdt):
        raise EventQualificationError("EVENT_COST_INVALID")
    if cost_notional_usdt <= 0:
        raise EventQualificationError("EVENT_COST_INVALID")
    if cost_funding_rate is not None and (
        not _is_number(cost_funding_rate) or not math.isfinite(cost_funding_rate)
    ):
        raise EventQualificationError("EVENT_COST_INVALID")
    if (
        not isinstance(bootstrap_r, int)
        or isinstance(bootstrap_r, bool)
        or bootstrap_r < int(frozen["bootstrap_r_min"])
    ):
        raise EventQualificationError("EVENT_BOOTSTRAP_CONFIG_INVALID")
    if not isinstance(produced_at_utc, str):
        raise EventQualificationError("EVENT_PRODUCER_INPUT_INVALID")

    try:
        cost_report = conservative_tca(
            notional_usdt=float(cost_notional_usdt),
            funding_rate=cost_funding_rate,
        )
        cost_bps = float(cost_report["conservative_total_cost_bps"])
    except EventQualificationError:
        raise
    except Exception as exc:
        raise EventQualificationError(f"EVENT_COST_INVALID:{exc}") from exc
    if not math.isfinite(cost_bps) or cost_bps <= 0:
        raise EventQualificationError("EVENT_COST_INVALID")
    cost_provenance = _canonical_json(
        {
            "mechanism": COST_MECHANISM_REF,
            "notional_usdt": float(cost_notional_usdt),
            "funding_rate": cost_funding_rate,
            "cost_bps": cost_bps,
            "components": cost_report["components"],
        }
    )

    seed_material = _canonical_json(
        {
            "policy_ref": frozen["policy_ref"],
            "research_unit_ref": unit_ref,
            "hypothesis_ref": hypothesis,
            "dataset_ref": dataset,
            "evidence_fingerprint": evidence_fp,
            "cost_bps": cost_bps,
            "bootstrap_r": bootstrap_r,
            "long_returns_bps": list(long_returns_bps),
            "short_returns_bps": list(short_returns_bps),
        }
    )
    long_seed = derive_event_seed(seed_material, "long")
    short_seed = derive_event_seed(seed_material, "short")

    min_n = int(frozen["min_n_per_direction"])
    long_stats = compute_directional_stats(
        direction="long",
        gross_returns_bps=long_returns_bps,
        cost_bps=cost_bps,
        cost_provenance=COST_MECHANISM_REF,
        min_n=min_n,
        bootstrap_r=bootstrap_r,
        seed=long_seed,
        regime_tags=long_regime_tags,
    )
    short_stats = compute_directional_stats(
        direction="short",
        gross_returns_bps=short_returns_bps,
        cost_bps=cost_bps,
        cost_provenance=COST_MECHANISM_REF,
        min_n=min_n,
        bootstrap_r=bootstrap_r,
        seed=short_seed,
        regime_tags=short_regime_tags,
    )
    long_verdict = qualify_direction(
        n=long_stats.n,
        min_n=min_n,
        net_edge_bps=long_stats.net_edge_bps,
        ci_low_bps=long_stats.ci_low_bps,
    )
    short_verdict = qualify_direction(
        n=short_stats.n,
        min_n=min_n,
        net_edge_bps=short_stats.net_edge_bps,
        ci_low_bps=short_stats.ci_low_bps,
    )
    overall = aggregate_directions(
        long_verdict=long_verdict, short_verdict=short_verdict
    )
    criteria = build_criterion_results(
        long_verdict=long_verdict,
        short_verdict=short_verdict,
        stability_recorded=True,
    )

    def _direction_blob(stats: Any, verdict: str, seed: int) -> str:
        return _canonical_json(
            {
                "direction": stats.direction,
                "n": stats.n,
                "gross_mean_bps": stats.gross_mean_bps,
                "cost_bps": stats.cost_bps,
                "net_edge_bps": stats.net_edge_bps,
                "ci_low_bps": stats.ci_low_bps,
                "ci_high_bps": stats.ci_high_bps,
                "bootstrap_r": stats.bootstrap_r,
                "bootstrap_seed": seed,
                "sample_sufficient": stats.sample_sufficient,
                "verdict": verdict,
                "stability_diagnostic": stats.stability_diagnostic,
                "regime_diagnostic": stats.regime_diagnostic,
            }
        )

    evidence_refs = {
        EVIDENCE_FINGERPRINT_KEY: evidence_fp,
        "policy_ref": frozen["policy_ref"],
        "threshold_provenance": _canonical_json(
            {
                "min_n_per_direction": frozen["min_n_per_direction"],
                "min_net_bps": frozen["min_net_bps"],
                "confidence_level": frozen["confidence_level"],
                "bootstrap_r_min": frozen["bootstrap_r_min"],
                "bootstrap_r_used": bootstrap_r,
                "aggregation": frozen["aggregation"],
                "stability": frozen["stability"],
                "regime": frozen["regime"],
                "cost_basis": frozen["cost_basis"],
                "human_decision_ref": frozen["human_decision_ref"],
            }
        ),
        "cost_provenance": cost_provenance,
        "population": _canonical_json(
            {
                "research_unit_ref": unit_ref,
                "hypothesis_ref": hypothesis,
                "dataset_ref": dataset,
                "evidence_fingerprint": evidence_fp,
            }
        ),
        "long": _direction_blob(long_stats, long_verdict, long_seed),
        "short": _direction_blob(short_stats, short_verdict, short_seed),
    }

    try:
        result = QualificationResult(
            research_unit_ref=unit_ref,
            research_unit_identity_sha256=identity_sha,
            research_unit_lock_sha256=lock_sha,
            hypothesis_ref=hypothesis,
            evaluation_contract_ref=POLICY_REF,
            claim_verdict_fingerprint="",
            claim_status="NOT_APPLICABLE",
            criterion_results=criteria,
            qualification_status=overall,  # type: ignore[arg-type]
            evidence_refs=evidence_refs,
            producer_identity=PRODUCER_IDENTITY,
            produced_at_utc=produced_at_utc,
        )
    except Exception as exc:
        raise EventQualificationError(f"EVENT_PRODUCER_INVALID_RESULT:{exc}") from exc
    verdict = verify_qualification_result(result)
    if not verdict.ok:
        raise EventQualificationError(
            "EVENT_PRODUCER_INVALID_RESULT:" + ",".join(verdict.reasons)
        )
    return result
