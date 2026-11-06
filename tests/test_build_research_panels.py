"""Research panel rebuilds never leave a half-written panel behind a valid completion record
(HG-UNIVERSE-DISCOVERY-1105, CHG-2026-11-023): the daily refresh may overlap the weekly discovery and the
daily evaluation of discovered units."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("build_research_panels_script",
                                                  ROOT / "scripts" / "research" / "build_research_panels.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rows(path: Path) -> list[tuple]:
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT ts, symbol, factor_id, value FROM factor_values ORDER BY symbol").fetchall()


FACTORS = {"ret_28d": {"2026-11-02T00:00:00+00:00": {"AUSDT": 1.0, "BUSDT": 2.0}}}
FORWARDS = {"2026-11-02T00:00:00+00:00": {"AUSDT": 0.01, "BUSDT": -0.01}}


def test_a_rebuild_withdraws_the_completion_record_before_writing(tmp_path):
    status = tmp_path / "panels_status.json"
    status.write_text(json.dumps({"finished_utc": "2026-11-05T01:00:00+00:00"}), encoding="utf-8")
    _script().begin_build(tmp_path)
    assert not status.exists()  # weekly discovery refuses "research panels not built" until the rebuild ends


def test_a_panel_is_replaced_whole(tmp_path):
    script = _script()
    path = tmp_path / "factor_panel_u100_1w.db"
    script.write_panel(path, {"ret_28d": {"2026-10-26T00:00:00+00:00": {"OLDUSDT": 9.0}}}, FORWARDS, horizon="1w")
    counts = script.write_panel(path, FACTORS, FORWARDS, horizon="1w")
    assert [r[1] for r in _rows(path)] == ["AUSDT", "BUSDT"] and counts["ret_28d"]["rows"] == 2
    assert not path.with_name(path.name + ".tmp").exists()


def test_a_failed_rebuild_leaves_the_previous_panel_intact(tmp_path, monkeypatch):
    script = _script()
    path = tmp_path / "factor_panel_u100_1w.db"
    script.write_panel(path, FACTORS, FORWARDS, horizon="1w")
    before = _rows(path)

    def broken(self, *, factor_rows, forward_rows):
        raise OSError("disk full")

    monkeypatch.setattr(script.FactorPanelStore, "upsert_many", broken)
    with pytest.raises(OSError):
        script.write_panel(path, {"ret_28d": {"2026-11-09T00:00:00+00:00": {"CUSDT": 3.0}}}, FORWARDS, horizon="1w")
    assert _rows(path) == before
