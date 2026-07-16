"""State-frozen Analysis Trace replay (zero network / LLM calls)."""

from __future__ import annotations

from typing import Any

from sigforge.core.observability.analysis_trace.export import (
    _artifact_rows,
    _row_to_artifact,
    hydrate_bundle,
    read_artifact_bytes,
)
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def replay_trace(store: AnalysisTraceStore, trace_id: str) -> list[dict[str, Any]]:
    """Replay spans ordered by ``(started_at, span_id)`` with frozen artifacts.

    Each item is ``{span, artifacts?: [...], artifact_missing?: bool}``.
    Missing ``hot_only`` artifacts after GC set ``artifact_missing`` without
    failing the whole replay.
    """
    tr = store.get_trace(trace_id)
    if tr is None:
        raise KeyError(f"trace not found: {trace_id}")

    if tr.storage_tier == "cold":
        hydrate_bundle(store, trace_id)

    meta_by_id = {
        row["artifact_id"]: _row_to_artifact(row)
        for row in _artifact_rows(store, trace_id)
    }

    events: list[dict[str, Any]] = []
    for span in store.list_spans(trace_id):
        item: dict[str, Any] = {"span": span.model_dump(mode="json")}
        loaded: list[dict[str, Any]] = []
        missing = False
        for artifact_id in span.artifact_refs:
            art = meta_by_id.get(artifact_id)
            data = read_artifact_bytes(
                store,
                artifact_id,
                archive_path=tr.archive_path,
            )
            if data is None:
                missing = True
                continue
            entry: dict[str, Any] = {
                "artifact_id": artifact_id,
                "data": data,
            }
            if art is not None:
                entry.update(
                    {
                        "media_type": art.media_type,
                        "sha256": art.sha256,
                        "size": art.size,
                        "tier_policy": str(art.tier_policy),
                        "truncated": art.truncated,
                    }
                )
            loaded.append(entry)
        if loaded:
            item["artifacts"] = loaded
        if missing:
            item["artifact_missing"] = True
        events.append(item)
    return events
