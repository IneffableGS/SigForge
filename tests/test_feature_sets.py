"""Formula feature sets (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-072): a fixed, hashed list of expressions used
together as the inputs of one model, never as factors of their own.

Synthetic data only (``tests/research_fixtures``): nothing computed here is a research result."""
from __future__ import annotations

import dataclasses
import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.research_records import RecordError
from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor import feature_sets as fsets
from sigforge.layer2_factor.expression_sets import v2
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from tests.research_fixtures import NOW, build_bar_store, build_research_store
from tests.test_research_authoring import _ledger, run_now

GRID = fsets.FEATURE_SETS["kbar_rolling_v1"]


# --- the set ---------------------------------------------------------------------------------------------------------

def test_the_grid_is_133_expressions_of_operator_set_v2_on_the_bar_fields():
    assert len(GRID.features) == 133 and len({fid for fid, _ in GRID.features}) == 133 and GRID.set_version == "v2"
    assert set(GRID.fields) == {"close", "open", "high", "low", "volume", "vwap"} and GRID.lookback_days == 61
    assert GRID.ids[0] == "kbar_rolling_v1:KMID" and GRID.ids[-1] == "kbar_rolling_v1:VSUMD60"
    for _, text in GRID.features:
        parsed = ex.parse(text, set_version="v2")
        assert parsed.canonical == text and parsed.families == ("price",)
        assert "cs_" not in text  # time-series only: a value does not depend on who else is in the universe
    by_id = dict(GRID.features)
    assert by_id["KMID"] == "(close - open) / open" and by_id["ROC5"] == "delay(close, 5) / close"
    assert by_id["RSV20"] == "(close - ts_min(low, 20)) / (ts_max(high, 20) - ts_min(low, 20))"
    assert {f"MA{d}" for d in fsets.ROLLING_WINDOWS} <= set(by_id)


def test_the_hash_covers_every_expression_and_the_description_says_what_is_left_out():
    sha = fsets.feature_set_sha256(GRID)
    assert len(sha) == 64 and fsets.feature_set_sha256(GRID) == sha
    changed = dataclasses.replace(GRID, features=(("KMID", "(close - open) / close"), *GRID.features[1:]))
    assert fsets.feature_set_sha256(changed) != sha
    described = fsets.describe(GRID)
    assert described["features"] == 133 and described["sha256"] == sha and len(described["examples"]) == 6
    assert "quantile" in described["left_out"] and "101" in described["left_out"]  # what the set does not hold


# --- values ------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def bars(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("feature_sets") / "data"
    closes = build_research_store(data_dir)
    build_bar_store(data_dir, closes)
    return data_dir, closes


def _bar(data_dir, symbol, day):
    with closing(sqlite3.connect(data_dir / "research" / "universe100" / v2.OHLC_DB)) as conn:
        return conn.execute("SELECT open, high, low, close, volume, quote_volume FROM daily_ohlc WHERE symbol = ? AND day = ?",
                            (symbol, day.isoformat())).fetchone()


def test_a_features_value_on_a_monday_is_the_bar_of_the_sunday_before(bars):
    data_dir, closes = bars
    members = wrd.load_members(data_dir, "u100")
    mondays = [date(2022, 3, 7), date(2022, 3, 14)]
    values = fsets.weekly_feature_values(data_dir, members, GRID, mondays)
    assert set(values) == set(GRID.ids) and len(values["kbar_rolling_v1:KMID"]) == 2
    symbol = members["2022-03"][0]
    open_, high, low, close, volume, quote = _bar(data_dir, symbol, date(2022, 3, 6))
    row = {name: values[name][mondays[0]] for name in GRID.ids}
    assert row["kbar_rolling_v1:KMID"][symbol] == pytest.approx((close - open_) / open_)
    assert row["kbar_rolling_v1:KLEN"][symbol] == pytest.approx((high - low) / open_)
    assert row["kbar_rolling_v1:VWAP0"][symbol] == pytest.approx(quote / volume / close)
    five = [closes[symbol][(date(2022, 3, 6) - timedelta(days=k)).isoformat()] for k in range(5)]
    assert row["kbar_rolling_v1:MA5"][symbol] == pytest.approx(sum(five) / 5 / close)
    assert row["kbar_rolling_v1:ROC5"][symbol] == pytest.approx(closes[symbol]["2022-03-01"] / close)
    assert set(row["kbar_rolling_v1:KMID"]) <= set(members["2022-03"])  # that month's members only
    assert fsets.weekly_feature_values(data_dir, members, GRID, []) == {}


