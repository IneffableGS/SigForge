"""Model experiments (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): a whitelisted model on a fixed walk-forward
protocol, run once after the owner's approval; its scores can then be the signal of a strategy spec.

Synthetic data only (``tests/research_fixtures``): nothing computed here is a research result."""
from __future__ import annotations

import json
from datetime import date

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.research_records import MODEL_EXPERIMENTS, RecordError
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from tests.research_fixtures import NOW
from tests.test_research_authoring import LEDGER, _ledger, data_dir, run_now, store  # noqa: F401 - fixtures

KIND = "model_experiment"
PANEL = ["ret_28d", "ret_7d", "vol_28d"]
TODAY = date(2026, 11, 11)


def payload(**over):
    return {"name": "ridge on three price factors", "features": {"panel": PANEL, "funding": [], "from_closes": []},
            "model": {"family": "ridge", "alpha": 1.0}, "seed": 0, "per_leg": 10, "submitted_by": "research session",
            **over}


def _check(**over):
    return mxj.check_spec(payload(**over), panel_factors=[*PANEL, "funding_7d", "x_new"], today=TODAY)


@pytest.fixture
def short_oos(monkeypatch):
    """The synthetic store ends mid-2023: let the out-of-sample span be shorter than a year in these tests."""
    monkeypatch.setattr(mxj, "MIN_OOS_WEEKS", 20)


def test_the_protocol_is_fixed_and_the_spec_records_it():
    spec = _check()
    assert spec["protocol"] == "ml_factor_walk_forward/1" and spec["universe"] == "u100"
    assert spec["walk_forward"] == {"first_training_week": "2021-01-04", "oos_start": "2023-01-02",
                                    "oos_end": "2026-11-02", "retrain_every_weeks": 13}
    assert spec["book"] == {"rule": {"kind": "count_long_short", "direction": "long", "per_leg": 10},
                            "cost_bps_per_side": 8.5}
    assert spec["model"] == {"family": "ridge", "alpha": 1.0} and spec["seed"] == 0


@pytest.mark.parametrize("over, code", [
    ({"features": {"panel": ["ret_28d"]}}, "FEATURES"),  # fewer than two
    ({"features": {"panel": ["ret_28d", "made_up"]}}, "FEATURES"),
    ({"features": {"panel": ["ret_28d", "ret_28d", "ret_7d"]}}, "FEATURES"),
    ({"features": {"panel": ["ret_28d", "funding_7d"]}}, "FEATURES"),  # funding has its own full-history form
    ({"features": {"panel": PANEL, "from_closes": ["ret_365d"]}}, "FEATURES"),
    ({"model": {"family": "lstm"}}, "MODEL"), ({"model": {"family": "ridge", "alpha": 3.0}}, "MODEL"),
    ({"model": {"family": "gbm", "n_estimators": 300, "learning_rate": 0.03, "max_depth": 5,
                "min_child_samples": 200}}, "MODEL"),  # deeper than 3 is not offered
    ({"model": {"family": "gbm", "n_estimators": 5000, "learning_rate": 0.03, "max_depth": 3,
                "min_child_samples": 200}}, "MODEL"),
    ({"seed": -1}, "MODEL"), ({"seed": 1.5}, "MODEL"), ({"seed": True}, "MODEL"),
    ({"oos_end": "2026-11-09"}, "WALK_FORWARD"), ({"oos_end": "2023-06-26"}, "WALK_FORWARD"),
    ({"oos_start": "2025-01-06"}, "WALK_FORWARD"), ({"retrain_every_weeks": 1}, "WALK_FORWARD"),
    ({"first_training_week": "2022-01-03"}, "WALK_FORWARD"), ({"per_leg": 3}, "BOOK"),
])
def test_what_is_not_on_the_whitelist_is_refused(over, code):
    with pytest.raises(mxj.SpecError) as refused:
        _check(**over)
    assert refused.value.code == code


