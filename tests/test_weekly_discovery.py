"""Weekly automated discovery on the research universe (HG-UNIVERSE-DISCOVERY-1105 item 3, CHG-2026-11-023): a
library declared in advance, every screen a counted trial, at most one screen per entry per data quarter, a
candidate rule fixed before any run, and the data windows recorded as used before they are read."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone

import pytest

from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research.factor_screen import load_screen_spec


def _entry(**over):
    base = {"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price", "panel": "1w", "direction": "long",
            "rationale": "four-week cross-sectional momentum", "reference": {"literature": "liu-tsyvinski-wu-2022"}}
    base.update(over)
    return base


def _library(tmp_path, entries):
    path = tmp_path / "library.json"
    path.write_text(json.dumps({"library_id": "U100-FACTORS", "entries": entries}), encoding="utf-8")
    return path


def test_the_repo_factor_library_is_valid():
    library = wd.load_factor_library(wd.LIBRARY_PATH)
    assert library["entries"] and len(library["library_sha256"]) == 64


@pytest.mark.parametrize("bad", [{"factor": "made_up"}, {"family": "funding"}, {"panel": "4h"},
                                 {"direction": "both"}, {"rationale": " "},
                                 {"reference": {"literature": "no-such-paper"}},
                                 {"reference": {"record": "research/no/such/record.md"}}, {"reference": {}},
                                 {"id": "../MOM-28D-1W"}, {"id": "mom-28d"}])
def test_a_library_entry_must_name_a_known_factor_its_family_and_a_real_source(tmp_path, bad):
    with pytest.raises(ValueError):
        wd.load_factor_library(_library(tmp_path, [_entry(**bad)]))


def test_library_entry_ids_are_unique(tmp_path):
    with pytest.raises(ValueError):
        wd.load_factor_library(_library(tmp_path, [_entry(), _entry(direction="short")]))


def test_an_entry_is_screened_at_most_once_per_data_quarter(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    rows = [{"parameters": {"library_entry": "MOM-28D-1W", "quarter": "2026Q4"}},
            {"parameters": {"library_entry": "VOL-28D-1W", "quarter": "2026Q3"}}, {"parameters": {}}]
    ledger.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    entries = [_entry(), _entry(id="VOL-28D-1W", factor="vol_28d", direction="short")]
    assert wd.quarter_of(date(2026, 11, 5)) == "2026Q4" and wd.quarter_of(date(2026, 1, 1)) == "2026Q1"
    assert [e["id"] for e in wd.due_entries(entries, wd.screened_entries(ledger, "2026Q4"))] == ["VOL-28D-1W"]


def test_the_batch_spec_declares_each_window_by_data_family_and_loads_as_a_screen_spec(tmp_path):
    entries = [_entry(), _entry(id="FUND-7D-1W", factor="funding_7d", family="funding", direction="short",
                                reference={"literature": "schmeling-schrimpf-todorov-crypto-carry"})]
    now = datetime(2026, 11, 8, 2, tzinfo=timezone.utc)
    spec = wd.batch_spec(entries, now=now, library_sha256="a" * 64)
    assert spec["batch_id"] == "DISCOVERY-WEEKLY-20261108" and spec["quarter"] == "2026Q4"
    by_id = {c["library_entry"]: c for c in spec["candidates"]}
    assert by_id["MOM-28D-1W"]["period"] == ["2021-01-04T00:00:00+00:00", "2026-11-08T00:00:00+00:00"]
    assert by_id["FUND-7D-1W"]["period"][0] == "2025-11-04T00:00:00+00:00"  # 2025-10-27 + 8 days of inputs
    assert spec["cost_bps_round_trip"] == wd.COST_BPS_ROUND_TRIP
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    loaded = load_screen_spec(path)
    assert {c["source"] for c in loaded["candidates"]} == {"research_panel"}


@pytest.mark.parametrize("card,expected", [
    ({"status": "OK", "scaled_net_boot_lo_bps": 0.5, "deflated_sharpe_probability": 0.96}, True),
    ({"status": "OK", "scaled_net_boot_lo_bps": 0.0, "deflated_sharpe_probability": 0.99}, False),
    ({"status": "OK", "scaled_net_boot_lo_bps": 3.0, "deflated_sharpe_probability": 0.94}, False),
    ({"status": "OK", "scaled_net_boot_lo_bps": 3.0, "deflated_sharpe_probability": None}, False),
    ({"status": "INSUFFICIENT", "reason": "12 of 30 periods"}, False),
])
def test_the_candidate_rule_is_fixed_in_advance(card, expected):
    assert wd.passes(card) is expected


def _result(entry_id, passing):
    card = {"status": "OK", "scaled_net_boot_lo_bps": 1.0 if passing else -1.0, "deflated_sharpe_probability": 0.97,
            "first_ts": "2025-11-10T00:00:00+00:00", "last_ts": "2026-11-02T00:00:00+00:00"}
    return {"library_entry": entry_id, "factor": "ret_28d", "panel": "1w", "direction": "long", **card}


def test_passing_screens_become_pending_candidates_and_a_failed_rescreen_lapses_them():
    first = wd.merge_candidates({}, [_result("A", True), _result("B", False)], batch_id="B1",
                                generated_at="2026-11-08T02:00:00+00:00")
    assert list(first["candidates"]) == ["A"] and first["candidates"]["A"]["status"] == wd.STATUS_PENDING
    second = wd.merge_candidates(first, [_result("A", False)], batch_id="B2", generated_at="2027-01-03T02:00:00+00:00")
    assert second["candidates"]["A"]["status"] == wd.STATUS_LAPSED
    assert [s["batch_id"] for s in second["candidates"]["A"]["screens"]] == ["B1", "B2"]


def test_a_preregistered_candidate_keeps_its_status_whatever_a_rescreen_says():
    state = wd.merge_candidates({}, [_result("A", True)], batch_id="B1", generated_at="t1")
    state["candidates"]["A"]["status"] = wd.STATUS_PREREGISTERED
    after = wd.merge_candidates(state, [_result("A", False)], batch_id="B2", generated_at="t2")
    assert after["candidates"]["A"]["status"] == wd.STATUS_PREREGISTERED


def test_leg_liquidity_is_the_median_of_the_thinnest_leg_member_per_period():
    ts1, ts2 = "2026-10-05T00:00:00+00:00", "2026-10-12T00:00:00+00:00"
    syms = [f"S{i}" for i in range(10)]
    factors = {ts: {s: float(i) for i, s in enumerate(syms)} for ts in (ts1, ts2)}
    forwards = {ts: {s: 0.0 for s in syms} for ts in (ts1, ts2)}
    import math
    size = {ts1: {s: math.log(1e6 * (i + 1)) for i, s in enumerate(syms)},
            ts2: {s: math.log(2e6 * (i + 1)) for i, s in enumerate(syms)}}
    # quantile 0.3 of 10 symbols: S0-S2 and S7-S9 are in the legs; the thinnest is S0
    assert wd.leg_liquidity(factors, forwards, size) == pytest.approx(1.5e6)


def test_discovery_reads_a_window_only_when_the_registry_records_it_as_used():
    entries = [{"id": wd.USAGE_IDS["funding"], "family": "funding", "symbols": "all", "start": "2025-10-27",
                "end": None}]
    assert wd.usage_recorded(entries, "funding")
    assert not wd.usage_recorded(entries, "derivative_metrics")
    assert not wd.usage_recorded([{**entries[0], "end": "2026-12-31"}], "funding")
    assert not wd.usage_recorded([{**entries[0], "start": "2025-11-01"}], "funding")


def test_the_repo_registry_records_every_window_discovery_reads():
    from sigforge.layer7_evolution.research.data_usage import load_data_usage

    entries = load_data_usage()
    assert all(wd.usage_recorded(entries, family) for family in ("price", "funding", "derivative_metrics"))


def _script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "research" / "weekly_discovery.py"
    spec = importlib.util.spec_from_file_location("weekly_discovery_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _panels(tmp_path, *, built: datetime):
    from datetime import timedelta

    import numpy as np

    from sigforge.layer2_factor.store import FactorPanelStore

    rng = np.random.default_rng(2)
    root = tmp_path / "research" / "universe100"
    root.mkdir(parents=True)
    factor_rows, forward_rows = [], []
    start = datetime(2025, 12, 1, tzinfo=timezone.utc)
    for k in range(45):
        ts = (start + timedelta(days=7 * k)).isoformat()
        for i in range(12):
            sym, mom = f"S{i}USDT", float(rng.normal())
            for fid, value in (("ret_28d", mom), ("ret_1d", float(rng.normal())), ("vol_28d", float(rng.normal())),
                               ("size_qv90", 15.0 + i)):
                factor_rows.append((ts, "binance", sym, fid, value, "slow"))
            forward_rows.append((ts, "binance", sym, "1w", 0.03 * mom + float(rng.normal(0, 0.002))))
    FactorPanelStore(root / "factor_panel_u100_1w.db").upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
    library = wd.load_factor_library()
    (root / "panels_status.json").write_text(json.dumps(
        {"finished_utc": built.isoformat(), "library_sha256": library["library_sha256"], "panels": {"1w": {}}}),
        encoding="utf-8")


def test_a_weekly_run_screens_the_due_entries_once_and_lists_a_passing_one_as_a_candidate(tmp_path):
    _panels(tmp_path, built=datetime.now(timezone.utc))
    script = _script()
    assert script.main(["--data-dir", str(tmp_path)]) == 0
    discovery = tmp_path / "research" / "discovery"
    status = json.loads((discovery / "weekly_status.json").read_text(encoding="utf-8"))
    entries = len(wd.load_factor_library()["entries"])
    assert status["outcome"] == "SCREENED" and status["screened"] == entries
    assert status["new_candidates"] == ["MOM-28D-1W"] and status["ledger"]["tests_conducted"] == entries
    candidates = json.loads((discovery / "candidates.json").read_text(encoding="utf-8"))["candidates"]
    assert candidates["MOM-28D-1W"]["status"] == wd.STATUS_PENDING
    spec = json.loads((discovery / "auto" / f"{status['batch_id']}.json").read_text(encoding="utf-8"))
    assert {c["library_entry"] for c in spec["candidates"]} == {e["id"] for e in wd.load_factor_library()["entries"]}

    assert script.main(["--data-dir", str(tmp_path)]) == 0  # same quarter: nothing due, no trial spent
    again = json.loads((discovery / "weekly_status.json").read_text(encoding="utf-8"))
    assert again["outcome"] == "NOTHING_DUE" and again["ledger"]["tests_conducted"] == entries


def test_a_weekly_run_refuses_stale_panels_without_spending_a_trial(tmp_path):
    from datetime import timedelta

    _panels(tmp_path, built=datetime.now(timezone.utc) - timedelta(days=3))
    assert _script().main(["--data-dir", str(tmp_path)]) == 2
    status = json.loads((tmp_path / "research" / "discovery" / "weekly_status.json").read_text(encoding="utf-8"))
    assert status["outcome"] == "REFUSED" and status["ledger"]["tests_conducted"] == 0


def test_a_weekly_run_refuses_while_the_panels_are_being_rebuilt(tmp_path):
    _panels(tmp_path, built=datetime.now(timezone.utc))
    (tmp_path / "research" / "universe100" / "panels_status.json").unlink()  # build_research_panels.begin_build
    assert _script().main(["--data-dir", str(tmp_path)]) == 2
    status = json.loads((tmp_path / "research" / "discovery" / "weekly_status.json").read_text(encoding="utf-8"))
    assert status["outcome"] == "REFUSED" and "not built" in status["reason"]
    assert status["ledger"]["tests_conducted"] == 0


def test_a_crashing_screen_run_is_reported_as_failed_not_left_at_last_weeks_status(tmp_path, monkeypatch):
    _panels(tmp_path, built=datetime.now(timezone.utc))
    script = _script()

    class Crashing:
        @staticmethod
        def main(argv):
            raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(script, "_runner", lambda: Crashing)
    assert script.main(["--data-dir", str(tmp_path)]) == 1
    status = json.loads((tmp_path / "research" / "discovery" / "weekly_status.json").read_text(encoding="utf-8"))
    assert status["outcome"] == "FAILED" and "database is locked" in status["reason"]
