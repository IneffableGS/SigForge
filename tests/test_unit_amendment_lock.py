"""The 2026-11-04 unit amendment lock matches its files (CHG-2026-11-011)."""
from __future__ import annotations

import json
from pathlib import Path

from sigforge.application.single_evaluation import lock_mismatches
from sigforge.layer7_evolution.research.amended_units import AMENDED_UNITS, AMENDMENT_ID, WITHDRAWN_UNITS

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs/audits/2026-11-04-unit-amendment-lock.json"


def test_amendment_lock_matches():
    assert lock_mismatches(LOCK, root=ROOT) == []


def test_lock_declares_the_same_units_as_the_code():
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    assert lock["amendment"] == AMENDMENT_ID
    assert sorted(lock["units"]) == sorted(AMENDED_UNITS)
    assert sorted(lock["withdrawn"]) == sorted(WITHDRAWN_UNITS)
    for uid, unit in AMENDED_UNITS.items():
        assert tuple(lock["units"][uid].get("looks_periods") or lock["units"][uid]["looks_days"]) == unit.looks
