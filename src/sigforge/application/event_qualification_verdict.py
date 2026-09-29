"""EVQ-3: directional verdicts and HD-07 / HD-07b aggregation.

Directional rule (frozen HD-01..HD-03):

    n < min_n            -> INSUFFICIENT (no bypass: a large net or a good-looking
                            CI never overrides the sample gate)
    net_edge <= 0        -> NOT_QUALIFIED
    CI lower <= 0        -> NOT_QUALIFIED
    otherwise            -> QUALIFIED

Stability and regime are diagnostic-only and never enter the verdict above.

Aggregation (frozen HD-07b, applied in this exact order):

    1. Long QUALIFIED and Short QUALIFIED -> QUALIFIED
    2. any direction INSUFFICIENT         -> INSUFFICIENT
    3. any direction NOT_QUALIFIED        -> NOT_QUALIFIED
    4. otherwise                          -> NOT_RUN (NOT_RUN is preserved and
                                             never silently mapped to INSUFFICIENT)

No fifth state is created. Criterion mapping into the canonical four slots
(contract requires exactly oos/robustness/replication/multiplicity; the claim
plane already assigns them per-plane meanings, so the event plane documents
its own here, with full directional detail in ``evidence_refs``):

    oos          <- Long directional gate (PASS / FAIL / NOT_RUN)
    replication  <- Short directional gate, the independent directional
                    replication of the edge hypothesis (PASS / FAIL / NOT_RUN)
    robustness   <- stability diagnostic availability (PASS when recorded,
                    NOT_RUN when not; never FAIL: diagnostic-only per HD-04)
    multiplicity <- aggregation completeness (PASS when both directions were
                    evaluated, i.e. neither is NOT_RUN; NOT_RUN otherwise)
"""

from __future__ import annotations

import math
from typing import Any, Literal

from sigforge.contracts.qualification_result import QUALIFICATION_CRITERIA

DirectionVerdict = Literal["QUALIFIED", "NOT_QUALIFIED", "INSUFFICIENT", "NOT_RUN"]

VERDICTS: tuple[str, str, str, str] = (
    "QUALIFIED",
    "NOT_QUALIFIED",
    "INSUFFICIENT",
    "NOT_RUN",
)


class EventVerdictError(RuntimeError):
    """Fail-closed verdict error (machine-readable reason)."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def qualify_direction(
    *,
    n: int,
    min_n: int,
    net_edge_bps: float | None,
    ci_low_bps: float | None,
) -> str:
    """One direction's verdict from its statistics (no cross-direction logic)."""
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise EventVerdictError("EVENT_VERDICT_N_INVALID")
    if not isinstance(min_n, int) or isinstance(min_n, bool) or min_n < 1:
        raise EventVerdictError("EVENT_VERDICT_MIN_N_INVALID")
    if n < min_n:
        return "INSUFFICIENT"
    if net_edge_bps is None or ci_low_bps is None:
        raise EventVerdictError("EVENT_VERDICT_STATS_MISSING")
    if (
        not _is_number(net_edge_bps)
        or not _is_number(ci_low_bps)
        or not math.isfinite(net_edge_bps)
        or not math.isfinite(ci_low_bps)
    ):
        raise EventVerdictError("EVENT_VERDICT_STATS_INVALID")
    if net_edge_bps <= 0:
        return "NOT_QUALIFIED"
    if ci_low_bps <= 0:
        return "NOT_QUALIFIED"
    return "QUALIFIED"


def aggregate_directions(*, long_verdict: str, short_verdict: str) -> str:
    """Overall verdict from two directional verdicts (HD-07b order)."""
    for name, verdict in (("long", long_verdict), ("short", short_verdict)):
        if verdict not in VERDICTS:
            raise EventVerdictError(f"EVENT_VERDICT_INVALID:{name}")
    if long_verdict == "QUALIFIED" and short_verdict == "QUALIFIED":
        return "QUALIFIED"
    if "INSUFFICIENT" in (long_verdict, short_verdict):
        return "INSUFFICIENT"
    if "NOT_QUALIFIED" in (long_verdict, short_verdict):
        return "NOT_QUALIFIED"
    return "NOT_RUN"


def _gate_to_criterion(verdict: str) -> str:
    if verdict == "QUALIFIED":
        return "PASS"
    if verdict == "NOT_QUALIFIED":
        return "FAIL"
    return "NOT_RUN"


def build_criterion_results(
    *,
    long_verdict: str,
    short_verdict: str,
    stability_recorded: bool,
) -> dict[str, str]:
    """Map directional outcomes into the canonical four criterion slots."""
    for name, verdict in (("long", long_verdict), ("short", short_verdict)):
        if verdict not in VERDICTS:
            raise EventVerdictError(f"EVENT_VERDICT_INVALID:{name}")
    if not isinstance(stability_recorded, bool):
        raise EventVerdictError("EVENT_VERDICT_STABILITY_FLAG_INVALID")
    results = {
        "oos": _gate_to_criterion(long_verdict),
        "replication": _gate_to_criterion(short_verdict),
        "robustness": "PASS" if stability_recorded else "NOT_RUN",
        "multiplicity": (
            "PASS"
            if "NOT_RUN" not in (long_verdict, short_verdict)
            else "NOT_RUN"
        ),
    }
    assert set(results) == set(QUALIFICATION_CRITERIA)
    return results
