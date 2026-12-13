"""Offline regressions for the audit B3 cases and statistical eligibility."""
from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from statistics import NormalDist, stdev

import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_diagnostics_view as view
from sigforge.application import research_runs as runs
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
from sigforge.layer7_evolution.research.pbo import probability_of_backtest_overfitting
from sigforge.layer7_evolution.research.validation_diagnostics import (
    DEFAULT_LEDGER_RELPATH,
    compute_dsr_diagnostic,
    compute_pbo_diagnostic,
    evaluate_multi_config_pbo,
    trial_count_from_ledger,
)


def _result(rid, shape="weeks", start=0):
    rng = random.Random(rid)
    spec = {"cost_bps_per_side": 8.5, "entry_z": 1 if rid == "A" else 2}
    rows = []
    for i in range(start, start + 32):
        net = rng.uniform(-0.02, 0.02)
        if shape == "weeks":
            kind = "strategy_spec"
            spec = {"engine": "weekly_backtest/1", "universe": "u100", "data_family": "price",
                    "rule": {"kind": "trend_sign", "lookbacks_days": [7 if rid == "A" else 28]},
                    "cost_bps_per_side": 8.5}
            rows.append({"day": str(date(2019, 1, 7) + timedelta(weeks=i)), "net": net})
        elif shape == "periods":
            kind = "stat_arb_pair"
            spec.update(engine="stat_arb_pairs/1", bar_hours=1, symbol_y="Y", symbol_x="X", funding_modeled=False)
            rows.append({"ts_ms": i * 3600000, "next_ts_ms": (i + 1) * 3600000, "net": net})
        else:
            kind = "intraday_spec"
            spec = {"engine": "intraday_backtest/1", "symbol": "BTCUSDT", "exec_timeframe_minutes": 15,
                    "strategy_id": "trend", "params": {"length": 7 if rid == "A" else 28},
                    "bar_source": "archive", "risk": {"initial_equity": 1000},
                    "instrument": {"commission_bps": 4, "slippage_bps": 2, "funding_bps_per_8h": 0}}
            day = date(2022, 1, 1) + timedelta(days=i)
            rows.append({"date": str(day), "utc_day": (day - date(1970, 1, 1)).days, "net_pnl": net * 1000})
    return {"kind": kind, "record_id": rid, "spec": spec, "spec_sha256": ra.spec_sha256(spec),
            "stat_kind": "EXPLORATORY", "summary": {"initial_equity": 1000}, shape: rows}


def _save(root, *results):
    for res in results:
        directory = runs.run_dir(root, res["record_id"])
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "result.json").write_text(json.dumps(res), encoding="utf-8")


def _rejected(d):
    assert d["status"] == "NOT_EVALUABLE" and d["reason"]
    assert d["pbo"] is None and d["authorizes_orders"] is False


@pytest.mark.parametrize("shape", ["daily_pnl", "periods"])
def test_audit_b3_mixed_clock(tmp_path, shape):
    _save(tmp_path, _result("A"), _result("B", shape))
    d = view.pbo_diagnostics_view(tmp_path, record_ids=["A", "B"], n_blocks=4)
    _rejected(d)
    assert d["aligned_periods"] == 0


@pytest.mark.parametrize("shape", ["weeks", "daily_pnl", "periods"])
def test_same_clock_uses_actual_intersection(tmp_path, shape):
    a, b = _result("A", shape), _result("B", shape, 3)
    if shape == "weeks":
        b[shape][0]["day"] += "T08:00:00+08:00"
    _save(tmp_path, a, b)
    d = ra.evaluate_pbo_for_records(tmp_path, ["B", "A"], n_blocks=4)
    assert d["status"] == "EVALUATED"
    assert d["aligned_periods"] == 29

    def returns(rows):
        equity = 1000
        for row in rows:
            if shape == "daily_pnl":
                yield row["net_pnl"] / equity
                equity += row["net_pnl"]
            else:
                yield row["net"]
    expected = list(zip(list(returns(a[shape]))[3:], list(returns(b[shape]))[:29], strict=True))
    assert d["pbo"] == probability_of_backtest_overfitting(expected, n_blocks=4).pbo
    _save(tmp_path, _result("B", shape, 100))
    _rejected(ra.evaluate_pbo_for_records(tmp_path, ["A", "B"], n_blocks=4))


@pytest.mark.parametrize("problem", ["duplicate", "missing", "nan", "cost", "universe", "bad_id", "failed",
                                     "foreign", "spec", "no_key", "gap", "duplicate_config"])
def test_bad_record_invalidates_entire_selection(tmp_path, problem):
    a, b = _result("A"), _result("B")
    if problem == "duplicate":
        b["weeks"][1]["day"] = b["weeks"][0]["day"]
    elif problem == "nan":
        b["weeks"][0]["net"] = math.nan
    elif problem in ("cost", "universe"):
        b["spec"]["cost_bps_per_side" if problem == "cost" else "universe"] = 10 if problem == "cost" else "u20"
        b["spec_sha256"] = ra.spec_sha256(b["spec"])
    elif problem == "foreign":
        b["stat_kind"] = "CONFIRMATORY"
    elif problem == "spec":
        del b["spec"]
    elif problem == "no_key":
        del b["weeks"][3]["day"]
    elif problem == "gap":
        del b["weeks"][3]
    elif problem == "duplicate_config":
        b["spec"] = a["spec"]
        b["spec_sha256"] = a["spec_sha256"]
    _save(tmp_path, a, b)
    if problem == "failed":
        runs.write_status(runs.run_dir(tmp_path, "B"), state=runs.FAILED)
    ids = ["A", "B"] + {"missing": ["C"], "bad_id": ["B"]}.get(problem, [])
    _rejected(ra.evaluate_pbo_for_records(tmp_path, ids, n_blocks=4))
    if problem == "cost":
        _rejected(view.pbo_diagnostics_view(tmp_path))
        _rejected(view.diagnostics_overview_view(tmp_path)["pbo_summary"])


