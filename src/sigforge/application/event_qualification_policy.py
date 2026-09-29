"""Event Qualification frozen policy (Human Policy Decision 2026-09-29).

The eight human decisions (HD-01..HD-08 + HD-07b) are canonical policy.
They are represented here as validated snapshot constants, NOT as implicit
defaults: the producer takes an explicit policy snapshot from the caller and
rejects anything that deviates (fail-closed, no ``value or default``).

Threshold-artifact decision (EVQ-1 mapping): ``MeasurementQualificationThreshold``
is measurement-plane-only by its own contract (docstring + ``APPLIES_TO``) and
must never be derived from another plane. Forcing event policy into it would
require modifying its semantics, which is an explicit STOP condition. The event
policy snapshot below is therefore the threshold artifact for the event plane;
its provenance (policy ref + human decision ref) is recorded in the result's
``evidence_refs``.

Frozen semantic scope (MVP): existence of a positive, statistically-supported
net edge in a defined research population. Stability and regime are
diagnostic-only and must still be recorded, never silently dropped.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

POLICY_REF: str = "event-qualification-policy-v1"
HUMAN_DECISION_REF: str = "event-qualification-human-policy-decision-2026-09-29"

MIN_N_PER_DIRECTION: int = 50
MIN_NET_BPS: float = 0.0
CONFIDENCE_LEVEL: float = 0.95
BOOTSTRAP_R_MIN: int = 2000
AGGREGATION: str = "AND"
STABILITY: str = "diagnostic-only"
REGIME: str = "diagnostic-only"
COST_BASIS: str = "conservative_tca"

FROZEN_EVENT_QUALIFICATION_POLICY: dict[str, Any] = {
    "policy_ref": POLICY_REF,
    "human_decision_ref": HUMAN_DECISION_REF,
    "min_n_per_direction": MIN_N_PER_DIRECTION,
    "min_net_bps": MIN_NET_BPS,
    "confidence_level": CONFIDENCE_LEVEL,
    "bootstrap_r_min": BOOTSTRAP_R_MIN,
    "aggregation": AGGREGATION,
    "stability": STABILITY,
    "regime": REGIME,
    "cost_basis": COST_BASIS,
}

_POLICY_KEYS: tuple[str, ...] = tuple(sorted(FROZEN_EVENT_QUALIFICATION_POLICY))


class EventQualificationPolicyError(RuntimeError):
    """Fail-closed policy error (machine-readable reason)."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_event_policy(snapshot: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate a caller-supplied policy snapshot against frozen policy.

    Returns a normalized copy on exact match; raises
    ``EventQualificationPolicyError`` otherwise. Missing snapshots, unknown
    keys, type deviations and value deviations all fail closed.
    """
    if snapshot is None:
        raise EventQualificationPolicyError("EVENT_POLICY_MISSING")
    if not isinstance(snapshot, Mapping):
        raise EventQualificationPolicyError("EVENT_POLICY_MALFORMED")
    provided = set(snapshot.keys())
    expected = set(_POLICY_KEYS)
    unknown = sorted(provided - expected)
    if unknown:
        raise EventQualificationPolicyError(
            "EVENT_POLICY_UNKNOWN_KEY:" + ",".join(unknown)
        )
    missing = sorted(expected - provided)
    if missing:
        raise EventQualificationPolicyError(
            "EVENT_POLICY_FIELD_MISSING:" + ",".join(missing)
        )
    for key in _POLICY_KEYS:
        frozen = FROZEN_EVENT_QUALIFICATION_POLICY[key]
        given = snapshot[key]
        if isinstance(frozen, bool) or not _is_number(frozen):
            if type(given) is not type(frozen) or given != frozen:
                raise EventQualificationPolicyError(f"EVENT_POLICY_MISMATCH:{key}")
        else:
            if not _is_number(given) or given != frozen:
                raise EventQualificationPolicyError(f"EVENT_POLICY_MISMATCH:{key}")
    return dict(snapshot)