def test_the_feature_order_is_fixed_so_the_same_choice_is_the_same_spec():
    a = _check(features={"panel": ["vol_28d", "x_new", "ret_7d"], "funding": ["funding_7d"], "from_closes": ["max_ret_28d", "ret_84d"]})
    b = _check(features={"panel": ["ret_7d", "vol_28d", "x_new"], "funding": ["funding_7d"], "from_closes": ["ret_84d", "max_ret_28d"]})
    assert ra.spec_sha256(a) == ra.spec_sha256(b)
    assert mxj.feature_names(a) == ["ret_7d", "vol_28d", "x_new", "funding_7d", "ret_84d", "max_ret_28d"]
    assert mxj.panel_feature_ids(["x_b", "amihud_28d", "ret_1d", "funding_7d", "x_a"]) == ["ret_1d", "amihud_28d", "x_a", "x_b"]


def test_a_gradient_boosting_spec_gets_its_fixed_settings():
    spec = _check(model={"family": "gbm", "n_estimators": 300, "learning_rate": 0.03, "max_depth": 3,
                         "min_child_samples": 200, "num_leaves": 255, "n_jobs": 64})
    assert spec["model"] == {"family": "gbm", "n_estimators": 300, "learning_rate": 0.03, "max_depth": 3,
                             "min_child_samples": 200, "num_leaves": 7, "subsample": 0.8, "subsample_freq": 1,
                             "colsample_bytree": 0.8, "n_jobs": 4, "verbose": -1}
    model = mxj.make_model({**spec, "seed": 7})
    assert model.get_params()["random_state"] == 7 and model.get_params()["max_depth"] == 3


def test_propose_approve_train_once_and_keep_the_scores(data_dir, short_oos):  # noqa: F811
    record = ra.submit(KIND, data_dir, payload(), now=NOW)
    rid = record["record_id"]
    assert rid == "MX-20230712-01" and record["status"] == "PROPOSED"
    assert record["checks"]["features"] == ["ret_7d", "ret_28d", "vol_28d"]
    assert record["checks"]["prior_looks"] == {"s5_configurations": None, "approved_here": 0, "total": None,
                                               "oos_start": "2023-01-02"}  # no S5 evidence here: unknown, not zero
    assert record["checks"]["budget"]["limit"] == 6 and not (data_dir / "research" / "runs").exists()
    with pytest.raises(RecordError) as same:
        ra.submit(KIND, data_dir, payload(name="the same configuration"), now=NOW)
    assert same.value.code == "DUPLICATE_SPEC"

    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    rows = _ledger(data_dir)
    assert len(rows) == 1 and rows[0]["unit_id"] == rid and rows[0]["parameters"]["kind"] == "model_experiment"
    assert rows[0]["parameters"]["model"] == {"family": "ridge", "alpha": 1.0}
    assert rows[0]["parameters"]["features"] == ["ret_7d", "ret_28d", "vol_28d"]
    shown = ra.detail(KIND, data_dir, rid)
    result = shown["result"]
    # 27 out-of-sample Mondays to the last complete week; the synthetic closes end before the last one
    assert result["summary"]["weeks"] == 27 and result["summary"]["rank_ic_weeks"] == 26
    assert -1 <= result["summary"]["rank_ic_mean"] <= 1 and result["stat_kind"] == "EXPLORATORY"
    assert result["last_model_importance"]["kind"] == "coefficient"
    assert set(result["last_model_importance"]["values"]) == {"ret_7d", "ret_28d", "vol_28d"}
    assert [r["retrained_on"] for r in result["retrainings"]] == ["2023-01-02", "2023-04-03", "2023-07-03"]
    scores = json.loads((runs.run_dir(data_dir, rid) / "scores.json").read_text(encoding="utf-8"))
    assert scores["oos_start"] == "2023-01-02" and len(scores["scores"]) == 27
    assert ra.prior_looks(data_dir)["approved_here"] == 1
    assert ra.view(KIND, data_dir, now=NOW)["form"]["features"]["panel"] == ["ret_7d", "ret_28d", "vol_28d"]

    # the scores as the signal of a strategy spec, from the first out-of-sample week on
    spec = {"name": "book on the ridge scores", "universe": "u100",
            "signal": {"source": "model_experiment", "record_id": rid},
            "rule": {"kind": "count_long_short", "direction": "long", "per_leg": 10}, "start": "2023-01-02",
            "end": "2023-07-03", "submitted_by": "research session"}
    with pytest.raises(RecordError) as early:
        ra.submit("strategy_spec", data_dir, {**spec, "start": "2022-06-06"}, now=NOW)
    assert early.value.code == "WINDOW"
    book = ra.submit("strategy_spec", data_dir, spec, now=NOW)
    ra.approve("strategy_spec", data_dir, book["record_id"], confirm=book["record_id"], approved_by="IneffableGS",
               now=NOW, start=run_now)
    backtest = ra.detail("strategy_spec", data_dir, book["record_id"])["result"]
    # the same scores, the same rule, the same weeks: the backtest repeats the experiment's own book
    assert [w["net"] for w in backtest["weeks"]] == pytest.approx([w["net"] for w in result["weeks"]], abs=1e-12)
    assert len(_ledger(data_dir)) == 2


