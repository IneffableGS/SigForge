"""Discovery clean-UTC-day governance (research plane only).

Predicate authority (not invented here): the unit contract's clean-day
definition, recorded in the governed discovery-ledger rules —

    clean day = complete UTC day with a sealed manifest, heartbeat continuity,
    coverage audit PASS, clock PASS, watermark not THROTTLE/PAUSED and WORM
    integrity PASS

This module implements exactly that predicate plus the ordered, one-count-per-UTC
-day arithmetic and the completion decision against the Research Unit's active
Discovery target (for H-BBO-CD the active spec declares 30 clean UTC days).

Properties guaranteed by construction:
  * counting is by UTC calendar day, never by elapsed hours, uptime or heartbeat
    count;
  * a UTC day can contribute at most one count;
  * fail-closed — any missing, unknown or non-PASS signal makes the day NOT clean;
  * no automatic extension (``extension_allowed`` is always ``False``);
  * no result-dependent input: performance, PnL, IC or signal values are not
    parameters of any function here.

Pure functions only: no IO, no ambient clock, no registry, no CLI, no service.
This is a research-plane helper and never imports certification, execution or
claim planes.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

CLEAN_DAY_PREDICATE_VERSION = "clean-day-v1"

PASS = "PASS"
STATE_COMPLETE = "COMPLETE"
STATE_NOT_COMPLETE = "NOT_COMPLETE"

ALLOWED_WATERMARK_STATES = ("SAFE", "WARNING")

# Status vocabulary of the *existing* repository evidence producers. Cited, not
# invented here -- these literals come from the artifacts that already exist:
#   heartbeat          DiscoveryObservation.heartbeat_status  -> "HEALTHY"
#                      (tests/test_discovery_observation_governance.py)
#   clock              DiscoveryObservation.clock_status      -> "SYNCED"
#   data integrity     DiscoveryObservation.data_integrity_status -> "PASS"
#   coverage audit     book_ticker_acquisition per-symbol verdict     -> "PASS" / "FAIL"
#   storage watermark  bookticker disk_watermark.classify()   -> SAFE / WARNING /
#                                                               THROTTLE / PAUSED
#   manifest seal      bookticker day manifest (atomic seal)  -> sealed / unsealed
OBSERVATION_HEARTBEAT_CONTINUOUS = "HEALTHY"
OBSERVATION_CLOCK_PASS = "SYNCED"

REASON_MANIFEST_NOT_SEALED = "MANIFEST_NOT_SEALED"
REASON_HEARTBEAT_NOT_CONTINUOUS = "HEARTBEAT_NOT_CONTINUOUS"
REASON_COVERAGE_NOT_PASS = "COVERAGE_NOT_PASS"
REASON_CLOCK_NOT_PASS = "CLOCK_NOT_PASS"
REASON_WATERMARK_BLOCKED = "WATERMARK_BLOCKED"
REASON_WORM_INTEGRITY_NOT_PASS = "WORM_INTEGRITY_NOT_PASS"
REASON_INVALID_UTC_DAY = "INVALID_UTC_DAY"
REASON_DUPLICATE_DAY_CONFLICT = "DUPLICATE_DAY_CONFLICT"
REASON_NO_DISCOVERY_START_BOUNDARY = "NO_DISCOVERY_START_BOUNDARY"
REASON_EXCLUDED_BY_GOVERNANCE = "EXCLUDED_BY_GOVERNANCE"
REASON_BEFORE_WINDOW_START = "BEFORE_WINDOW_START"
REASON_NO_AUTOMATIC_EXTENSION = "NO_AUTOMATIC_EXTENSION"

_UTC_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class DayIntegrityFacts:
    """The six governed daily integrity signals for one UTC day."""

    utc_day: str
    manifest_sealed: bool
    heartbeat_continuous: bool
    coverage_status: str
    clock_status: str
    watermark_state: str
    worm_integrity: str


@dataclass(frozen=True)
class CleanDayVerdict:
    """Fail-closed clean-day predicate outcome for one UTC day."""

    utc_day: str
    clean: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class DiscoveryCleanDayState:
    """Ordered clean-day count versus the active Discovery target."""

    target_days: int
    clean_day_count: int
    clean_days: tuple[str, ...]
    non_clean_days: tuple[tuple[str, tuple[str, ...]], ...]
    excluded_days: tuple[tuple[str, tuple[str, ...]], ...]
    duplicate_conflict_days: tuple[str, ...]
    state: str
    extension_allowed: bool
    reasons: tuple[str, ...]


def evaluate_clean_day(facts: DayIntegrityFacts) -> CleanDayVerdict:
    """Evaluate the governed clean-day predicate (fail-closed)."""
    reasons: list[str] = []
    if not isinstance(facts.utc_day, str) or not _UTC_DAY_RE.fullmatch(facts.utc_day):
        reasons.append(REASON_INVALID_UTC_DAY)
    if facts.manifest_sealed is not True:
        reasons.append(REASON_MANIFEST_NOT_SEALED)
    if facts.heartbeat_continuous is not True:
        reasons.append(REASON_HEARTBEAT_NOT_CONTINUOUS)
    if facts.coverage_status != PASS:
        reasons.append(REASON_COVERAGE_NOT_PASS)
    if facts.clock_status != PASS:
        reasons.append(REASON_CLOCK_NOT_PASS)
    if facts.watermark_state not in ALLOWED_WATERMARK_STATES:
        reasons.append(REASON_WATERMARK_BLOCKED)
    if facts.worm_integrity != PASS:
        reasons.append(REASON_WORM_INTEGRITY_NOT_PASS)
    return CleanDayVerdict(
        utc_day=facts.utc_day, clean=not reasons, reasons=tuple(reasons)
    )


def _signal_key(facts: DayIntegrityFacts) -> tuple[Any, ...]:
    return (
        facts.manifest_sealed,
        facts.heartbeat_continuous,
        facts.coverage_status,
        facts.clock_status,
        facts.watermark_state,
        facts.worm_integrity,
    )


def count_discovery_clean_days(
    day_facts: Iterable[DayIntegrityFacts],
    *,
    target_days: int,
    window_start_day: str | None,
    excluded_days: Sequence[str] = (),
) -> DiscoveryCleanDayState:
    """Ordered clean-UTC-day count for one Discovery window.

    ``target_days`` is the active spec's Discovery target (30 for H-BBO-CD);
    callers pass it explicitly — this module performs no spec resolution.
    ``window_start_day`` is the authorized Discovery start boundary in UTC-day
    form; ``None`` means no boundary is authorized, and then nothing is counted.
    """
    if isinstance(target_days, bool) or not isinstance(target_days, int) or target_days < 1:
        raise ValueError(f"target_days must be a positive int, got {target_days!r}")
    if window_start_day is not None and not _UTC_DAY_RE.fullmatch(str(window_start_day)):
        raise ValueError(f"window_start_day must be YYYY-MM-DD, got {window_start_day!r}")

    excluded_set = {str(day) for day in excluded_days}
    ordered_days = sorted({str(f.utc_day) for f in day_facts})
    by_day: dict[str, list[DayIntegrityFacts]] = {day: [] for day in ordered_days}
    for facts in day_facts:
        by_day.setdefault(str(facts.utc_day), []).append(facts)

    clean_days: list[str] = []
    non_clean_days: list[tuple[str, tuple[str, ...]]] = []
    excluded: list[tuple[str, tuple[str, ...]]] = []
    duplicate_conflicts: list[str] = []

    for day in ordered_days:
        records = by_day.get(day, [])
        keys = {_signal_key(record) for record in records}
        if len(keys) > 1:
            duplicate_conflicts.append(day)
            non_clean_days.append((day, (REASON_DUPLICATE_DAY_CONFLICT,)))
            continue
        if window_start_day is None:
            excluded.append((day, (REASON_NO_DISCOVERY_START_BOUNDARY,)))
            continue
        if day < window_start_day:
            excluded.append((day, (REASON_BEFORE_WINDOW_START,)))
            continue
        if day in excluded_set:
            excluded.append((day, (REASON_EXCLUDED_BY_GOVERNANCE,)))
            continue
        verdict = evaluate_clean_day(records[0])
        if verdict.clean:
            clean_days.append(day)
        else:
            non_clean_days.append((day, verdict.reasons))

    count = len(clean_days)
    state = STATE_COMPLETE if count >= target_days else STATE_NOT_COMPLETE
    return DiscoveryCleanDayState(
        target_days=target_days,
        clean_day_count=count,
        clean_days=tuple(clean_days),
        non_clean_days=tuple(non_clean_days),
        excluded_days=tuple(excluded),
        duplicate_conflict_days=tuple(duplicate_conflicts),
        state=state,
        extension_allowed=False,
        reasons=(REASON_NO_AUTOMATIC_EXTENSION,),
    )


def day_facts_from_observation(
    observation: Any,
    *,
    manifest_sealed: bool,
    coverage_status: str,
    watermark_state: str,
) -> DayIntegrityFacts:
    """Project a governed ``DiscoveryObservation`` onto the predicate inputs.

    Duck-typed on purpose: the heartbeat / clock / data-integrity statuses live on
    the immutable observation record, while the seal, coverage-audit and
    watermark statuses come from the governed daily integrity evidence.

    Translation is explicit and fail-closed: only the exact vocabulary of the
    existing producers is accepted (``OBSERVATION_HEARTBEAT_CONTINUOUS`` /
    ``OBSERVATION_CLOCK_PASS``); any other value is passed through unchanged and
    therefore fails the predicate instead of being assumed clean.
    """
    heartbeat = getattr(observation, "heartbeat_status", None)
    clock = getattr(observation, "clock_status", None)
    return DayIntegrityFacts(
        utc_day=str(getattr(observation, "utc_day", "")),
        manifest_sealed=manifest_sealed is True,
        heartbeat_continuous=heartbeat == OBSERVATION_HEARTBEAT_CONTINUOUS,
        coverage_status=str(coverage_status),
        clock_status=PASS if clock == OBSERVATION_CLOCK_PASS else str(clock),
        watermark_state=str(watermark_state),
        worm_integrity=str(getattr(observation, "data_integrity_status", "")),
    )