def test_a_day_the_bar_store_lacks_is_missing_and_never_zero(bars, tmp_path):
    data_dir, _ = bars
    members = wrd.load_members(data_dir, "u100")
    symbol, monday = members["2022-03"][0], date(2022, 3, 7)
    import shutil

    copy = tmp_path / "data"
    shutil.copytree(data_dir, copy)
    with closing(sqlite3.connect(copy / "research" / "universe100" / v2.OHLC_DB)) as conn, conn:
        conn.execute("DELETE FROM daily_ohlc WHERE symbol = ? AND day = '2022-03-06'", (symbol,))
    values = fsets.weekly_feature_values(copy, members, GRID, [monday])
    assert symbol not in values["kbar_rolling_v1:KMID"][monday]  # the bar itself is missing
    assert symbol not in values["kbar_rolling_v1:MAX5"][monday]  # and so is a window that needs it
    assert symbol in values["kbar_rolling_v1:MA5"][monday]  # the close store still has the close


# --- as the inputs of a model experiment ---------------------------------------------------------------------------------

@pytest.fixture
def data_dir(bars):
    store = bars[0]
    for rel in ("research/model_experiments.json", "research/discovery/exploration_ledger.jsonl"):
        (store / rel).unlink(missing_ok=True)
    import shutil

    shutil.rmtree(store / "research" / "runs", ignore_errors=True)
    return store


def payload(**over):
    return {"name": "ridge on the bar grid", "features": {"panel": [], "funding": [], "from_closes": [],
                                                           "feature_sets": ["kbar_rolling_v1"]},
            "model": {"family": "ridge", "alpha": 10.0}, "seed": 0, "per_leg": 10, "submitted_by": "research session", **over}


def test_a_feature_set_counts_with_all_its_features_and_its_hash_is_in_the_spec():
    spec = mxj.check_spec(payload(), panel_factors=["ret_28d"], today=date(2026, 11, 11))
    assert spec["features"]["feature_sets"] == [{"name": "kbar_rolling_v1", "sha256": fsets.feature_set_sha256(GRID),
                                                 "features": 133}]
    assert len(mxj.feature_names(spec)) == 133 and mxj.feature_names(spec)[0] == "kbar_rolling_v1:KMID"
    plain = mxj.check_spec(payload(features={"panel": ["ret_28d", "ret_7d"]}), panel_factors=["ret_28d", "ret_7d"],
                           today=date(2026, 11, 11))
    assert plain["features"]["feature_sets"] == [] and mxj.feature_names(plain) == ["ret_7d", "ret_28d"]
    for bad in (["alpha101"], ["kbar_rolling_v1", "kbar_rolling_v1"], "kbar_rolling_v1"):
        with pytest.raises(mxj.SpecError) as refused:
            mxj.check_spec(payload(features={"feature_sets": bad}), panel_factors=[], today=date(2026, 11, 11))
        assert refused.value.code == "FEATURES"


def test_propose_train_once_on_the_grid_and_count_one_trial(data_dir, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    record = ra.submit("model_experiment", data_dir, payload(), now=NOW)
    rid = record["record_id"]
    assert record["checks"]["feature_count"] == 133 and record["checks"]["bar_store"]["available"] is True
    listed = record["checks"]["features"]  # names only: the count of the rest is feature_count, not a sentence in the list
    assert len(listed) == 30 and all(name.startswith("kbar_rolling_v1:") for name in listed)
    form = ra.view("model_experiment", data_dir, now=NOW)["form"]["features"]
    assert form["feature_sets"][0]["name"] == "kbar_rolling_v1" and form["feature_sets"][0]["features"] == 133
    done = ra.approve("model_experiment", data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail("model_experiment", data_dir, rid)["result"]
    assert len(result["features"]) == 133 and len(result["last_model_importance"]["values"]) == 133
    assert result["summary"]["weeks"] == 27 and result["summary"]["rank_ic_weeks"] == 26
    rows = _ledger(data_dir)
    assert len(rows) == 1 and rows[0]["tests_conducted"] == 1  # one model, one trial: not 133


def test_a_set_that_changed_since_the_approval_refuses_to_run(data_dir, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    rid = ra.submit("model_experiment", data_dir, payload(), now=NOW)["record_id"]
    changed = dataclasses.replace(GRID, features=(("KMID", "(close - open) / close"), *GRID.features[1:]))
    monkeypatch.setattr(fsets, "FEATURE_SETS", {"kbar_rolling_v1": changed})
    done = ra.approve("model_experiment", data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "FAILED" and "changed since" in done["run"]["error"] and _ledger(data_dir) == []


def test_a_feature_set_is_refused_while_the_bar_store_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    build_research_store(tmp_path / "data")
    with pytest.raises(RecordError) as refused:
        ra.submit("model_experiment", tmp_path / "data", payload(), now=NOW)
    assert refused.value.status == 422 and refused.value.code == "FEATURES" and "download_daily_ohlc" in str(refused.value)
    assert ra.bar_store_status(tmp_path / "data") == {"available": False, "coverage": None, "finished_utc": None,
                                                      "rows_left_out_as_differing": None}
