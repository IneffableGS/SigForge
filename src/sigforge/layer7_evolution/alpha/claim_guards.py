"""Phase 12 claim correctness guards (EP1 / ADR-0514).

Pure, deterministic, read-only helpers:
- selection-before-cutoff: hypothesis creation/approval (canonical lifecycle
  creation event, events[0].timestamp) must be <= data_cutoff (research freeze
  integrity);
- per-cycle measurement-window independence: runs in different cycles must
  measure disjoint underlying panel windows (no re-run inflation), using the
  factor measurement semantics ``list_timestamps(limit=window_days)``.

No IO, no Ledger / Registry / Evidence writes; all inputs are passed in.
"""

from __future__ import annotations

from collections.abc import Sequence


def selection_timestamp(lifecycle_events: Sequence[dict]) -> str | None:
    """Canonical selection timestamp = creation event (events[0].timestamp)."""
    if not lifecycle_events:
        return None
    return lifecycle_events[0].get("timestamp")


def selection_before_cutoff(
    lifecycle_events: Sequence[dict],
    data_cutoff: str,
) -> tuple[bool, str]:
    """True when selection happened at or before data_cutoff (research freeze).

    Returns (ok, reason): reason is "" on pass, "selection_after_cutoff" when
    selection is later than the cutoff, or "missing_selection_provenance" when
    no creation event exists.
    """
    timestamp = selection_timestamp(lifecycle_events)
    if timestamp is None:
        return False, "missing_selection_provenance"
    if str(timestamp)[:10] > str(data_cutoff)[:10]:
        return False, "selection_after_cutoff"
    return True, ""


def derive_measurement_window(
    panel_ts: Sequence[str],
    run_ts: str,
    window_days: int,
) -> frozenset[str]:
    """The measurement window a factor run covers: the last ``window_days``
    distinct panel timestamps <= run_ts (matches ``list_timestamps``
    DESC-limit semantics). Distinct timestamp set, not a continuous range."""
    eligible = [ts for ts in panel_ts if ts <= run_ts]
    return frozenset(eligible[-window_days:])


def cross_cycle_windows_independent(
    windows_by_cycle: Sequence[Sequence[frozenset[str]]],
) -> bool:
    """True when every pair of DIFFERENT cycles has disjoint windows.

    Same-cycle runs (multiple windows in one cycle) are unioned and do not
    participate in cross-cycle overlap; duplicate-run handling stays with the
    existing ``duplicate_runs_in_window`` guard.
    """
    windows = [
        frozenset().union(*cycle) for cycle in windows_by_cycle if cycle
    ]
    for i in range(len(windows)):
        for j in range(i + 1, len(windows)):
            if windows[i] & windows[j]:
                return False
    return True
