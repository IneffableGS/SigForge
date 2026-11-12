"""Formula feature sets (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-072 and -073): a fixed, hashed list of
expressions used together as the inputs of one model, never as factors of their own.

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

GRID = fsets.FEATURE_SETS["alpha158_v1"]
FORMULAS = fsets.FEATURE_SETS["alpha101_v1"]


# --- the set ---------------------------------------------------------------------------------------------------------

def test_the_grid_is_the_158_features_of_alpha158_on_the_bar_fields():
    assert list(fsets.FEATURE_SETS) == ["alpha158_v1", "alpha101_v1"]
    assert len(GRID.features) == 158 and len({fid for fid, _ in GRID.features}) == 158 and GRID.set_version == "v2"
    assert set(GRID.fields) == {"close", "open", "high", "low", "volume", "vwap"} and GRID.lookback_days == 61
    assert GRID.ids[0] == "alpha158_v1:KMID" and GRID.ids[-1] == "alpha158_v1:VSUMD60"
    names = [fid for fid, _ in GRID.features]
    assert names[:13] == ["KMID", "KLEN", "KMID2", "KUP", "KUP2", "KLOW", "KLOW2", "KSFT", "KSFT2",
                          "OPEN0", "HIGH0", "LOW0", "VWAP0"]
    families = ["ROC", "MA", "STD", "BETA", "RSQR", "RESI", "MAX", "MIN", "QTLU", "QTLD", "RANK", "RSV", "IMAX", "IMIN",
                "IMXD", "CORR", "CORD", "CNTP", "CNTN", "CNTD", "SUMP", "SUMN", "SUMD", "VMA", "VSTD", "WVMA", "VSUMP",
                "VSUMN", "VSUMD"]  # Qlib's order: a family over the five windows, then the next
    assert names[13:] == [f"{family}{d}" for family in families for d in fsets.ROLLING_WINDOWS]
    assert fsets.feature_set_sha256(GRID).startswith("2fd12234103f")
    for _, text in GRID.features:
        parsed = ex.parse(text, set_version="v2")
        assert parsed.canonical == text and parsed.families == ("price",)
        assert "cs_" not in text  # time-series only: a value does not depend on who else is in the universe
    by_id = dict(GRID.features)
    assert by_id["KMID"] == "(close - open) / open" and by_id["ROC5"] == "delay(close, 5) / close"
    assert by_id["RSV20"] == "(close - ts_min(low, 20)) / (ts_max(high, 20) - ts_min(low, 20))"
    assert by_id["BETA10"] == "ts_slope(close, 10) / close" and by_id["RSQR10"] == "ts_rsquare(close, 10)"
    assert by_id["RESI10"] == "ts_resid(close, 10) / close"
    assert by_id["QTLU30"] == "ts_quantile(close, 0.8, 30) / close" and by_id["QTLD30"] == "ts_quantile(close, 0.2, 30) / close"
    assert by_id["CORR5"] == "ts_corr(close, log(volume + 1), 5)"  # Qlib: Corr($close, Log($volume+1), d)
    assert by_id["CORD5"] == "ts_corr(close / delay(close, 1), log((volume / delay(volume, 1)) + 1), 5)"


def test_the_hash_covers_every_expression_and_the_description_says_what_is_left_out():
    sha = fsets.feature_set_sha256(GRID)
    assert len(sha) == 64 and fsets.feature_set_sha256(GRID) == sha
    changed = dataclasses.replace(GRID, features=(("KMID", "(close - open) / close"), *GRID.features[1:]))
    assert fsets.feature_set_sha256(changed) != sha
    described = fsets.describe(GRID)
    assert described["features"] == 158 and described["sha256"] == sha and len(described["examples"]) == 6
    assert "1e-12" in described["left_out"]  # what differs from Qlib is said
    formulas = fsets.describe(FORMULAS)
    assert formulas["features"] == 81 and formulas["lookback_days"] == 251
    assert "19 of the 101" in formulas["left_out"] and "never has a value" in formulas["left_out"]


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
    assert set(values) == set(GRID.ids) and len(values["alpha158_v1:KMID"]) == 2
    symbol = members["2022-03"][0]
    open_, high, low, close, volume, quote = _bar(data_dir, symbol, date(2022, 3, 6))
    row = {name: values[name][mondays[0]] for name in GRID.ids}
    assert row["alpha158_v1:KMID"][symbol] == pytest.approx((close - open_) / open_)
    assert row["alpha158_v1:KLEN"][symbol] == pytest.approx((high - low) / open_)
    assert row["alpha158_v1:VWAP0"][symbol] == pytest.approx(quote / volume / close)
    five = [closes[symbol][(date(2022, 3, 6) - timedelta(days=k)).isoformat()] for k in range(5)]
    assert row["alpha158_v1:MA5"][symbol] == pytest.approx(sum(five) / 5 / close)
    assert row["alpha158_v1:ROC5"][symbol] == pytest.approx(closes[symbol]["2022-03-01"] / close)
    assert set(row["alpha158_v1:KMID"]) <= set(members["2022-03"])  # that month's members only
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
    assert symbol not in values["alpha158_v1:KMID"][monday]  # the bar itself is missing
    assert symbol not in values["alpha158_v1:MAX5"][monday]  # and so is a window that needs it
    assert symbol in values["alpha158_v1:MA5"][monday]  # the close store still has the close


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
                                                           "feature_sets": ["alpha158_v1"]},
            "model": {"family": "ridge", "alpha": 10.0}, "seed": 0, "per_leg": 10, "submitted_by": "research session", **over}


def test_a_feature_set_counts_with_all_its_features_and_its_hash_is_in_the_spec():
    spec = mxj.check_spec(payload(), panel_factors=["ret_28d"], today=date(2026, 11, 11))
    assert spec["features"]["feature_sets"] == [{"name": "alpha158_v1", "sha256": fsets.feature_set_sha256(GRID),
                                                 "features": 158}]
    assert len(mxj.feature_names(spec)) == 158 and mxj.feature_names(spec)[0] == "alpha158_v1:KMID"
    both = mxj.check_spec(payload(features={"feature_sets": ["alpha101_v1", "alpha158_v1"]}), panel_factors=[],
                          today=date(2026, 11, 11))
    assert [s["name"] for s in both["features"]["feature_sets"]] == ["alpha158_v1", "alpha101_v1"]  # the system order
    assert len(mxj.feature_names(both)) == 158 + 81 and len(set(mxj.feature_names(both))) == 239
    plain = mxj.check_spec(payload(features={"panel": ["ret_28d", "ret_7d"]}), panel_factors=["ret_28d", "ret_7d"],
                           today=date(2026, 11, 11))
    assert plain["features"]["feature_sets"] == [] and mxj.feature_names(plain) == ["ret_7d", "ret_28d"]
    for bad in (["alpha101"], ["kbar_rolling_v1"], ["alpha158_v1", "alpha158_v1"], "alpha158_v1"):
        with pytest.raises(mxj.SpecError) as refused:
            mxj.check_spec(payload(features={"feature_sets": bad}), panel_factors=[], today=date(2026, 11, 11))
        assert refused.value.code == "FEATURES"


def test_propose_train_once_on_the_grid_and_count_one_trial(data_dir, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    record = ra.submit("model_experiment", data_dir, payload(), now=NOW)
    rid = record["record_id"]
    assert record["checks"]["feature_count"] == 158 and record["checks"]["bar_store"]["available"] is True
    listed = record["checks"]["features"]  # names only: the count of the rest is feature_count, not a sentence in the list
    assert len(listed) == 30 and all(name.startswith("alpha158_v1:") for name in listed)
    form = ra.view("model_experiment", data_dir, now=NOW)["form"]["features"]
    assert [(s["name"], s["features"]) for s in form["feature_sets"]] == [("alpha158_v1", 158), ("alpha101_v1", 81)]
    done = ra.approve("model_experiment", data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail("model_experiment", data_dir, rid)["result"]
    assert len(result["features"]) == 158 and len(result["last_model_importance"]["values"]) == 158
    assert result["summary"]["weeks"] == 27 and result["summary"]["rank_ic_weeks"] == 26
    rows = _ledger(data_dir)
    assert len(rows) == 1 and rows[0]["tests_conducted"] == 1  # one model, one trial: not 158


def test_the_formulaic_alphas_train_as_one_set_too(data_dir, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    record = ra.submit("model_experiment", data_dir, payload(features={"feature_sets": ["alpha101_v1"]}), now=NOW)
    rid = record["record_id"]
    assert record["checks"]["feature_count"] == 81 and record["checks"]["features"][0] == "alpha101_v1:A001"
    assert record["spec"]["features"]["feature_sets"][0]["sha256"] == fsets.feature_set_sha256(FORMULAS)
    done = ra.approve("model_experiment", data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail("model_experiment", data_dir, rid)["result"]
    assert len(result["features"]) == 81 and result["summary"]["weeks"] == 27
    assert len(_ledger(data_dir)) == 1  # eighty-one formulas, one model, one trial


def test_a_set_that_changed_since_the_approval_refuses_to_run(data_dir, monkeypatch):
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)
    rid = ra.submit("model_experiment", data_dir, payload(), now=NOW)["record_id"]
    changed = dataclasses.replace(GRID, features=(("KMID", "(close - open) / close"), *GRID.features[1:]))
    monkeypatch.setattr(fsets, "FEATURE_SETS", {"alpha158_v1": changed})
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
