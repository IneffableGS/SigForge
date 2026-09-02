"""P0-E Step B: TradeIntent provenance deep module.

Small interface, deep implementation:
  - ``build_provenance`` assembles the canonical ``DecisionProvenance`` block
    from council / alpha authority / P0-C opportunity sources without ever
    fabricating facts (missing source -> explicit None; explicit inputs beat
    legacy ``strategy_source`` fields);
  - ``validate_provenance`` enforces structural consistency (P0-E) or the full
    first-live required matrix (P0-H preview, NOT wired).

``strategy_source`` remains a legacy carrier: this module reads it for
fallback but never writes to it.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.provenance import (
    DecisionProvenance,
    ProvenanceVerdict,
    UniverseRef,
)

_FULL_REQUIRED = (
    "alpha_ref",
    "decision_id",
    "strategy_id",
    "hypothesis_id",
    "candidate_rank",
    "selection_reason",
    "universe_provenance",
    "direction_reason",
    "sizing_rationale",
    "data_provenance",
)

_STRING_FIELDS = (
    "decision_id",
    "strategy_id",
    "hypothesis_id",
    "agent_id",
    "alpha_ref",
    "regime",
    "selection_reason",
    "direction_reason",
    "model_version",
)

V2_FIELDS = (
    "dataset_identity",
    "feature_version",
    "model_artifact_hash",
    "regime_version",
    "config_hash",
    "code_version",
    "dependency_fingerprint",
    "random_seed",
    "input_snapshot_hash",
)

# T6-R: identities required before a decision record may be considered fully
# reproducible. dataset_identity / feature_version are deferred capabilities
# (EVIDENCE MISSING) today, so current records stay PARTIAL — never REPRODUCIBLE.
REPRODUCIBILITY_REQUIRED = (
    "code_version",
    "config_hash",
    "dependency_fingerprint",
    "regime_version",
    "dataset_identity",
    "feature_version",
    "model_artifact_hash",
    "input_snapshot_hash",
)


def provenance_status(block: DecisionProvenance | None) -> str:
    """UNKNOWN / PARTIAL / REPRODUCIBLE interpretation of a provenance block.

    REPRODUCIBLE only when every required identity is present; a missing
    required identity is PARTIAL even when other real identities exist.
    Missing provenance evidence (or none) is UNKNOWN.
    """
    if block is None:
        return "UNKNOWN"
    present_any = any(
        getattr(block, f, None) is not None for f in REPRODUCIBILITY_REQUIRED
    )
    if not present_any:
        return "UNKNOWN"
    missing_required = [
        f for f in REPRODUCIBILITY_REQUIRED if getattr(block, f, None) is None
    ]
    if missing_required:
        return "PARTIAL"
    return "REPRODUCIBLE"


def _universe_ref_from(universe_provenance: Any) -> UniverseRef | None:
    if universe_provenance is None:
        return None
    return UniverseRef(
        universe_version=str(getattr(universe_provenance, "universe_version", "") or ""),
        fingerprint=str(getattr(universe_provenance, "fingerprint", "") or ""),
        exchange=str(getattr(universe_provenance, "exchange", "") or ""),
        market_type=str(getattr(universe_provenance, "market_type", "") or ""),
        fresh=bool(getattr(universe_provenance, "fresh", False)),
    )


def _legacy(intent: TradeIntent) -> dict:
    return dict(intent.strategy_source or {})


def build_provenance(
    intent: TradeIntent,
    *,
    decision: Any | None = None,
    alpha: Any | None = None,
    decision_id: str | None = None,
    strategy_id: str | None = None,
    opportunity: Any | None = None,
    universe_provenance: Any | None = None,
    model_version: str = "",
    regime: str = "",
    direction_reason: str | None = None,
    sizing_rationale: dict[str, Any] | None = None,
) -> TradeIntent:
    """Stamp the canonical DecisionProvenance block onto a copy of intent.

    Source precedence (explicit > intent field > legacy strategy_source):
    - decision_id / strategy_id : explicit args > legacy
    - hypothesis_id / agent_id  : legacy (council agent votes)
    - alpha_ref                 : intent.alpha_ref > legacy alpha_authority
    - expected_edge_bps         : alpha.edge_bps > legacy alpha_authority
    - regime                    : explicit > None
    - candidate fields          : opportunity / universe_provenance
    Missing sources stay None (never derived or fabricated).
    """
    legacy = _legacy(intent)
    authority_meta = legacy.get("alpha_authority") or {}

    alpha_ref = intent.alpha_ref or authority_meta.get("alpha_ref")
    edge_bps = None
    if alpha is not None:
        edge_bps = getattr(alpha, "edge_bps", None)
    if edge_bps is None:
        edge_bps = authority_meta.get("edge_bps")

    candidate_rank = (
        getattr(opportunity, "candidate_rank", None)
        if opportunity is not None
        else None
    )
    selection_reason = (
        getattr(opportunity, "selection_reason", None)
        if opportunity is not None
        else None
    )

    data_provenance: dict[str, Any] = {}
    if universe_provenance is not None:
        data_provenance["universe"] = {
            "universe_version": str(
                getattr(universe_provenance, "universe_version", "") or ""
            ),
            "fingerprint": str(getattr(universe_provenance, "fingerprint", "") or ""),
            "exchange": str(getattr(universe_provenance, "exchange", "") or ""),
            "market_type": str(getattr(universe_provenance, "market_type", "") or ""),
        }
    if model_version:
        data_provenance["model_version"] = model_version

    block = DecisionProvenance(
        decision_id=decision_id or legacy.get("decision_id"),
        strategy_id=strategy_id or legacy.get("strategy_id"),
        hypothesis_id=legacy.get("hypothesis_id"),
        agent_id=legacy.get("agent_id"),
        alpha_ref=alpha_ref,
        expected_edge_bps=edge_bps,
        regime=regime or None,
        candidate_rank=candidate_rank,
        selection_reason=selection_reason,
        universe_provenance=_universe_ref_from(universe_provenance),
        direction_reason=direction_reason,
        sizing_rationale=sizing_rationale,
        data_provenance=data_provenance,
        model_version=model_version or None,
    )
    return intent.model_copy(update={"decision_provenance": block})


def build_provenance_v2(
    intent: TradeIntent,
    *,
    dataset_identity: dict[str, Any] | None = None,
    feature_version: str | None = None,
    model_artifact_hash: str | None = None,
    regime_version: str | None = None,
    config_hash: str | None = None,
    code_version: str | None = None,
    dependency_fingerprint: str | None = None,
    random_seed: int | None = None,
    input_snapshot_hash: str | None = None,
) -> TradeIntent:
    """Upgrade the provenance block on a copy of intent to v2 (additive).

    Fills only values explicitly provided by deterministic sources; every
    unavailable v2 field stays None and is recorded in ``missing_fields`` so
    PARTIAL provenance is explicit and never fabricated (ADR-0515 T6).
    ``timezone`` is pinned to UTC (canonical clock for all decision records).
    """
    existing = intent.decision_provenance
    base = existing.model_dump() if existing is not None else {}
    for key in ("version", "missing_fields", "timezone", *V2_FIELDS):
        base.pop(key, None)
    v2_values = {
        "dataset_identity": dataset_identity,
        "feature_version": feature_version,
        "model_artifact_hash": model_artifact_hash,
        "regime_version": regime_version,
        "config_hash": config_hash,
        "code_version": code_version,
        "dependency_fingerprint": dependency_fingerprint,
        "random_seed": random_seed,
        "input_snapshot_hash": input_snapshot_hash,
    }
    missing = [k for k in V2_FIELDS if v2_values[k] is None]
    block = DecisionProvenance(
        **base,
        version="2",
        timezone="UTC",
        **v2_values,
        missing_fields=missing,
    )
    return intent.model_copy(update={"decision_provenance": block})


def validate_provenance(
    intent: TradeIntent,
    *,
    mode: Literal["structural", "full"] = "structural",
) -> ProvenanceVerdict:
    """Validate provenance structure/consistency (structural) or the full
    first-live required matrix (full - P0-H preview, not wired)."""
    if mode == "full":
        block = intent.decision_provenance
        if block is None:
            return ProvenanceVerdict(
                passed=False, mode=mode, reasons=["decision_provenance missing"]
            )
        reasons: list[str] = []
        for field in _FULL_REQUIRED:
            value = getattr(block, field)
            if value is None or value == "" or (isinstance(value, dict) and not value):
                reasons.append(f"{field} missing")
        # intent_source is an intent-level provenance field: required by the
        # full (P0-H) gate, not by structural validation (contract default
        # is None and paper/plumbing paths may omit it).
        if intent.intent_source is None:
            reasons.append("intent_source missing")
        return ProvenanceVerdict(passed=not reasons, mode=mode, reasons=reasons)

    reasons: list[str] = []
    if not intent.correlation_id:
        reasons.append("correlation_id missing")
    if intent.confidence is None or not (0.0 <= float(intent.confidence) <= 1.0):
        reasons.append("confidence out of range")
    if not (intent.thesis_summary or "").strip():
        reasons.append("thesis_summary missing")

    block = intent.decision_provenance
    if block is not None:
        for name in _STRING_FIELDS:
            value = getattr(block, name)
            if isinstance(value, str) and value == "":
                reasons.append(f"{name} empty string (use None)")
        if (
            block.expected_edge_bps is not None
            and not math.isfinite(float(block.expected_edge_bps))
        ):
            reasons.append("expected_edge_bps not finite")
        if (
            block.alpha_ref is not None
            and intent.alpha_ref is not None
            and block.alpha_ref != intent.alpha_ref
        ):
            reasons.append("alpha_ref mismatch between intent and decision_provenance")
        candidate_present = [
            value is not None
            for value in (
                block.candidate_rank,
                block.selection_reason,
                block.universe_provenance,
            )
        ]
        if any(candidate_present) and not all(candidate_present):
            reasons.append(
                "candidate provenance partial (rank/reason/universe must be "
                "all present or all absent)"
            )
        if (
            block.candidate_rank is not None
            and not isinstance(block.candidate_rank, int)
            or (
                isinstance(block.candidate_rank, int)
                and block.candidate_rank < 1
            )
        ):
            reasons.append("candidate_rank must be a positive integer")
        if block.expected_edge_bps is not None and block.alpha_ref is None:
            reasons.append("expected_edge_bps without alpha_ref")

    return ProvenanceVerdict(passed=not reasons, mode=mode, reasons=reasons)
