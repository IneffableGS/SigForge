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
    assert stages["hypothesis"]["factor_entries"] == 16 and stages["hypothesis"]["strategy_specs"] >= 9
    assert stages["hypothesis"]["pending_proposals"] == 0 and stages["hypothesis"]["recorded"] == 0
    assert stages["factor"] == {"panel_factors": 11, "expression_factors": 6, "weekly_timestamps": None,
                                "daily_timestamps": None, "panels_built_at": None}
    assert stages["evaluation"] == {"trials_total": 0, "quarter": "2026Q4", "screened_this_quarter": 0,
                                    "library_entries": 16, "passed": 0, "pending_candidates": 0}
    # backtest evidence counts under the strategy stage; the last stage is forward validation and incubation
    assert stages["strategy"]["evidence_files"] == 0 and "evidence_files" not in stages["validation"]
    assert stages["strategy"]["authored"] == 0 and stages["model"]["authored"] == 0
    assert stages["validation"]["units_waiting"] is None
    assert [s["id"] for s in body["stages"] if s["optional"]] == ["model"]
    assert body["base"]["price_start"] == "2021-01-04" and body["base"]["derivative_start"] == "2025-10-27"
    assert body["base"]["usage_rows"] >= 37 and body["base"]["panels_built_at"] is None
    assert body["feedback"] == {"factors_not_passed": 0, "strategies_not_entered": 0, "units_withdrawn": None,
                                "hypotheses_dropped": 0}
    assert isinstance(stages["validation"]["confirmatory_tests"], int)
    assert body["queue"] == {"pending_candidates": [], "pending_proposals": [], "pending_runs": [], "units_due": [],
                             "due_within_days": 30}
    assert [n["id"] for n in body["not_implemented"]] == [  # holdout_test_ui is now implemented
        "deep_models"]
    deep_note = body["not_implemented"][0]["current_practice"]
    assert "not built" not in deep_note and "exploratory only" in deep_note and "phase2_single_contract" in deep_note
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
                                           "current_practice": "research evaluation, not wired into sizing",
                                           "waiting_hypotheses": 0}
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


def test_a_recorded_hypothesis_is_listed_and_stands_for_the_entry_it_became(tmp_path):
    from sigforge.application import research_hypotheses as rh

    def record(statement):
        return rh.record_hypothesis(tmp_path, {
            "kind": "factor", "statement": statement, "mechanism": "m", "direction": "long", "literature": [],
            "data_families": ["price"], "frequency": "weekly", "shape": "cross_section", "falsification": "f",
            "plan": ["factor_screen"], "created_by": "o", "source": "human"}, now=NOW)["hypothesis_id"]

    open_id, linked_id, dropped_id = record("still an idea"), record("became REV-7D-1W"), record("given up")
    rh.drop_hypothesis(tmp_path, dropped_id, by="o", reason="r", now=NOW)
    _write(tmp_path / "research" / "discovery" / "factor_proposals.json", {"proposals": [
        {"proposal_id": "FP-20261111-01", "status": "APPROVED", "hypothesis_id": linked_id,
         "entry": {"id": "REV-7D-1W"}}]})
    body = rw.research_workflow(tmp_path, now=NOW)
    rows = {h["id"]: h for h in body["hypotheses"]}
    assert rows[open_id]["stage"] == "OPEN" and rows[open_id]["quantified_as"] is None and rows[open_id]["recorded"]
    assert rows[linked_id]["quantified_as"] == {"type": "factor_entry", "id": "REV-7D-1W"}
    assert rows[linked_id]["stage"] == "IN_LIBRARY" and rows[linked_id]["plan"] == ["factor_screen"]
    assert "REV-7D-1W" not in rows and dropped_id not in rows  # one row per idea; a dropped idea is feedback
    assert _stages(body)["hypothesis"]["recorded"] == 2 and body["feedback"]["hypotheses_dropped"] == 1


def test_an_unreadable_hypothesis_store_is_unknown_not_zero(tmp_path):
    store = tmp_path / "research" / "hypotheses.json"
    store.parent.mkdir(parents=True)
    store.write_text("{", encoding="utf-8")
    body = rw.research_workflow(tmp_path, now=NOW)
    assert _stages(body)["hypothesis"]["recorded"] is None and body["feedback"]["hypotheses_dropped"] is None


def test_runs_waiting_for_approval_are_listed_and_an_unreadable_store_is_unknown(tmp_path):
    from sigforge.application.research_records import MODEL_EXPERIMENTS, STRATEGY_SPECS

    STRATEGY_SPECS.write(tmp_path, {"specs": [
        {"record_id": "SP-20261111-01", "status": "PROPOSED", "name": "two-week momentum book", "submitted_by": "o"},
        {"record_id": "SP-20261111-02", "status": "DONE", "name": "done", "submitted_by": "o"}]}, NOW)
    body = rw.research_workflow(tmp_path, now=NOW)
    assert body["queue"]["pending_runs"] == [{"kind": "strategy_spec", "record_id": "SP-20261111-01",
                                              "name": "two-week momentum book", "submitted_by": "o"}]
    assert _stages(body)["strategy"]["authored"] == 2 and _stages(body)["model"]["authored"] == 0
    (tmp_path / MODEL_EXPERIMENTS.relpath).write_text("{", encoding="utf-8")
    broken = rw.research_workflow(tmp_path, now=NOW)
    assert broken["queue"]["pending_runs"] is None and _stages(broken)["model"]["authored"] is None


def test_the_overview_counts_the_hypotheses_that_wait_for_a_capability(tmp_path):
    from sigforge.application import research_hypotheses as rh

    base = {"kind": "strategy", "statement": "s", "mechanism": "m", "direction": "both", "literature": [],
            "data_families": ["price"], "falsification": "f", "plan": [], "created_by": "o", "source": "human"}
    rh.record_hypothesis(tmp_path, {**base, "frequency": "intraday", "shape": "cross_section",
                                    "extra_data": ["intraday_bars"]}, now=NOW)
    rh.record_hypothesis(tmp_path, {**base, "frequency": "weekly", "shape": "event"}, now=NOW)
    gaps = {g["id"]: g for g in rw.research_workflow(tmp_path, now=NOW)["not_implemented"]}
    assert gaps["event_strategy_backtest"]["waiting_hypotheses"] == 1
    assert gaps["intraday_backtest"]["waiting_hypotheses"] == 1
    assert gaps["data_intraday_bars"]["current_practice"] == rh.MISSING_CAPABILITIES["data_intraday_bars"]
    assert gaps["deep_models"]["waiting_hypotheses"] == 0 and "daily_rebalance_backtest" not in gaps
