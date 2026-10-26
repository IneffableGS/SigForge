"""Data-layer clock semantics contract (C-L1-06 + HG-L1-4 + Q-08).

Four clocks, never conflated:

    venue_event_time   exchange event time  -> venue chronology, dataset window
    receive_time       local receive time   -> ARRIVAL-BBO ECONOMIC ATTRIBUTION
    processing_time    not defined (UNKNOWN in this repository)
    persistence_time   when a record was written -> never a decision input

HG-L1-4 adopted the real production semantics: arrival-BBO economic attribution
is ``receive_time`` and must not be disguised as ``venue_event_time``.

Q-08 fixed the boundary of that decision:

* NEW observations declare ``ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION``;
* the 28,417 historical observations that carry the legacy declaration stay
  byte-identical -- they are a recorded **Historical Semantic Exception**, never
  rewritten, relabelled or recomputed.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ClockSemantics(StrEnum):
    """The four clocks that may be named in a data layer artifact."""

    VENUE_EVENT_TIME = "venue_event_time"
    RECEIVE_TIME = "receive_time"
    PROCESSING_TIME = "processing_time"
    PERSISTENCE_TIME = "persistence_time"


#: HG-L1-4: the arrival-BBO economic attribution clock.
ARRIVAL_BBO_ATTRIBUTION_CLOCK = ClockSemantics.RECEIVE_TIME
#: The dataset window of the self-collected bookTicker stream is venue-driven.
ARRIVAL_BBO_DATASET_WINDOW_CLOCK = ClockSemantics.VENUE_EVENT_TIME
#: Venue time is retained for chronology and latency diagnostics only.
ARRIVAL_BBO_DIAGNOSTIC_CLOCK = ClockSemantics.VENUE_EVENT_TIME

#: Declaration string written into NEW observations.
ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION = (
    "receive_time_for_economic_attribution__venue_event_time_for_venue_chronology"
)

#: The declaration carried by the historical observations (immutable).
LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS = (
    "venue_event_time_for_attribution__local_receive_time_for_diagnostics"
)

LEGACY_ARRIVAL_BBO_OBSERVATION_COUNT = 28_417
LEGACY_ARRIVAL_BBO_LAST_OBSERVED_AT_UTC = "2026-09-26T15:57:51.439000Z"

REASON_HISTORICAL_CLOCK_DECLARATION = "HISTORICAL_CLOCK_DECLARATION_DRIFT"


def historical_semantic_exception() -> dict[str, Any]:
    """The recorded exception (evidence, not authority).

    It documents why the same table carries two declaration strings and states
    that no rewrite is authorized. Any reclassification / regeneration /
    migration needs its own proposal and a new Human Gate (Q-08).
    """
    return {
        "id": "L1-HSE-ARRIVAL-BBO-CLOCK-1",
        "reason_code": REASON_HISTORICAL_CLOCK_DECLARATION,
        "observed_declaration": LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS,
        "actual_attribution_clock": str(ARRIVAL_BBO_ATTRIBUTION_CLOCK),
        "observation_count": LEGACY_ARRIVAL_BBO_OBSERVATION_COUNT,
        "last_observed_at_utc": LEGACY_ARRIVAL_BBO_LAST_OBSERVED_AT_UTC,
        "mutation_authorized": False,
        "requires_new_human_gate": (
            "reclassification",
            "regeneration",
            "migration",
        ),
    }


def is_legacy_declaration(value: str) -> bool:
    """True when an observation carries the immutable historical declaration."""
    return str(value) == LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS


__all__ = [
    "ARRIVAL_BBO_ATTRIBUTION_CLOCK",
    "ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION",
    "ARRIVAL_BBO_DATASET_WINDOW_CLOCK",
    "ARRIVAL_BBO_DIAGNOSTIC_CLOCK",
    "ClockSemantics",
    "LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS",
    "LEGACY_ARRIVAL_BBO_LAST_OBSERVED_AT_UTC",
    "LEGACY_ARRIVAL_BBO_OBSERVATION_COUNT",
    "REASON_HISTORICAL_CLOCK_DECLARATION",
    "historical_semantic_exception",
    "is_legacy_declaration",
]
