"""Checks of a proposed expression factor (HG-FACTOR-PROPOSAL-1111): coverage, degenerate weeks, similarity to the
library and truncation invariance, from factor values only - no forward return is read."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.layer2_factor import expression_panels as xp
from sigforge.layer2_factor.expression import parse
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.research import factor_proposal_validation as fpv
from sigforge.layer7_evolution.research import weekly_discovery as wd
from tests.conftest import REPO_ROOT

START = date(2026, 1, 1)
DAYS = 320
SYMBOLS = tuple(f"S{i}USDT" for i in range(12))
MEMBERS = {f"2026-{m:02d}": list(SYMBOLS) for m in range(1, 13)}
MOMENTUM = "close / delay(close, 28) - 1"


def _ts(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).isoformat()


def _panel(values: dict[str, list[float]]) -> dict[str, dict[str, float]]:
    """ts -> symbol -> value from per-week lists (one value per symbol)."""
    return {ts: {f"S{i}": v for i, v in enumerate(row)} for ts, row in values.items()}


# --- the measures --------------------------------------------------------------------------------------------------

def test_coverage_counts_the_weeks_with_enough_symbols():
    stamps = [f"2026-01-{d:02d}" for d in (5, 12, 19, 26)]
    panel = _panel({stamps[0]: [1, 2, 3, 4, 5, 6], stamps[1]: [1, 2, 3], stamps[3]: [1, 2, 3, 4, 5]})
    cov = fpv.coverage(panel, stamps)
    assert (cov["weeks_total"], cov["weeks_scored"], cov["median_symbols"]) == (4, 2, 5)
    assert (cov["first_ts"], cov["last_ts"], cov["insufficient"]) == (stamps[0], stamps[3], True)
    assert fpv.coverage({}, stamps)["median_symbols"] is None
    assert not fpv.coverage(_panel({f"w{i:02d}": [1, 2, 3, 4, 5] for i in range(30)}),
                            [f"w{i:02d}" for i in range(30)])["insufficient"]


def test_degenerate_weeks_are_those_where_every_symbol_has_one_value():
    panel = _panel({"a": [1, 1, 1, 1, 1], "b": [1, 2, 3, 4, 5], "c": [7, 7, 7, 7, 7], "d": [3, 3]})
    deg = fpv.degenerate(panel)
    assert (deg["weeks"], deg["of"], deg["rejected"]) == (2, 3, True)  # "d" has too few symbols to count
    assert not fpv.degenerate(_panel({"a": [1, 1, 1, 1, 1], "b": [1, 2, 3, 4, 5]}))["rejected"]  # exactly half
    assert fpv.degenerate({})["share"] is None


def test_similarity_is_the_mean_weekly_rank_correlation_most_similar_first():
    rng = np.random.default_rng(5)
    base = {f"w{k}": list(rng.normal(size=12)) for k in range(8)}
    panel = _panel(base)
    others = {"same": panel, "mirror": _panel({ts: [-v for v in row] for ts, row in base.items()}),
              "noise": _panel({ts: list(rng.normal(size=12)) for ts in base}),
              "thin": _panel({ts: row[:6] for ts, row in base.items()})}
    entries = [{"id": "E-SAME", "factor": "same"}, {"id": "E-MIRROR", "factor": "mirror"},
               {"id": "E-MIRROR-B", "factor": "mirror"}, {"id": "E-NOISE", "factor": "noise"},
               {"id": "E-THIN", "factor": "thin"}, {"id": "E-ABSENT", "factor": "absent"}]
    sim = fpv.similarity(panel, others, entries)
    by_factor = {row["factor"]: row for row in sim["rows"]}
    assert by_factor["same"]["correlation"] == pytest.approx(1.0) and by_factor["mirror"]["correlation"] == pytest.approx(-1.0)
    assert by_factor["mirror"]["entries"] == ["E-MIRROR", "E-MIRROR-B"] and by_factor["same"]["weeks"] == 8
    assert by_factor["thin"]["correlation"] is None and by_factor["thin"]["weeks"] == 0  # fewer than 10 common symbols
    assert by_factor["absent"]["correlation"] is None
    assert {row["factor"] for row in sim["rows"][:2]} == {"same", "mirror"} and sim["rows"][2]["factor"] == "noise"
    assert sim["compared"] == 5 and sim["max_abs"] == pytest.approx(1.0)


def _report(**parts):
    base = {"coverage": {"weeks_scored": 40, "insufficient": False}, "degenerate": {"rejected": False},
            "similarity": {"max_abs": 0.2, "rows": [{"factor": "f", "entries": ["E"], "correlation": 0.2}]},
            "truncation": {"identical": True}, "problems": [], "warnings": []}
    base.update(parts)
    return fpv.judge(base)


@pytest.mark.parametrize("parts, problems, warnings", [
    ({}, [], []),
    ({"coverage": {"weeks_scored": 0, "insufficient": True}}, ["NO_VALUES"], []),
    ({"coverage": {"weeks_scored": 12, "insufficient": True}}, [], ["FEW_WEEKS"]),
    ({"degenerate": {"rejected": True, "weeks": 9, "of": 10}}, ["DEGENERATE"], []),
    ({"similarity": {"max_abs": 0.98, "rows": [{"factor": "f", "entries": ["E"], "correlation": -0.98}]}},
     ["TOO_SIMILAR"], []),
    ({"similarity": {"max_abs": 0.7, "rows": [{"factor": "f", "entries": ["E"], "correlation": 0.7}]}}, [], ["SIMILAR"]),
    ({"similarity": {"max_abs": 0.6999, "rows": [{"factor": "f", "entries": ["E"], "correlation": 0.6999}]}}, [], []),
    ({"similarity": {"max_abs": None, "rows": []}}, [], []),
    ({"truncation": {"identical": False}}, ["TRUNCATION_MISMATCH"], []),
    ({"truncation": {"identical": None}}, [], []),
])
def test_the_verdict_follows_fixed_thresholds(parts, problems, warnings):
    report = _report(**parts)
    assert [p["code"] for p in report["problems"]] == problems
    assert [w["code"] for w in report["warnings"]] == warnings
    assert (fpv.REJECT_ABOVE, fpv.WARN_ABOVE, fpv.MIN_WEEKS, fpv.DEGENERATE_SHARE) == (0.98, 0.7, 30, 0.5)


# --- on research data ------------------------------------------------------------------------------------------------

def _research(tmp_path: Path, monkeypatch, *, library_entries=None) -> tuple[Path, Path]:
    """A data dir with daily tables, the universe contract and a weekly panel, and a repository root with a library."""
    data, root = tmp_path / "data", tmp_path / "repo"
    tables = data / "research" / "universe100"
    tables.mkdir(parents=True)
    rng = np.random.default_rng(11)
    with closing(sqlite3.connect(tables / "perp_daily.db")) as conn, conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        for j, sym in enumerate(SYMBOLS):
            price = 50.0 + 10 * j
            for i in range(DAYS):
                price *= float(np.exp(rng.normal(0, 0.03)))
                conn.execute("INSERT INTO daily_bars VALUES (?, ?, ?, ?)",
                             (sym, (START + timedelta(days=i)).isoformat(), price, 1e6 * (j + 1) * (1 + rng.random())))
    with closing(sqlite3.connect(tables / "derivatives.db")) as conn, conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, rate REAL)")
        conn.execute("CREATE TABLE metrics_1d (symbol TEXT, day TEXT, oi_value_close REAL, oi_value_mean REAL, "
                     "toptrader_ls_mean REAL, long_short_mean REAL, taker_ratio_mean REAL, rows INTEGER)")
        for sym in SYMBOLS:
            for i in range(DAYS):
                day = START + timedelta(days=i)
                conn.execute("INSERT INTO metrics_1d VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (sym, day.isoformat(), float(1e7 * np.exp(rng.normal())), 1e7, 1.5, 2.0, 1.0, 288))
    contract = data / "universe" / "binance_perp_index100_v1.json"
    contract.parent.mkdir(parents=True)
    contract.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(fpv, "load_index_contract", lambda path: object())
    monkeypatch.setattr(fpv, "research_members", lambda contract: MEMBERS)

    first = START + timedelta(days=(7 - START.weekday()) % 7)
    mondays = [_ts(first + timedelta(days=7 * k)) for k in range((DAYS - 7) // 7)]
    inputs = xp.load_inputs(data, MEMBERS, end=START + timedelta(days=DAYS - 1), names=("close",))
    grid = xp.factor_panel(parse("close / delay(close, 1) - 1"), inputs, mondays)
    momentum = xp.factor_panel(parse(MOMENTUM), inputs, mondays)
    rows = [(ts, "binance", sym, fid, value, "slow") for fid, panel in (("ret_1d", grid), ("ret_28d", momentum))
            for ts, by_sym in panel.items() for sym, value in by_sym.items()]
    db = tables / "factor_panel_u100_1w.db"
    FactorPanelStore(db).upsert_many(factor_rows=rows, forward_rows=[])
    import gc
    gc.collect()  # FactorPanelStore keeps its connection until collected
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("DROP TABLE forward_returns")  # the checks never need it

    (root / wd.LIBRARY_PATH.parent).mkdir(parents=True)
    (root / wd.LITERATURE_PATH.parent).mkdir(parents=True)
    shutil.copy(REPO_ROOT / wd.LITERATURE_PATH, root / wd.LITERATURE_PATH)
    entries = library_entries or [{"id": "MOM-28D-1W", "factor": "ret_28d", "family": "price", "panel": "1w",
                                   "direction": "long", "rationale": "momentum",
                                   "reference": {"literature": "liu-tsyvinski-wu-2022"}}]
    (root / wd.LIBRARY_PATH).write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return data, root


def test_a_new_expression_gets_a_full_report_without_a_return_table(tmp_path, monkeypatch):
    data, root = _research(tmp_path, monkeypatch)
    report = fpv.validate(data, "ts_std(log(close / delay(close, 1)), 10)", root=root)
    assert report["problems"] == [] and report["note"] == fpv.NOTE
    assert report["static"]["family"] == "price" and report["static"]["lookback_days"] == 11
    assert report["static"]["window_start"] == "2021-01-04"
    cov = report["coverage"]
    assert cov["weeks_total"] >= 40 and cov["weeks_scored"] == cov["weeks_total"] - 1  # the first Monday has 4 days
    assert cov["median_symbols"] == 12 and not cov["insufficient"]
    assert report["degenerate"]["weeks"] == 0
    [row] = report["similarity"]["rows"]
    assert row["factor"] == "ret_28d" and row["entries"] == ["MOM-28D-1W"] and abs(row["correlation"]) < 0.7
    assert report["truncation"]["identical"] is True and len(report["truncation"]["cuts"]) == 3


@pytest.mark.parametrize("text, sign", [(MOMENTUM, 1.0), (f"-({MOMENTUM})", -1.0), ("delay(close, 28) / close", -1.0)])
def test_a_factor_already_in_the_library_is_rejected_in_either_direction(tmp_path, monkeypatch, text, sign):
    data, root = _research(tmp_path, monkeypatch)
    report = fpv.validate(data, text, root=root)
    assert [p["code"] for p in report["problems"]] == ["TOO_SIMILAR"]
    assert report["similarity"]["rows"][0]["correlation"] == pytest.approx(sign)
    assert "MOM-28D-1W" in report["problems"][0]["message"]


def test_a_constant_expression_is_degenerate_and_a_bad_one_is_reported_with_its_code(tmp_path, monkeypatch):
    data, root = _research(tmp_path, monkeypatch)
    assert [p["code"] for p in fpv.validate(data, "close - close", root=root)["problems"]] == ["DEGENERATE"]
    bad = fpv.validate(data, "delay(close, -1)", root=root)
    assert bad["static"] is None and bad["coverage"] is None and [p["code"] for p in bad["problems"]] == ["BAD_ARGUMENT"]
    assert [p["code"] for p in fpv.validate(data, "close", set_version="v9", root=root)["problems"]] == ["UNKNOWN_SET"]


def test_a_derivative_expression_is_judged_on_its_own_window(tmp_path, monkeypatch):
    data, root = _research(tmp_path, monkeypatch)
    report = fpv.validate(data, "log(oi_value / delay(oi_value, 7))", root=root)
    assert report["static"]["family"] == "derivative_metrics" and report["static"]["window_start"] == "2025-11-04"
    assert report["problems"] == [] and report["coverage"]["weeks_scored"] >= 40


def test_an_approved_expression_entry_not_yet_in_the_panel_still_counts_for_similarity(tmp_path, monkeypatch):
    parsed = parse("ts_std(log(close / delay(close, 1)), 10)")
    entry = {"id": "X-VOL-10D-1W", "factor": "x_vol_10d", "family": "price", "panel": "1w", "direction": "short",
             "expression": parsed.canonical, "expression_set": "v1", "expression_sha256": parsed.sha256,
             "families": ["price"], "lookback_days": parsed.lookback_days, "rationale": "short-window volatility",
             "reference": {"literature": "frazzini-pedersen-2014"}}
    data, root = _research(tmp_path, monkeypatch, library_entries=[entry])
    report = fpv.validate(data, "ts_std(log(close / delay(close, 1)), 10) * 2", root=root)
    assert [p["code"] for p in report["problems"]] == ["TOO_SIMILAR"]  # computed from the expression, not the panel
    assert report["similarity"]["rows"][0]["entries"] == ["X-VOL-10D-1W"]


def test_missing_research_data_is_unavailable_not_a_verdict(tmp_path, monkeypatch):
    data, root = _research(tmp_path, monkeypatch)
    (data / "research" / "universe100" / "factor_panel_u100_1w.db").unlink()
    with pytest.raises(fpv.ValidationUnavailable, match="missing"):
        fpv.validate(data, "close", root=root)


def test_a_look_ahead_in_the_code_would_be_caught_by_the_truncation_check(tmp_path, monkeypatch):
    data, _ = _research(tmp_path, monkeypatch)
    inputs = xp.load_inputs(data, MEMBERS, end=START + timedelta(days=DAYS - 1), names=("close",))
    parsed = parse("close")
    assert fpv.truncation(parsed, inputs, xp.evaluate_inputs(parsed, inputs))["identical"] is True

    def whole_sample_demeaned(parsed, inputs, *, rows=None):  # reads every row it is given, later ones included
        close = inputs.data["close"][:rows]
        return close - np.nanmean(close, axis=0)

    monkeypatch.setattr(xp, "evaluate_inputs", whole_sample_demeaned)
    result = fpv.truncation(parsed, inputs, whole_sample_demeaned(parsed, inputs))
    assert result["identical"] is False and not any(c["identical"] for c in result["cuts"])
    empty = np.full((len(inputs.days), len(inputs.symbols)), np.nan)
    assert fpv.truncation(parsed, inputs, empty) == {"cuts": [], "identical": None}


def _script():
    spec = importlib.util.spec_from_file_location("factor_proposal_script",
                                                  REPO_ROOT / "scripts" / "research" / "factor_proposal.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_command_prints_the_report_and_says_when_it_cannot_run(tmp_path, capsys):
    script = _script()
    assert script.main(["validate", "--expression", "close.real", "--data-dir", str(tmp_path)]) == 0
    assert [p["code"] for p in json.loads(capsys.readouterr().out)["problems"]] == ["NOT_ALLOWED"]
    assert script.main(["validate", "--expression", "close", "--data-dir", str(tmp_path)]) == 2  # no research data
    assert "missing" in json.loads(capsys.readouterr().out)["unavailable"]
