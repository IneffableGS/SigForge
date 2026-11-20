"""Immutable run storage for Research Target Council evaluations."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.research_records import RecordError, RecordStore

TARGET_SELECTION_STORE = RecordStore(
    Path("research") / "target_selections" / "runs.json",
    "runs",
    "selection_id",
    "CD",
)


def read_store(data_dir: Path | str) -> dict[str, Any]:
    return TARGET_SELECTION_STORE.read(data_dir)


def list_runs(data_dir: Path | str, *, limit: int = 30) -> list[dict[str, Any]]:
    try:
        store = TARGET_SELECTION_STORE.read(data_dir)
    except RecordError:
        return []
    runs = list(store.get("runs") or [])
    runs.sort(key=lambda r: (str(r.get("created_at_utc") or ""), str(r.get("selection_id") or "")), reverse=True)
    return runs[: max(1, int(limit))]


def get_run(data_dir: Path | str, selection_id: str) -> dict[str, Any]:
    store = TARGET_SELECTION_STORE.read(data_dir)
    return TARGET_SELECTION_STORE.find(store, selection_id)


def append_run(data_dir: Path | str, run_payload: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    with TARGET_SELECTION_STORE.lock:
        store = TARGET_SELECTION_STORE.read(data_dir)
        selection_id = str(run_payload.get("selection_id") or "") or TARGET_SELECTION_STORE.next_id(store, ts)
        saved = {**run_payload, "selection_id": selection_id}
        store["runs"].append(saved)
        TARGET_SELECTION_STORE.write(data_dir, store, ts)
    return saved
