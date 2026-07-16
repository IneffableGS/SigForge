"""Export Analysis Trace packages and hydrate cold bundles."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from sigforge.core.observability.analysis_trace.models import ArtifactRecord, TierPolicy
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


class ColdBundleIncompleteError(RuntimeError):
    """Raised when required cold-pack artifacts are missing from a zip bundle."""

    def __init__(self, trace_id: str, missing_artifact_ids: list[str]) -> None:
        self.trace_id = trace_id
        self.missing_artifact_ids = missing_artifact_ids
        missing = ", ".join(missing_artifact_ids)
        super().__init__(
            f"cold bundle incomplete for {trace_id}: missing artifacts [{missing}]"
        )


def _artifact_rows(store: AnalysisTraceStore, trace_id: str) -> list[Any]:
    with store._connect() as conn:
        return list(
            conn.execute(
                "SELECT * FROM artifacts WHERE trace_id = ?",
                (trace_id,),
            ).fetchall()
        )


def _row_to_artifact(row: Any) -> ArtifactRecord:
    return ArtifactRecord(
        artifact_id=row["artifact_id"],
        trace_id=row["trace_id"],
        media_type=row["media_type"],
        sha256=row["sha256"],
        size=row["size"],
        rel_path=row["rel_path"],
        tier_policy=row["tier_policy"],
        truncated=bool(row["truncated"]),
    )


def _archive_abs(store: AnalysisTraceStore, archive_path: str) -> Path:
    path = Path(archive_path)
    if path.is_absolute():
        return path
    return store._root / path


def _hot_artifact_path(store: AnalysisTraceStore, rel_path: str) -> Path:
    return store._root / rel_path


def required_cold_artifact_ids(
    store: AnalysisTraceStore,
    trace_id: str,
    *,
    include_policies: set[TierPolicy],
) -> list[str]:
    """Artifact ids that must appear in a cold bundle for the given policies."""
    required: list[str] = []
    for row in _artifact_rows(store, trace_id):
        art = _row_to_artifact(row)
        if art.tier_policy in include_policies:
            required.append(art.artifact_id)
    return required


def verify_cold_bundle(
    store: AnalysisTraceStore,
    trace_id: str,
    bundle_path: Path,
    *,
    include_policies: set[TierPolicy],
) -> None:
    """Ensure every required cold-pack artifact is present in the zip."""
    required = required_cold_artifact_ids(
        store, trace_id, include_policies=include_policies
    )
    with zipfile.ZipFile(bundle_path) as zf:
        names = set(zf.namelist())
    missing = [
        artifact_id
        for artifact_id in required
        if f"artifacts/{artifact_id}" not in names
    ]
    if missing:
        raise ColdBundleIncompleteError(trace_id, missing)


def read_artifact_bytes(
    store: AnalysisTraceStore,
    artifact_id: str,
    *,
    archive_path: str | None = None,
) -> bytes | None:
    """Read artifact bytes from hot fs or cold zip. Returns None if missing."""
    with store._connect() as conn:
        row = conn.execute(
            "SELECT rel_path FROM artifacts WHERE artifact_id = ?",
            (artifact_id,),
        ).fetchone()
    if row is None:
        return None

    hot = _hot_artifact_path(store, row["rel_path"])
    if hot.is_file():
        return hot.read_bytes()

    if not archive_path:
        return None

    archive = _archive_abs(store, archive_path)
    if not archive.is_file():
        return None

    member = f"artifacts/{artifact_id}"
    with zipfile.ZipFile(archive) as zf:
        if member not in zf.namelist():
            return None
        with zf.open(member) as fp:
            return fp.read()


def hydrate_bundle(store: AnalysisTraceStore, trace_id: str) -> Path | None:
    """Locate cold archive for a trace. Prefer zip reads; no permanent restore.

    Returns absolute archive path when available, else None.
    """
    tr = store.get_trace(trace_id)
    if tr is None:
        raise KeyError(f"trace not found: {trace_id}")
    if tr.storage_tier != "cold" or not tr.archive_path:
        return None
    archive = _archive_abs(store, tr.archive_path)
    if not archive.is_file():
        raise FileNotFoundError(f"cold bundle missing: {archive}")
    return archive


def export_trace(store: AnalysisTraceStore, trace_id: str, dest: Path) -> Path:
    """Write a self-contained research package under ``dest``."""
    tr = store.get_trace(trace_id)
    if tr is None:
        raise KeyError(f"trace not found: {trace_id}")

    if tr.storage_tier == "cold":
        hydrate_bundle(store, trace_id)

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    artifacts_dir = dest / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "trace_id": tr.trace_id,
        "symbol": tr.symbol,
        "profile": tr.profile,
        "started_at": tr.started_at,
        "ended_at": tr.ended_at,
        "status": tr.status,
        "config_fingerprint": tr.config_fingerprint,
        "decision_summary": tr.decision_summary,
        "storage_tier": tr.storage_tier,
        "archive_path": tr.archive_path,
    }
    (dest / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    spans = store.list_spans(trace_id)
    with (dest / "spans.jsonl").open("w", encoding="utf-8") as fp:
        for span in spans:
            fp.write(json.dumps(span.model_dump(mode="json"), ensure_ascii=False))
            fp.write("\n")

    for row in _artifact_rows(store, trace_id):
        art = _row_to_artifact(row)
        data = read_artifact_bytes(
            store,
            art.artifact_id,
            archive_path=tr.archive_path,
        )
        if data is None:
            continue
        (artifacts_dir / art.artifact_id).write_bytes(data)

    return dest


def write_bundle(
    store: AnalysisTraceStore,
    trace_id: str,
    bundle_path: Path,
    *,
    include_policies: set[TierPolicy] | None = None,
) -> Path:
    """Write a cold zip bundle (manifest + spans + selected artifacts)."""
    tr = store.get_trace(trace_id)
    if tr is None:
        raise KeyError(f"trace not found: {trace_id}")

    policies = include_policies or {
        TierPolicy.PROMOTE_TO_COLD,
        TierPolicy.SUMMARIZE_ON_COLD,
    }

    bundle_path = Path(bundle_path)
    bundle_path.parent.mkdir(parents=True, exist_ok=True)

    manifest = {
        "trace_id": tr.trace_id,
        "symbol": tr.symbol,
        "profile": tr.profile,
        "started_at": tr.started_at,
        "ended_at": tr.ended_at,
        "status": tr.status,
        "config_fingerprint": tr.config_fingerprint,
        "decision_summary": tr.decision_summary,
        "storage_tier": "cold",
    }

    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2),
        )
        span_lines: list[str] = []
        for span in store.list_spans(trace_id):
            span_lines.append(
                json.dumps(span.model_dump(mode="json"), ensure_ascii=False)
            )
        zf.writestr("spans.jsonl", "\n".join(span_lines) + ("\n" if span_lines else ""))

        for row in _artifact_rows(store, trace_id):
            art = _row_to_artifact(row)
            if art.tier_policy not in policies:
                continue
            hot = _hot_artifact_path(store, art.rel_path)
            if not hot.is_file():
                continue
            zf.write(hot, arcname=f"artifacts/{art.artifact_id}")

    return bundle_path
