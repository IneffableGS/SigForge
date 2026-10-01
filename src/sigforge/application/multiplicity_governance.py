"""RG-05 Multiplicity governance (evidence-based; method = OPEN).

Semantics locked by repository forensic:

* correction_required = tests_conducted > 1  (h_xsec_multiplicity precedent,
  now implemented as governance data model)
* tests_conducted <= 1 -> NOT_REQUIRED
* tests_conducted > 1 and no declared correction method -> BLOCKED
  (the correction METHOD itself is OPEN - never invented here)
* a declared method produces DECLARED; adjusted statistics produce COMPUTED;
  independent verification produces VERIFIED

Reconciliation (executed vs declared, fail-closed):

* every ledger attempt must be registered in the enumeration
* executed attempts must not exceed the declared enumeration
* duplicate attempt identities fail closed
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from sigforge.contracts.research_attempt import ResearchAttempt

MULTIPLICITY_STATUSES = (
    "NOT_REQUIRED",
    "DECLARED",
    "BLOCKED",
    "COMPUTED",
    "VERIFIED",
)


@dataclass(frozen=True)
class MultiplicityGovernance:
    tests_conducted: int
    enumerated_attempt_count: int
    correction_required: bool
    status: Literal["NOT_REQUIRED", "DECLARED", "BLOCKED", "COMPUTED", "VERIFIED"]
    correction_method: str | None = None
    correction_scope: str | None = None
    adjusted_statistics_ref: str | None = None
    provenance_fingerprint: str | None = None


def evaluate_multiplicity(
    *,
    tests_conducted: int,
    enumerated_attempt_count: int,
    correction_method: str | None = None,
    correction_scope: str | None = None,
    adjusted_statistics_ref: str | None = None,
) -> MultiplicityGovernance:
    """Evidence-based multiplicity status (method stays OPEN - never chosen)."""
    if tests_conducted <= 1:
        return MultiplicityGovernance(
            tests_conducted=tests_conducted,
            enumerated_attempt_count=enumerated_attempt_count,
            correction_required=False,
            status="NOT_REQUIRED",
        )
    if not correction_method:
        return MultiplicityGovernance(
            tests_conducted=tests_conducted,
            enumerated_attempt_count=enumerated_attempt_count,
            correction_required=True,
            status="BLOCKED",
            correction_method=None,
            correction_scope=correction_scope,
        )
    if adjusted_statistics_ref:
        status = "COMPUTED"
    else:
        status = "DECLARED"
    return MultiplicityGovernance(
        tests_conducted=tests_conducted,
        enumerated_attempt_count=enumerated_attempt_count,
        correction_required=True,
        status=status,  # type: ignore[arg-type]
        correction_method=correction_method,
        correction_scope=correction_scope,
        adjusted_statistics_ref=adjusted_statistics_ref,
    )


@dataclass(frozen=True)
class ReconciliationVerdict:
    ok: bool
    reasons: tuple[str, ...] = field(default=())
    executed_count: int = 0
    declared_count: int = 0


def reconcile_attempts(
    enumeration: Any,
    ledger: Any,
) -> ReconciliationVerdict:
    """Fail-closed reconciliation of ledger attempts vs the enumeration."""
    reasons: list[str] = []
    allowed = set(enumeration.attempt_ids)
    entries: list[ResearchAttempt] = list(getattr(ledger, "entries", []) or [])
    ids = [e.attempt_id for e in entries]
    duplicates = {i for i in ids if ids.count(i) > 1}
    for dup in sorted(duplicates):
        reasons.append(f"DUPLICATE_ATTEMPT_IDENTITY:{dup}")
    for attempt_id, entry in zip(ids, entries):
        if attempt_id not in allowed:
            reasons.append(f"UNREGISTERED_ATTEMPT:{attempt_id}")
    declared = enumeration.attempt_count
    executed = len(entries)
    if executed > declared:
        reasons.append(f"EXECUTED_GT_DECLARED:{executed}>{declared}")
    return ReconciliationVerdict(
        ok=not reasons,
        reasons=tuple(reasons),
        executed_count=executed,
        declared_count=declared,
    )


# ---------------------------------------------------------------------------
# Holm step-down multiple testing correction (RG-06, Human Gate 2026-09-17)
# ---------------------------------------------------------------------------


def holm_step_down(
    p_values: list[float],
    alpha: float = 0.05,
) -> list[bool]:
    """Holm-Bonferroni step-down procedure.

    Standard textbook algorithm:

    1. Sort p-values ascending: p(1) ≤ p(2) ≤ … ≤ p(m)
    2. For i = 1 to m: reject H(i) if p(i) ≤ α / (m − i + 1)
    3. Stop at the first non-rejection; all subsequent are also non-rejected

    Args:
        p_values: raw p-values from m independent tests (order preserved
                  in the output)
        alpha: family-wise error rate (e.g. 0.05)

    Returns:
        List[bool] in the same order as the input, True if the
        corresponding null hypothesis is rejected after Holm correction.
    """
    m = len(p_values)
    if m == 0:
        return []

    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    results = [False] * m

    for rank, (orig_idx, p) in enumerate(indexed):
        threshold = alpha / (m - rank)
        if p <= threshold:
            results[orig_idx] = True
        else:
            break  # Holm step-down: stop at first non-rejection

    return results


def one_sided_p_value(
    mean_bps: float,
    std_bps: float,
    n: int,
) -> float:
    """One-sided p-value for H0: mean ≤ 0 vs H1: mean > 0.

    Uses the normal approximation (consistent with the 1.96 × SE CI
    used throughout the certification pipeline). For the purpose of
    Holm ordering, only the relative magnitude matters.
    """
    if n < 2:
        return 1.0
    if std_bps <= 0:
        return 0.0 if mean_bps > 0 else 1.0
    se = std_bps / math.sqrt(n)
    z = mean_bps / se
    p = 1.0 - 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return max(0.0, min(1.0, p))


# ---------------------------------------------------------------------------
# Independent-verification promotion to VERIFIED
#
# Adopted 2026-10-01 by DEC-VS02D-QUAL-CRITERIA-2026-10-01 (CHG-2026-09-071):
# only the independent verification act may set VERIFIED. The status vocabulary,
# `evaluate_multiplicity` and every existing caller stay unchanged: a failed
# verification simply never calls this function, so the criterion stays NOT_RUN.
# ---------------------------------------------------------------------------

VERIFIABLE_FOR_PROMOTION = ("DECLARED", "COMPUTED")


class IndependentVerificationError(RuntimeError):
    """An independent-verification promotion was refused (fail-closed)."""


def record_independent_verification(
    *,
    governance: MultiplicityGovernance,
    verification_fingerprint: str,
    verifier_identity: str,
) -> MultiplicityGovernance:
    """Promote an independently verified family record to ``VERIFIED``.

    Rules:
      * only ``DECLARED`` or ``COMPUTED`` may be promoted;
      * ``BLOCKED`` / ``NOT_REQUIRED`` / ``VERIFIED`` are refused;
      * the act must be attributable: a 64-hex verification fingerprint and a
        non-empty verifier identity are mandatory;
      * the producer may not verify itself — the caller (the verifier) is
        responsible for keeping the two owners distinct.
    """
    from sigforge.contracts.canonical_serialization import is_hex64

    if governance.correction_required and governance.status in VERIFIABLE_FOR_PROMOTION:
        pass
    else:
        raise IndependentVerificationError(
            f"MULTIPLICITY_NOT_PROMOTABLE:{governance.status}"
        )
    if not is_hex64(str(verification_fingerprint)):
        raise IndependentVerificationError("VERIFICATION_FINGERPRINT_INVALID")
    if not str(verifier_identity).strip():
        raise IndependentVerificationError("VERIFIER_IDENTITY_MISSING")
    return MultiplicityGovernance(
        tests_conducted=governance.tests_conducted,
        enumerated_attempt_count=governance.enumerated_attempt_count,
        correction_required=governance.correction_required,
        status="VERIFIED",
        correction_method=governance.correction_method,
        correction_scope=governance.correction_scope,
        adjusted_statistics_ref=governance.adjusted_statistics_ref,
        provenance_fingerprint=str(verification_fingerprint),
    )
