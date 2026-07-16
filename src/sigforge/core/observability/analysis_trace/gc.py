"""Hot→cold GC for Analysis Trace storage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.core.observability.analysis_trace.export import write_bundle
from sigforge.core.observability.analysis_trace.models import TierPolicy
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def _parse_ended_at(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def gc_hot_traces(
    store: AnalysisTraceStore,
    *,
    retention_days: int,
    dry_run: bool = False,
) -> list[str]:
    """Archive expired hot traces into cold bundles.

    For each hot trace whose ``ended_at`` is older than ``retention_days``:
    write ``traces/archive/<id>.bundle`` (spans + promote_to_cold artifacts),
    set ``storage_tier=cold`` + ``archive_path``, delete hot artifact files
    (including ``hot_only``). DB row and ``decision_summary`` are kept.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    candidates: list[str] = []

    for tr in store.list_traces(tier="hot", limit=10_000):
        if tr.ended_at is None:
            continue
        if _parse_ended_at(tr.ended_at) >= cutoff:
            continue
        candidates.append(tr.trace_id)

    if dry_run:
        return candidates

    gced: list[str] = []
    for trace_id in candidates:
        rel_archive = f"traces/archive/{trace_id}.bundle"
        abs_archive = store._root / rel_archive
        write_bundle(
            store,
            trace_id,
            abs_archive,
            include_policies={
                TierPolicy.PROMOTE_TO_COLD,
                TierPolicy.SUMMARIZE_ON_COLD,
            },
        )
        store.set_tier(trace_id, "cold", archive_path=rel_archive)
        # Drop all hot files; promote_to_cold live in the bundle, hot_only are gone.
        store.delete_hot_files(trace_id, keep_artifact_ids=set())
        gced.append(trace_id)
    return gced