def test_a_shallow_gradient_boosting_experiment_runs_and_reports_gain(data_dir, short_oos):  # noqa: F811
    record = ra.submit(KIND, data_dir, payload(
        name="shallow trees", features={"panel": PANEL, "funding": ["funding_7d"], "from_closes": ["ret_84d"]},
        model={"family": "gbm", "n_estimators": 100, "learning_rate": 0.1, "max_depth": 2, "min_child_samples": 100},
        seed=3), now=NOW)
    rid = record["record_id"]
    done = ra.approve(KIND, data_dir, rid, confirm=rid, approved_by="IneffableGS", now=NOW, start=run_now)
    assert done["run"]["state"] == "DONE", runs.log_tail(data_dir, rid)
    result = ra.detail(KIND, data_dir, rid)["result"]
    assert result["features"] == ["ret_7d", "ret_28d", "vol_28d", "funding_7d", "ret_84d"]
    assert result["last_model_importance"]["kind"] == "gain" and result["summary"]["weeks"] == 27
    assert _ledger(data_dir)[0]["parameters"]["seed"] == 3


def test_a_refused_spec_stores_nothing(data_dir):  # noqa: F811
    with pytest.raises(RecordError) as refused:
        ra.submit(KIND, data_dir, payload(model={"family": "gbm", "n_estimators": 300, "learning_rate": 0.03,
                                                 "max_depth": 6, "min_child_samples": 200}), now=NOW)
    assert refused.value.status == 422 and refused.value.code == "MODEL"
    assert not (data_dir / MODEL_EXPERIMENTS.relpath).exists() and not (data_dir / LEDGER).exists()


def test_delete_record_removes_non_running_and_refuses_running(data_dir, short_oos):  # noqa: F811
    rec = ra.submit(KIND, data_dir, payload(), now=NOW)
    rid = rec["record_id"]
    deleted = ra.delete_record(KIND, data_dir, rid, by="owner", now=NOW)
    assert deleted["deleted"] is True and deleted["record_id"] == rid
    assert ra.view(KIND, data_dir, now=NOW)["records"] == []

    rec2 = ra.submit(KIND, data_dir, payload(seed=7), now=NOW)
    rid2 = rec2["record_id"]
    ra.approve(
        KIND,
        data_dir,
        rid2,
        confirm=rid2,
        approved_by="IneffableGS",
        now=NOW,
        start=lambda d, k, r, **_kw: runs.write_status(runs.run_dir(d, r), state=runs.QUEUED, kind=k),
    )
    with pytest.raises(RecordError) as busy:
        ra.delete_record(KIND, data_dir, rid2, by="owner", now=NOW)
    assert busy.value.status == 409 and busy.value.code == "ACTIVE_RUN"
