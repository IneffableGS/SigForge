"""Strategy read model: spec, evidence and scope joined by declared ids; every evidence shape handled."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.application import strategy_research as sr


def _write(path: Path, body) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


WEEKS = [{"day": "2024-01-01", "net": 0.01, "net_2x_cost": 0.008}, {"day": "2024-01-08", "net": -0.02, "net_2x_cost": -0.022}]
SUMMARY = {"weeks": 2, "mean_weekly": -0.005, "mean_weekly_2x_cost": -0.007, "sharpe_annualized": -1.2,
           "p_positive_2x_cost": 0.8, "mean_turnover": 0.9}


def _world(tmp_path: Path) -> tuple[Path, Path]:
    """Four specs, one of each evidence shape, plus a spec without evidence and a signed scope."""
    root, data = tmp_path / "repo", tmp_path / "data"
    spec_dir, ev_dir = root / sr.SPEC_RELDIR, data / sr.EVIDENCE_RELDIR

    def declare(name: str, spec: dict, evidence: dict | None) -> None:
        path = _write(spec_dir / f"{name}.json", spec)
        if evidence is not None:
            _write(ev_dir / f"{name}_evidence.json",
                   {"strategy_id": spec["strategy_id"], "spec": f"{sr.SPEC_RELDIR.as_posix()}/{name}.json",
                    "spec_sha256": _sha(path), "evaluated_at": "2026-11-05T17:00:00+00:00", **evidence})

    declare("a-carry", {"strategy_id": "S3-CARRY", "name": "carry", "declared_at": "2026-11-05T01:00:00+00:00",
                        "literature": ["paper-a"], "stage": "1 of 2: historical holdout on unused history",
                        "rule": {"signal": "funding_7d", "factor_id": "funding_7d", "book": "top / bottom 30%",
                                 "cost_bps_per_side": 8.5},
                        "decision_rule": "ENTER_TIER0 if ..."},
            {"summary": SUMMARY, "decision": "NOT_ENTERED", "decision_rule": "ENTER_TIER0 if ...", "weeks": WEEKS})
    declare("b-ml", {"strategy_id": "S5-ML", "name": "ml", "declared_at": "2026-11-05T02:00:00+00:00",
                     "evidence_kind": "exploratory: history already used",
                     "features": {"panel": ["ret_28d", "vol_28d"], "funding": ["funding_7d"]}, "target": "next week rank",
                     "trials": [{"trial": "S5-RIDGE", "model": "Ridge", "role": "baseline"},
                                {"trial": "S5-GBM", "model": "LightGBM"}]},
            {"chosen_trial": "S5-GBM", "decision": "NOT_ENTERED", "weeks_with_rows": 304, "mean_symbols": 97.8,
             "trials": {"S5-RIDGE": {"summary": {**SUMMARY, "mean_weekly": 0.001}, "rank_ic_mean": 0.09, "weeks": WEEKS},
                        "S5-GBM": {"summary": {**SUMMARY, "mean_weekly": 0.003}, "rank_ic_mean": 0.11, "weeks": WEEKS,
                                   "last_model": {"importance_gain": {"vol_28d": 3.0}},
                                   "retrainings": [{"retrained_on": "2023-01-02"}]}}})
    declare("c-exits", {"strategy_id": "S1-EXITS", "name": "exits", "declared_at": "2026-11-06T03:00:00+00:00",
                        "evidence_kind": "exploratory", "variants": [{"trial": "BASE"}, {"trial": "S1X-SL1"}]},
            {"weeks": 190, "adopted": None, "decision": "NONE_ADOPTED: the weekly rebalance stays",
             "variants": {"BASE": {"summary": {"weeks": 190, "mean_weekly_usdt": 0.42},
                                   "weeks": [{"day": "2023-03-06", "net": 0.36}], "mean_turnover_usdt": 44.5},
                          "S1X-SL1": {"summary": {"weeks": 190, "mean_weekly_usdt": 0.1}, "weeks": []}}})
    declare("d-event", {"strategy_id": "S4-EVENT", "name": "event", "declared_at": "2026-11-06T04:00:00+00:00",
                        "stage": "1 of 2: historical holdout", "events": {"kinds": ["spot listing", "perp launch"]}},
            {"summary": {"events": 131, "mean_net": 0.079, "mean_net_2x_cost": 0.077, "p_positive_2x_cost": 0.066,
                         "by_kind": {"spot": 1}, "by_year": {"2024": 2}}, "decision": "ENTER_TIER0"})
    declare("e-declared", {"strategy_id": "S9-DECLARED", "name": "declared only",
                           "declared_at": "2026-11-07T00:00:00+00:00"}, None)
    _write(root / sr.SCOPE_PATH, {"sleeves": [
        {"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120},
        {"id": "S4", "rule": "S4-EVENT", "environments": ["mainnet"], "tier": 1, "stop_usdt": 30}]})
    _write(root / sr.CONFIRMATORY_RELPATH, {"entries": [{"unit_id": "S3-CARRY", "verdict": "NOT_ENTERED",
                                                         "evaluated": "2026-11-05"}]})
    return root, data


def _rows(root, data):
    return {r["strategy_id"]: r for r in sr.strategy_table(data, root=root)["strategies"]}


def test_each_evidence_shape_gets_its_own_row(tmp_path):
    root, data = _world(tmp_path)
    rows = _rows(root, data)
    carry, ml, exits, event = rows["S3-CARRY"], rows["S5-ML"], rows["S1-EXITS"], rows["S4-EVENT"]
    assert [carry["kind"], ml["kind"], exits["kind"], event["kind"]] == ["weekly_book", "model", "exit_rule", "event"]
    assert [carry["evidence"]["nature"], ml["evidence"]["nature"], event["evidence"]["nature"]] == [
        "holdout", "exploratory", "holdout"]
    assert carry["evidence"]["sample"] == {"unit": "week", "n": 2}
    assert carry["evidence"]["headline"] == {"trial": None, "mean": -0.005, "mean_2x_cost": -0.007,
                                             "sharpe_annualized": -1.2, "p_positive_2x_cost": 0.8, "mean_turnover": 0.9}
    assert ml["evidence"]["headline"]["trial"] == "S5-GBM" and ml["evidence"]["headline"]["mean"] == 0.003
    assert exits["evidence"]["headline"] is None and exits["evidence"]["sample"] == {"unit": "week", "n": 190}
    assert event["evidence"]["sample"] == {"unit": "event", "n": 131}
    assert event["evidence"]["headline"]["mean"] == 0.079 and event["evidence"]["headline"]["sharpe_annualized"] is None
    assert carry["factor_ids"] == ["funding_7d"] and ml["factor_ids"] == ["ret_28d", "vol_28d", "funding_7d"]
    assert event["signal"] == "exchange announcements: spot listing; perp launch" and carry["signal"] == "funding_7d"
    assert rows["S9-DECLARED"]["evidence"] is None
    assert all(r["evidence"]["spec_matches"] is True for r in (carry, ml, exits, event))


def test_a_spec_edited_after_the_run_is_flagged(tmp_path):
    root, data = _world(tmp_path)
    path = root / sr.SPEC_RELDIR / "a-carry.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert _rows(root, data)["S3-CARRY"]["evidence"]["spec_matches"] is False


def test_scope_gives_the_sleeve_but_never_tier_or_money(tmp_path):
    root, data = _world(tmp_path)
    body = sr.strategy_table(data, root=root)
    rows = {r["strategy_id"]: r for r in body["strategies"]}
    assert rows["S4-EVENT"]["scope"] == {"sleeve_id": "S4", "environments": ["mainnet"]}
    assert rows["S3-CARRY"]["scope"] is None
    unit = rows["H-LOWVOL-1W"]  # a scope rule that is a preregistered unit, not an incubation spec
    assert unit["unit_id"] == "H-LOWVOL-1W" and unit["spec"] is None and unit["evidence"] is None
    assert unit["scope"]["sleeve_id"] == "S1"
    text = json.dumps(body)
    assert all(word not in text for word in ('"tier"', "equity_usdt", "stop_usdt"))
    assert sr.scope_sleeves(root) == [
        {"sleeve_id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"]},
        {"sleeve_id": "S4", "rule": "S4-EVENT", "environments": ["mainnet"]}]


def test_missing_directories_give_rows_without_evidence(tmp_path):
    root, _ = _world(tmp_path)
    rows = _rows(root, tmp_path / "nowhere")
    assert rows["S3-CARRY"]["evidence"] is None and len(rows) == 6
    assert sr.strategy_table(tmp_path / "nowhere", root=tmp_path / "empty")["strategies"] == []
    assert sr.model_experiments(tmp_path / "nowhere", root=tmp_path / "empty") == {
        "experiments": [], "volatility": None, "stat_kind": "EXPLORATORY",
        "source": "incubation specs / incubation evidence / volatility model evaluation (read-only)"}


def test_detail_carries_the_series_trials_and_variants(tmp_path):
    root, data = _world(tmp_path)
    carry = sr.strategy_detail(data, "S3-CARRY", root=root)
    assert carry["series"] == {"unit": "week", "value_unit": "return", "trial": None, "points": WEEKS}
    assert carry["spec_fields"]["rule"]["cost_bps_per_side"] == 8.5
    assert carry["confirmatory"] == {"verdict": "NOT_ENTERED", "evaluated": "2026-11-05"}
    ml = sr.strategy_detail(data, "S5-ML", root=root)
    assert ml["series"]["trial"] == "S5-GBM" and len(ml["series"]["points"]) == 2
    assert [(t["trial"], t["model"], t["role"]) for t in ml["trials"]] == [
        ("S5-RIDGE", "Ridge", "baseline"), ("S5-GBM", "LightGBM", None)]
    exits = sr.strategy_detail(data, "S1-EXITS", root=root)
    assert exits["trials"] == [] and [v["variant"] for v in exits["variants"]] == ["BASE", "S1X-SL1"]
    assert exits["series"]["value_unit"] == "usdt" and exits["series"]["trial"] == "BASE"
    event = sr.strategy_detail(data, "S4-EVENT", root=root)
    assert event["series"] is None and event["events"]["by_year"] == {"2024": 2} and event["confirmatory"] is None
    assert sr.strategy_detail(data, "NOPE", root=root) is None


def test_model_experiments_list_only_specs_with_model_trials(tmp_path):
    root, data = _world(tmp_path)
    _write(data / "research" / "vol_model_eval_20261026.json",
           {"generated_at": "2026-10-25T17:31:47+00:00", "kind": "research evaluation, not wired into sizing",
            "summary": {"symbols": 20}, "per_symbol": {"BTCUSDT": {}}})
    body = sr.model_experiments(data, root=root)
    assert [e["strategy_id"] for e in body["experiments"]] == ["S5-ML"]
    exp = body["experiments"][0]
    assert exp["feature_factor_ids"] == ["ret_28d", "vol_28d", "funding_7d"] and exp["chosen_trial"] == "S5-GBM"
    assert exp["samples"]["weeks_with_rows"] == 304 and exp["dataset"]["target"] == "next week rank"
    gbm = exp["trials"][1]
    assert gbm["importance_gain"] == {"vol_28d": 3.0} and gbm["rank_ic_mean"] == 0.11 and len(gbm["series"]) == 2
    assert exp["trials"][0]["importance_gain"] is None
    assert body["volatility"] == {"file": "vol_model_eval_20261026.json", "generated_at": "2026-10-25T17:31:47+00:00",
                                  "kind": "research evaluation, not wired into sizing", "summary": {"symbols": 20}}
    assert sr.volatility_evaluation(data)["file"] == "vol_model_eval_20261026.json"


def test_factor_uses_split_models_from_strategies(tmp_path):
    root, data = _world(tmp_path)
    uses = sr.factor_uses(sr.strategy_table(data, root=root)["strategies"])
    assert uses["funding_7d"] == {"models": ["S5-ML"], "strategies": ["S3-CARRY"]}
    assert uses["vol_28d"] == {"models": ["S5-ML"], "strategies": []}

    _write(data / "research" / "strategy_specs.json", {"specs": [
        {"record_id": "SP-20261117-01", "status": "DONE", "spec": {"signal": {"source": "panel_factor", "factor": "vol_28d"}}},
        {"record_id": "SP-20261117-02", "status": "DECLINED", "spec": {"signal": {"source": "panel_factor", "factor": "ret_28d"}}},
    ]})
    _write(data / "research" / "model_experiments.json", {"experiments": [
        {"record_id": "MX-20261117-01", "status": "PROPOSED", "spec": {"features": {"panel": ["ret_7d", "vol_28d"], "funding": ["funding_7d"], "from_closes": []}}},
        {"record_id": "MX-20261117-02", "status": "WITHDRAWN", "spec": {"features": {"panel": ["ret_28d"], "funding": [], "from_closes": []}}},
    ]})
    merged = sr.factor_uses(sr.strategy_table(data, root=root)["strategies"], data_dir=data)
    assert merged["vol_28d"] == {"models": ["S5-ML", "MX-20261117-01"], "strategies": ["SP-20261117-01"]}
    assert merged["ret_7d"] == {"models": ["MX-20261117-01"], "strategies": []}
    assert merged["ret_28d"] == {"models": ["S5-ML"], "strategies": []}  # declined / withdrawn specs are excluded
