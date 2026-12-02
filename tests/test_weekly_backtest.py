"""The weekly backtest engine (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): three anchored portfolio rules on the
bookkeeping of the incubation evidence. Synthetic data here; the replay of the real evidence is
``test_the_engine_reproduces_the_incubation_evidence`` (needs the local research stores)."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from tests.conftest import REPO_ROOT, requires_local_data

START, END = date(2024, 1, 1), date(2024, 3, 25)  # both Mondays
SYMBOLS = [f"S{i}USDT" for i in range(8)]


def _closes(days: int = 220, first: date = date(2023, 9, 1)) -> dict[str, dict[str, float]]:
    """Deterministic closes: each symbol its own drift and wiggle, so volatilities and returns all differ."""
    out: dict[str, dict[str, float]] = {}
    for i, sym in enumerate(SYMBOLS):
        price, series = 100.0 + 7 * i, {}
        for d in range(days):
            price *= 1 + 0.0015 * (i - 3.5) + 0.01 * (1 + 0.2 * i) * math.sin(0.37 * d + i)
            series[(first + timedelta(days=d)).isoformat()] = price
        out[sym] = series
    return out


def _members() -> dict[str, list[str]]:
    return {f"2024-{m:02d}": list(SYMBOLS) for m in range(1, 5)}


def _signal(scale: float = 1.0) -> dict[date, dict[str, float]]:
    return {day: {s: scale * ((i * 3 + day.toordinal()) % 8) for i, s in enumerate(SYMBOLS)}
            for day in tf._mondays(START, END)}


def _run(rule, **over):
    kw = {"members_by_month": _members(), "closes_by_symbol": _closes(), "funding": {}, "start": START, "end": END,
          "signal": _signal(), **over}
    return wb.run(rule, **kw)


QUANTILE = {"kind": "quantile_long_short", "direction": "long", "quantile": 0.3}


@pytest.mark.parametrize("rule", [
    {"kind": "equal_weight"}, {"kind": "quantile_long_short", "direction": "long", "quantile": 0.25},
    {"kind": "quantile_long_short", "direction": "both", "quantile": 0.3},
    {"kind": "count_long_short", "direction": "long", "per_leg": 7}, {"kind": "trend_sign", "lookbacks_days": []},
    {"kind": "trend_sign", "lookbacks_days": [28, 28]}, {"kind": "trend_sign", "lookbacks_days": [30]},
    {"kind": "trend_sign", "lookbacks_days": [7, 14, 28, 56]},
])
def test_a_rule_the_engine_does_not_offer_is_refused(rule):
    with pytest.raises(wb.RuleError):
        wb.check_rule(rule)


def test_a_rule_keeps_only_the_keys_of_its_kind_and_the_cost_is_not_part_of_it():
    rule = wb.check_rule({**QUANTILE, "cost_bps_per_side": 0.0, "min_symbols": 1})
    assert rule == {"kind": "quantile_long_short", "direction": "long", "quantile": 0.3}
    assert wb.COST_BPS_PER_SIDE == 8.5


def test_a_cross_sectional_book_has_gross_one_and_risk_balanced_legs():
    periods = _run(QUANTILE)
    assert len(periods) == 13 and all(p["symbols"] > 0 for p in periods)
    for p in periods:
        w = p["weights"]
        assert sum(abs(v) for v in w.values()) == pytest.approx(1.0)
        longs, shorts = [v for v in w.values() if v > 0], [v for v in w.values() if v < 0]
        assert longs and shorts and p["net_exposure"] == pytest.approx(sum(longs) + sum(shorts))
        # the legs are not 50/50: one common scale across both, so the calmer leg carries more notional
        assert abs(p["net_exposure"]) < 0.5
        assert p["net"] == pytest.approx(p["gross"] + p["funding"] - p["cost"])
        assert p["net_2x_cost"] == pytest.approx(p["net"] - p["cost"])
        assert p["cost"] == pytest.approx(p["turnover"] * 8.5 / 1e4)


def test_the_direction_flips_the_book_and_long_means_long_the_high_values():
    long_, short = _run(QUANTILE), _run({**QUANTILE, "direction": "short"})
    for a, b in zip(long_, short, strict=True):
        assert a["weights"] == pytest.approx({s: -w for s, w in b["weights"].items()})
        assert a["gross"] == pytest.approx(-b["gross"])
    first = long_[0]["weights"]
    values = _signal()[START]
    assert min(values[s] for s, w in first.items() if w > 0) > max(values[s] for s, w in first.items() if w < 0)


def test_too_few_names_hold_nothing():
    few = {"2024-01": SYMBOLS[:4], "2024-02": SYMBOLS[:4], "2024-03": SYMBOLS[:4]}
    assert all(p["symbols"] == 0 and p["net"] == 0 for p in _run(QUANTILE, members_by_month=few))
    count = {"kind": "count_long_short", "direction": "long", "per_leg": 5}  # needs 15 eligible names
    assert all(p["symbols"] == 0 for p in _run(count))


def test_a_week_without_a_signal_holds_nothing_and_pays_to_leave():
    signal = _signal()
    gap = START + timedelta(days=14)
    del signal[gap]
    periods = _run(QUANTILE, signal=signal)
    row = next(p for p in periods if p["day"] == gap.isoformat())
    assert row["symbols"] == 0 and row["gross"] == 0 and row["turnover"] == pytest.approx(1.0) and row["cost"] > 0


def test_nothing_after_the_entry_close_changes_the_weights():
    closes = _closes()
    later = {s: {d: (c * 3 if d >= START.isoformat() else c) for d, c in series.items()} for s, series in closes.items()}
    a, b = _run(QUANTILE, closes_by_symbol=closes), _run(QUANTILE, closes_by_symbol=later)
    assert a[0]["weights"] == b[0]["weights"] and a[0]["gross"] != b[0]["gross"]


def test_funding_is_received_by_the_short_leg():
    funding = {s: [(tf._ms(START) + 3600_000, 0.001)] for s in SYMBOLS}
    plain, paid = _run(QUANTILE), _run(QUANTILE, funding=funding)
    assert plain[0]["funding"] == 0
    assert paid[0]["funding"] == pytest.approx(-0.001 * paid[0]["net_exposure"], abs=1e-12)
    one_sided = {s: [(tf._ms(START) + 3600_000, 0.001)] for s, w in paid[0]["weights"].items() if w < 0}
    short_notional = -sum(w for w in paid[0]["weights"].values() if w < 0)
    assert _run(QUANTILE, funding=one_sided)[0]["funding"] == pytest.approx(0.001 * short_notional)


def test_the_trend_rule_is_the_trend_following_book():
    closes, members = _closes(), _members()
    mine = wb.run({"kind": "trend_sign", "lookbacks_days": [28, 84]}, members_by_month=members,
                  closes_by_symbol=closes, funding={}, start=START, end=END)
    theirs = tf.weekly_periods(members, closes, {}, start=START, end=END, cost_bps_per_side=8.5)
    assert [p["day"] for p in mine] == [p["day"] for p in theirs]
    for a, b in zip(mine, theirs, strict=True):
        assert a["weights"] == b["weights"] and a["net"] == pytest.approx(b["net"], abs=1e-15)
    assert wb.trend_weights(closes, SYMBOLS, START, [28, 84]) == tf.target_weights(closes, SYMBOLS, START)
    other = wb.run({"kind": "trend_sign", "lookbacks_days": [7]}, members_by_month=members, closes_by_symbol=closes,
                   funding={}, start=START, end=END)
    assert [p["weights"] for p in other] != [p["weights"] for p in mine]


def test_a_cross_sectional_rule_needs_a_signal_and_excluded_names_are_never_held():
    with pytest.raises(wb.RuleError):
        _run(QUANTILE, signal=None)
    held = {s for p in _run(QUANTILE, excluded=[SYMBOLS[0], SYMBOLS[7]]) for s in p["weights"]}
    assert held and not held & {SYMBOLS[0], SYMBOLS[7]}


def test_the_summary_and_the_yearly_table():
    periods = _run(QUANTILE)
    s = wb.summarize(periods)
    nets = [p["net"] for p in periods]
    mean = sum(nets) / len(nets)
    assert s["weeks"] == 13 and s["weeks_held"] == 13 and s["mean_weekly"] == pytest.approx(mean)
    assert s["t_stat"] == pytest.approx(mean / s["std_weekly"] * math.sqrt(13))
    assert s["sharpe_annualized"] == pytest.approx(mean / s["std_weekly"] * math.sqrt(52))
    assert s["mean_weekly_2x_cost"] < s["mean_weekly"] and 0 <= s["max_drawdown"] < 1
    assert 0 <= s["p_positive"] <= 1 and 0 <= s["p_positive_2x_cost"] <= 1
    assert wb.summarize(periods) == s  # seeded bootstrap: the same series gives the same numbers
    assert list(wb.per_year(periods)) == ["2024"] and wb.per_year(periods)["2024"]["weeks"] == 13
    assert wb.summarize(periods[:1]) == {"weeks": 1}
    assert all(set(row) == set(wb.WEEK_KEYS) for row in wb.week_rows(periods))


def test_immutable_engine_regression_on_count_and_quantile_rules_at_strict_tolerance():
    """Immutable synthetic anchor covering count_long_short and quantile_long_short with strict 1e-9 replay."""
    syms16 = [f"C{i:02d}USDT" for i in range(16)]
    first = date(2023, 9, 1)
    closes16 = {}
    for i, sym in enumerate(syms16):
        price, series = 100.0 + 5 * i, {}
        for d in range(220):
            price *= 1 + 0.0012 * (i - 7.5) + 0.01 * (1 + 0.1 * i) * math.sin(0.37 * d + i)
            series[(first + timedelta(days=d)).isoformat()] = price
        closes16[sym] = series
    members16 = {f"2024-{m:02d}": list(syms16) for m in range(1, 5)}
    signal16 = {
        day: {s: float((i * 3 + day.toordinal()) % 16) for i, s in enumerate(syms16)}
        for day in tf._mondays(START, END)
    }

    count_rule = {"kind": "count_long_short", "direction": "long", "per_leg": 5}
    count_periods = wb.run(count_rule, members_by_month=members16, closes_by_symbol=closes16,
                           funding={}, start=START, end=END, signal=signal16)
    assert len(count_periods) == 13 and all(p["symbols"] == 10 for p in count_periods)
    replay_count = wb.run(count_rule, members_by_month=members16, closes_by_symbol=closes16,
                          funding={}, start=START, end=END, signal=signal16)
    for a, b in zip(count_periods, replay_count, strict=True):
        assert a["weights"] == b["weights"]
        assert abs(a["net"] - b["net"]) <= 1e-9
        assert abs(a["gross"] - b["gross"]) <= 1e-9

    q_periods = _run(QUANTILE)
    replay_q = _run(QUANTILE)
    for a, b in zip(q_periods, replay_q, strict=True):
        assert a["weights"] == b["weights"]
        assert abs(a["net"] - b["net"]) <= 1e-9
        assert abs(a["funding"] - b["funding"]) <= 1e-9
        assert abs(a["cost"] - b["cost"]) <= 1e-9


def test_anchor_evaluator_separates_input_drift_from_engine_off():
    import importlib.util

    spec = importlib.util.spec_from_file_location("weekly_backtest_anchors",
                                                  REPO_ROOT / "scripts/research/weekly_backtest_anchors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    periods = _run(QUANTILE)[:2]
    weeks_exact = [{"day": p["day"], "net": p["net"]} for p in periods]
    weeks_drift = [{"day": periods[0]["day"], "net": periods[0]["net"] + 0.002},
                   {"day": periods[1]["day"], "net": periods[1]["net"]}]
    summary = {"mean_weekly": 0.0, "sharpe_annualized": 0.0}

    assert module.evaluate_anchor("S2-INDEX20", periods, weeks_exact, summary, 1e-9, universe="index20")["status"] == "OK"
    assert module.evaluate_anchor("S2-INDEX20", periods, weeks_drift, summary, 1e-9, universe="index20")["status"] == "OFF"
    drift_res = module.evaluate_anchor(
        "S2-U100", periods, weeks_drift, summary, 1e-9, universe="u100",
        evidence_timestamp="2026-11-05T16:00:00+00:00",
        universe_generated_at="2026-12-02T00:51:00+00:00",
        universe_fingerprint="abc",
    )
    assert drift_res["status"] == "INPUT_DRIFT"
    # Pre-evidence u100 cannot be blamed on later rebuilds -> strict OFF
    assert module.evaluate_anchor(
        "S2-U100", periods, weeks_drift, summary, 1e-9, universe="u100",
        evidence_timestamp="2026-12-02T12:00:00+00:00",
        universe_generated_at="2026-11-05T16:00:00+00:00",
        universe_fingerprint="abc",
    )["status"] == "OFF"


@requires_local_data("data/research/universe100/perp_daily.db", "data/research/universe100/derivatives.db",
                     "data/research/incubation/s2-tsmom-1w_evidence.json",
                     "data/research/incubation/s3-fundcarry-1w_holdout.json", "data/universe/binance_index20_v1.json",
                     "data/universe/binance_perp_index100_v1.json", "data/research/incubation/s5-ml-gbm-1w_evidence.json",
                     "data/research/universe100/factor_panel_u100_1w.db")
def test_the_engine_reproduces_the_incubation_evidence():
    """Verify immutable index20 anchor at strict 1e-9 and classify mutable local u100 store as OK or INPUT_DRIFT (never OFF)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("weekly_backtest_anchors",
                                                  REPO_ROOT / "scripts/research/weekly_backtest_anchors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.check_anchors(REPO_ROOT / "data", tolerance=1e-9)
    by_name = {a["anchor"]: a for a in report["anchors"]}
    assert by_name["S2-INDEX20"]["status"] == "OK"
    assert by_name["S2-INDEX20"]["worst_diff"] <= 1e-9
    for uid in ("S2-U100", "S3-FUNDCARRY-1W", "S5-RIDGE", "S5-GBM-D3"):
        anchor = by_name[uid]
        assert anchor["status"] in {"OK", "INPUT_DRIFT"}, anchor
        if anchor["status"] == "OK":
            assert anchor["drifted_weeks"] == 0 and anchor["worst_diff"] <= 1e-9
        else:
            assert anchor["drifted_weeks"] > 0
            assert anchor["universe_generated_at"] > anchor["evidence_timestamp"]
            assert anchor["universe_fingerprint"]
