"""Write-once recording of preregistered single evaluations (07 DP-1 / DP-3).

Each preregistered unit (H-XREV-4H, H-NEWINFO family, H-HLPOS-24H) promises one
evaluation, at the first time its minimum sample is reached. The frozen evaluate
scripts only print a verdict, so nothing stopped a second look with more data. This
module keeps the first non-``EVIDENCE MISSING`` verdict of each unit in
``<out_dir>/<unit_id>.json`` and never overwrites it; while a unit waits it reports
its progress and, from the recent rate, a projected completion date. A unit whose
lock no longer matches its files is reported ``INVALID`` and not evaluated.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

STATE_WAITING = "WAITING"
STATE_FINAL = "FINAL"
STATE_INVALID = "INVALID"
STATE_WITHDRAWN = "WITHDRAWN"
RATE_WINDOW = timedelta(days=7)
# Not a verdict: before the first look (EVIDENCE MISSING) or after an interim look of a
# group-sequential unit that did not stop (CONTINUE, 2026-11-04 unit amendment).
_NOT_FINAL = ("EVIDENCE MISSING", "CONTINUE")


def lock_mismatches(lock_path: str | Path, *, root: str | Path) -> list[str]:
    """Files of a preregistration lock whose LF-normalized sha256 differs (or that are missing).

    A missing lock is itself a mismatch (its units are marked INVALID), never an exception that
    would stop the other units' evaluations.
    """
    if not Path(lock_path).is_file():
        return [f"{Path(lock_path).name} (lock missing)"]
    lock = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    bad = []
    for rel, digest in lock.get("files", {}).items():
        path = Path(root) / rel
        if not path.is_file() or hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest:
            bad.append(rel)
    return bad


def _progress(result: Mapping[str, Any]) -> tuple[int | None, int | None]:
    progress = result.get("n_periods", result.get("n_trades"))
    required = result.get("next_look", result.get("min_periods", result.get("min_decisions")))
    return progress, required


def withdrawn_rows(unit_ids: Iterable[str], *, amendment: str) -> list[dict[str, Any]]:
    """Status rows for units withdrawn before any evaluation; nothing is ever written for them."""
    return [{"unit_id": uid, "state": STATE_WITHDRAWN, "amendment": amendment} for uid in unit_ids]


def record_outcomes(
    results: Iterable[Mapping[str, Any]], out_dir: str | Path, *, now: datetime, invalid_reason: str | None = None,
) -> list[dict[str, Any]]:
    """Persist the first verdict of each unit; return one status row per unit."""
    out = Path(out_dir)
    rows = []
    for result in results:
        unit = str(result["unit_id"])
        path = out / f"{unit}.json"
        if path.is_file():
            saved = json.loads(path.read_text(encoding="utf-8"))
            rows.append({"unit_id": unit, "state": STATE_FINAL, "verdict": saved["verdict"],
                         "evaluated_at": saved["evaluated_at"]})
            continue
        if invalid_reason is not None:
            rows.append({"unit_id": unit, "state": STATE_INVALID, "reason": invalid_reason})
            continue
        progress, required = _progress(result)
        if result.get("verdict") in _NOT_FINAL:
            rows.append({"unit_id": unit, "state": STATE_WAITING, "progress": progress, "required": required})
            continue
        out.mkdir(parents=True, exist_ok=True)
        body = json.dumps(dict(result), sort_keys=True)
        path.write_text(json.dumps({"unit_id": unit, "verdict": result["verdict"], "evaluated_at": now.isoformat(),
                                    "result": dict(result),
                                    "result_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()},
                                   indent=2, sort_keys=True), encoding="utf-8")
        rows.append({"unit_id": unit, "state": STATE_FINAL, "verdict": result["verdict"],
                     "evaluated_at": now.isoformat()})
    return rows


def projected_completion(
    history: Sequence[Mapping[str, Any]], unit_id: str, *, required: int, now: datetime,
) -> str | None:
    """Date the unit reaches ``required`` at its progress rate over the last week (None without a rate)."""
    own = sorted((datetime.fromisoformat(r["at"]), int(r["progress"])) for r in history
                 if r.get("unit_id") == unit_id and r.get("progress") is not None
                 and datetime.fromisoformat(r["at"]) >= now - RATE_WINDOW)
    if len(own) < 2 or own[-1][0] <= own[0][0]:
        return None
    rate = (own[-1][1] - own[0][1]) / ((own[-1][0] - own[0][0]).total_seconds() / 86400)
    if rate <= 0:
        return None
    return (own[-1][0] + timedelta(days=(required - own[-1][1]) / rate)).date().isoformat()
