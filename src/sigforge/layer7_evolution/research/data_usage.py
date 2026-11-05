"""Data usage registry (``docs/registries/data_usage.json``; CHG-2026-11-015).

Two-stage evaluation may test a hypothesis once on a historical window only if this
project never looked at that window of the hypothesis' **signal** data family for those
symbols. The registry lists every known use, each with an evidence path; it is the only
basis for calling a window unused. Fail-closed rules:

- an entry with ``symbols == "all"`` overlaps every symbol;
- ``end: null`` means the use is ongoing (overlaps everything after ``start``);
- ``start: null`` means the range is unknown and overlaps every window of that family.

Returns are computed from prices, which every study uses; the check is on the data the
signal is built from (recorded with each preregistration).
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

DATA_USAGE_PATH = Path("docs/registries/data_usage.json")
FAMILIES = ("price", "funding", "derivative_metrics", "orderflow", "liquidations", "hyperliquid_positioning",
            "announcements")  # announcements: exchange listing / launch notices (S4 event study, CHG-2026-11-035)
_ROOT = Path(__file__).resolve().parents[4]


class DataUsageError(ValueError):
    """The data usage registry is inconsistent."""


def _day(value: Any) -> date | None:
    return None if value in (None, "") else date.fromisoformat(str(value)[:10])


def load_data_usage(path: Path | str = DATA_USAGE_PATH, *, root: Path | str = _ROOT) -> list[dict[str, Any]]:
    root = Path(root)
    full = Path(path) if Path(path).is_absolute() else root / path
    try:
        entries = json.loads(full.read_text(encoding="utf-8"))["entries"]
    except (OSError, ValueError, KeyError) as exc:
        raise DataUsageError(f"data usage registry unreadable: {full}: {exc}") from exc
    seen = set()
    for e in entries:
        if e.get("family") not in FAMILIES:
            raise DataUsageError(f"{e.get('id')}: unknown family {e.get('family')!r}")
        if not e.get("id") or e["id"] in seen:
            raise DataUsageError(f"missing or duplicate id {e.get('id')!r}")
        seen.add(e["id"])
        if not (e.get("symbols") == "all" or (isinstance(e.get("symbols"), list) and e["symbols"])):
            raise DataUsageError(f"{e['id']}: symbols must be 'all' or a non-empty list")
        start, end = _day(e.get("start")), _day(e.get("end"))
        if start and end and end < start:
            raise DataUsageError(f"{e['id']}: end before start")
        if not e.get("evidence_ref") or not (root / e["evidence_ref"]).exists():
            raise DataUsageError(f"{e['id']}: evidence_ref missing: {e.get('evidence_ref')!r}")
    return entries


def holdout_conflicts(family: str, symbols: Iterable[str], start: date, end: date, *,
                      path: Path | str = DATA_USAGE_PATH, root: Path | str = _ROOT) -> list[dict[str, Any]]:
    """Recorded uses that overlap the proposed holdout (same family, shared symbols, overlapping days)."""
    if family not in FAMILIES:
        raise DataUsageError(f"unknown family {family!r}")
    wanted = set(symbols)
    hits = []
    for e in load_data_usage(path, root=root):
        if e["family"] != family:
            continue
        if e["symbols"] != "all" and not wanted & set(e["symbols"]):
            continue
        used_start, used_end = _day(e.get("start")), _day(e.get("end"))
        if used_start is None:  # unknown range: never treat as unused
            hits.append(e)
            continue
        if used_start <= end and (used_end is None or start <= used_end):
            hits.append(e)
    return hits