def test_dont_align_on_start_alone_or_invent_equity(tmp_path):
    for shape, key, val in [("periods", "next_ts_ms", 42), ("daily_pnl", "utc_day", 1),
                            ("daily_pnl", "net_pnl", -1001)]:
        b = _result("B", shape)
        b[shape][0][key] = val
        _save(tmp_path, _result("A", shape), b)
        _rejected(ra.evaluate_pbo_for_records(tmp_path, ["A", "B"], n_blocks=4))


@pytest.mark.parametrize("field", ["universe", "data_family"])
def test_unidentified_family_is_not_comparable(tmp_path, field):
    records = [_result(rid) for rid in ("A", "B")]
    for record in records:
        record["spec"][field] = None
        record["spec_sha256"] = ra.spec_sha256(record["spec"])
    _save(tmp_path, *records)
    _rejected(view.pbo_diagnostics_view(tmp_path))


def test_unidentified_ledger_rows_are_not_silently_excluded(tmp_path):
    path = tmp_path / DEFAULT_LEDGER_RELPATH
    for rid, params in [("x", {"kind": "strategy_spec"}), ("y", {})]:
        append_exploration(ExplorationRecord(rid, rid, "2026-01-01", "test", "FAILED", 1, params), path)
    assert trial_count_from_ledger(tmp_path, kind="strategy_spec", record_id="current") is None


def test_cscv_math_and_ties():
    # The best in each half loses the other half (r=1 of 2).
    matrix = [[1, -1], [2, -2], [-1, 1], [-2, 2]]
    res = probability_of_backtest_overfitting(matrix, n_blocks=2)
    assert res.pbo == 1 and res.logits == pytest.approx([-math.log(2)] * 2)
    matrix[0:2] = [[1, 1], [2, 2]]
    assert probability_of_backtest_overfitting(matrix, n_blocks=2) == probability_of_backtest_overfitting(
        [row[::-1] for row in matrix], n_blocks=2)
    _rejected(compute_pbo_diagnostic([[1, 2]] * 8, n_blocks=4))
    _rejected(evaluate_multi_config_pbo({"a": range(8), "b": range(10)}, n_blocks=4))
    _rejected(compute_pbo_diagnostic([[i, math.inf] for i in range(8)], n_blocks=4))


def test_cscv_tail_and_budget(monkeypatch):
    rows = [[i, -i] for i in range(1, 34)]
    before = probability_of_backtest_overfitting(rows, n_blocks=4)
    rows[-1] = [-10000, 10000]
    assert probability_of_backtest_overfitting(rows, n_blocks=4) != before
    monkeypatch.setattr("sigforge.layer7_evolution.research.pbo.combinations",
                        lambda *_: pytest.fail("must reject before enumeration"))
    _rejected(compute_pbo_diagnostic(rows, n_blocks=32))


def test_same_kind_ledger_counts_failures_rejects_duplicate_or_corrupt(tmp_path):
    path = tmp_path / DEFAULT_LEDGER_RELPATH

    def count():
        return trial_count_from_ledger(tmp_path, kind="strategy_spec", record_id="current")
    assert count() is None
    for rid, kind, n in [("x", "intraday_spec", 20), ("y", "strategy_spec", 3)]:
        rec = ExplorationRecord(rid, rid, "2026-01-01", "test", "FAILED", n, {"kind": kind})
        append_exploration(rec, path)
    assert count() == 4
    assert trial_count_from_ledger(tmp_path, kind="strategy_spec", record_id="y") is None
    valid = path.read_text()
    append_exploration(rec, path)
    assert count() is None
    for invalid in ["", "null", "[]", "{", valid.replace("FAILED", "SUCCESS"), valid.replace('"tests_conducted": 3', '"tests_conducted": 0')]:
        path.write_text(invalid)
        assert count() is None


@pytest.mark.parametrize("trials", [None, 0, -1, True, 2.7])
def test_unknown_trials_are_not_a_single_trial(trials):
    diag = compute_dsr_diagnostic([0.01, -0.02, 0.03], number_of_trials=trials)
    assert diag["status"] == "NOT_EVALUABLE"
    assert diag["deflated_sharpe_ratio"] is diag["is_statistically_significant"] is None


def test_dsr_per_period_reference():
    xs = [-0.01, 0.01, 0.03]
    sr = 0.01 / stdev(xs)
    sigma = math.sqrt((1 + (1.5 - 1) / 4 * sr ** 2) / 2)
    actual = compute_dsr_diagnostic(xs, number_of_trials=1)
    assert actual["observed_sharpe"] == pytest.approx(sr)
    assert actual["deflated_sharpe_ratio"] == pytest.approx(NormalDist().cdf(sr / sigma))
    assert actual["trial_count_source"] == "CALLER_DECLARED"

