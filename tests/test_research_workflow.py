"""Research main line: stage counts from the stage's own files; an unreadable count is None, never a guess."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sigforge.application import research_workflow as rw

NOW = datetime(2026, 11, 11, tzinfo=timezone.utc)


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


def _stages(body):
    return {s["id"]: s["counts"] for s in body["stages"]}


def test_an_empty_data_dir_still_reports_all_six_stages(tmp_path):
    body = rw.research_workflow(tmp_path, now=NOW)
    stages = _stages(body)
    assert list(stages) == list(rw.STAGES)
    assert stages["hypothesis"]["factor_entries"] == 10 and stages["hypothesis"]["strategy_specs"] >= 9
    assert stages["hypothesis"]["pending_proposals"] == 0
    assert stages["factor"] == {"panel_factors": 11, "expression_factors": 0, "weekly_timestamps": None,
                                "daily_timestamps": None, "panels_built_at": None}
    assert stages["evaluation"] == {"trials_total": 0, "quarter": "2026Q4", "screened_this_quarter": 0,
                                    "library_entries": 10, "passed": 0, "pending_candidates": 0}
    assert stages["validation"]["evidence_files"] == 0 and stages["validation"]["units_waiting"] is None
    assert isinstance(stages["validation"]["confirmatory_tests"], int)
    assert body["queue"] == {"pending_candidates": [], "pending_proposals": [], "units_due": [], "due_within_days": 30}
    assert [n["id"] for n in body["not_implemented"]] == [  # proposing a factor is built (HG-FACTOR-PROPOSAL-1111)
        "model_training_ui", "strategy_backtest_ui", "unified_backtest_engine"]
    assert body["exits"]["certification"]["certified_candidates"] == 0
    assert all("tier" not in s for s in body["exits"]["incubation"]["in_scope"])


def test_pending_factor_proposals_wait_for_the_owner_and_an_unreadable_store_is_unknown(tmp_path):
    store = tmp_path / "research" / "discovery" / "factor_proposals.json"
    _write(store, {"proposals": [
        {"proposal_id": "FP-20261116-01", "status": "DECLINED", "entry": {"id": "A-1W"}},
        {"proposal_id": "FP-20261116-02", "status": "PROPOSED", "entry": {"id": "OICHG-28D-1W"},
         "submitted_by": "research session", "submitted_at": "2026-11-16T09:30:00+00:00"}]})
    body = rw.research_workflow(tmp_path, now=NOW)
    assert body["queue"]["pending_proposals"] == [{"proposal_id": "FP-20261116-02", "entry_id": "OICHG-28D-1W",
                                                    "submitted_by": "research session",
                                                    "submitted_at": "2026-11-16T09:30:00+00:00"}]
    assert _stages(body)["hypothesis"]["pending_proposals"] == 1
    store.write_text("{not json", encoding="utf-8")
    broken = rw.research_workflow(tmp_path, now=NOW)
    assert broken["queue"]["pending_proposals"] is None and _stages(broken)["hypothesis"]["pending_proposals"] is None


def test_hypotheses_name_what_quantifies_them(tmp_path):
    _write(tmp_path / "research" / "single_evaluations" / "status.json", {
        "finished_utc": "2026-11-11T02:40:03+00:00",
        "units": [{"unit_id": "H-FUND-4H", "state": "WAITING", "progress": 94, "required": 360,
                   "projected_completion": "2026-12-27"},
                  {"unit_id": "H-LOWVOL-1W", "state": "WAITING", "progress": 2, "required": 90,
                   "projected_completion": "2026-11-30"},
                  {"unit_id": "H-TAKER-4H", "state": "WITHDRAWN"}]})
    body = rw.research_workflow(tmp_path, now=NOW)
    by_id = {h["id"]: h for h in body["hypotheses"]}
    assert by_id["LOWVOL-28D-1W"]["quantified_as"] == {"type": "factor_entry", "id": "LOWVOL-28D-1W"}
    assert by_id["LOWVOL-28D-1W"]["literature"] == ["frazzini-pedersen-2014"] and by_id["LOWVOL-28D-1W"]["verdict"] is None
    assert by_id["REV-7D-1W"]["literature"] == [] and by_id["REV-7D-1W"]["record"].endswith("batch-b2.json")
    strategy = by_id["S4-NEWPERP-FADE"]
    assert strategy["kind"] == "strategy" and strategy["quantified_as"] == {"type": "strategy", "id": "S4-NEWPERP-FADE"}
    assert strategy["stage"] == "IN_SCOPE"  # the signed scope names it; no evidence file in this data dir
    assert by_id["H-FUND-4H"]["kind"] == "unit" and by_id["H-FUND-4H"]["stage"] == "WAITING"
    stages = _stages(body)
    assert (stages["validation"]["units_waiting"], stages["validation"]["units_withdrawn"]) == (2, 1)
    assert body["queue"]["units_due"] == [{"unit_id": "H-LOWVOL-1W", "projected_completion": "2026-11-30"}]
    assert body["units_checked_utc"] == "2026-11-11T02:40:03+00:00"


def test_the_volatility_gap_follows_the_evaluation_file(tmp_path):
    path = tmp_path / "research" / "vol_model_eval_20261026.json"
    _write(path, {"generated_at": "2026-10-25T17:31:47+00:00", "kind": "research evaluation, not wired into sizing",
                  "summary": {"symbols": 20}})
    body = rw.research_workflow(tmp_path, now=NOW)
    assert body["not_implemented"][-1] == {"id": "volatility_sizing",
                                           "current_practice": "research evaluation, not wired into sizing"}
    assert _stages(body)["model"]["volatility_models"] == 1
    _write(path, {"generated_at": "2026-12-01T00:00:00+00:00", "kind": "paper, sizing input", "summary": {}})
    assert "volatility_sizing" not in [n["id"] for n in rw.research_workflow(tmp_path, now=NOW)["not_implemented"]]


def test_screened_and_pending_counts_come_from_the_ledger_and_candidates(tmp_path):
    ledger = tmp_path / "research" / "discovery" / "exploration_ledger.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text("\n".join(json.dumps({
        "unit_id": "DISCOVERY-WEEKLY-20261108", "utc_day": "2026-11-08", "tests_conducted": 1,
        "parameters": {"quarter": q, "library_entry": e}}) for q, e in (
            ("2026Q4", "MOM-28D-1W"), ("2026Q4", "LOWVOL-28D-1W"), ("2026Q3", "REV-7D-1W"), ("2026Q4", "NOT-IN-LIBRARY")))
        + "\n", encoding="utf-8")
    _write(tmp_path / "research" / "discovery" / "candidates.json",
           {"candidates": {"MOM-28D-1W": {"status": "PENDING_PREREGISTRATION"}}})
    body = rw.research_workflow(tmp_path, now=NOW)
    evaluation = _stages(body)["evaluation"]
    assert (evaluation["trials_total"], evaluation["screened_this_quarter"], evaluation["pending_candidates"]) == (4, 2, 1)
    assert body["queue"]["pending_candidates"] == ["MOM-28D-1W"]
