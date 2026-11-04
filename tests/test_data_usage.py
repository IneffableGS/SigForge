"""Data usage registry: the only basis for calling a historical window "unused" (two-stage
evaluation, owner-approved 2026-11-04, CHG-2026-11-015)."""
from __future__ import annotations

import json
from datetime import date

import pytest

from sigforge.layer7_evolution.research.data_usage import (
    FAMILIES,
    DataUsageError,
    holdout_conflicts,
    load_data_usage,
)


def _registry(tmp_path, entries):
    path = tmp_path / "usage.json"
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return path


def _e(**over):
    base = {"id": "U1", "family": "funding", "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
            "start": "2020-09-14", "end": "2026-08-20", "used_by": "basis carry", "evidence_ref": "README.md"}
    base.update(over)
    return base


def test_repo_registry_loads_and_every_evidence_ref_exists():
    entries = load_data_usage()
    assert {e["family"] for e in entries} <= set(FAMILIES)
    assert any(e["id"] == "RG-05" for e in entries)


def test_overlapping_family_symbols_and_dates_conflict(tmp_path):
    reg = _registry(tmp_path, [_e()])
    hits = holdout_conflicts("funding", ["BTCUSDT", "ADAUSDT"], date(2021, 1, 1), date(2021, 6, 30), path=reg)
    assert [h["id"] for h in hits] == ["U1"]


def test_disjoint_symbols_dates_or_family_do_not_conflict(tmp_path):
    reg = _registry(tmp_path, [_e()])
    assert holdout_conflicts("funding", ["ADAUSDT"], date(2021, 1, 1), date(2021, 6, 30), path=reg) == []
    assert holdout_conflicts("funding", ["BTCUSDT"], date(2026, 8, 21), date(2026, 9, 1), path=reg) == []
    assert holdout_conflicts("derivative_metrics", ["BTCUSDT"], date(2021, 1, 1), date(2021, 6, 30), path=reg) == []


def test_all_symbols_and_open_or_unknown_ranges_conflict(tmp_path):
    reg = _registry(tmp_path, [_e(id="ALL", symbols="all", start="2025-10-27", end="2026-10-24"),
                               _e(id="OPEN", family="derivative_metrics", symbols="all", start="2026-09-25", end=None),
                               _e(id="UNKNOWN", family="orderflow", symbols="all", start=None, end=None)])
    assert [h["id"] for h in holdout_conflicts("funding", ["XUSDT"], date(2026, 1, 1), date(2026, 2, 1), path=reg)] == ["ALL"]
    assert [h["id"] for h in holdout_conflicts("derivative_metrics", ["XUSDT"], date(2030, 1, 1), date(2030, 2, 1),
                                               path=reg)] == ["OPEN"]
    assert [h["id"] for h in holdout_conflicts("orderflow", ["XUSDT"], date(2019, 1, 1), date(2019, 2, 1),
                                               path=reg)] == ["UNKNOWN"]


@pytest.mark.parametrize("bad", [{"family": "astrology"}, {"evidence_ref": "no/such/file"}, {"start": "2026-01-01",
                                                                                              "end": "2025-01-01"}])
def test_invalid_entries_are_rejected(tmp_path, bad):
    with pytest.raises(DataUsageError):
        load_data_usage(_registry(tmp_path, [_e(**bad)]))
