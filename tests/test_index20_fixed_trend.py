"""Fixed index20 trend research: weights, Sunday exits, and the order boundary."""
from __future__ import annotations

import inspect
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.layer7_evolution.research import funding_carry as fc
from sigforge.layer7_evolution.research import index20_fixed_trend as research
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research.trend_following import realized_vol, trend_signal
from tests.conftest import REPO_ROOT, requires_local_data

START = date(2024, 1, 1)


def _closes(n_days: int, *, slope: float = 0.002) -> dict[str, dict[str, float]]:
    closes: dict[str, dict[str, float]] = {}
    for index, symbol in enumerate(research.BASKET):
        price = 50.0 + index
        row: dict[str, float] = {}
        drift = slope if index % 2 == 0 else -slope / 2
        for step in range(n_days):
            price *= 1 + drift
            row[(START + timedelta(days=step)).isoformat()] = price
        closes[symbol] = row
    return closes


def _run(n_days: int = 420, **over: object):
    closes = _closes(n_days)
    end = research.last_monday_with_sunday_on_or_before(START + timedelta(days=n_days - 1))
    return research.run_index20_fixed_trend(closes, {}, start=START, end=end), closes


def test_weights_match_trend_weights_and_the_return_uses_those_weights() -> None:
    result, closes = _run()
    prev: dict[str, float] = {}
    checked = 0
    for row in result["weeks"]:
        if row["exit_status"] != "COMPLETE" or not row["weights"]:
            prev = row["weights"]
            continue
        day = date.fromisoformat(row["day"])
        signal = wb.trend_weights(closes, research.BASKET, day, research.LOOKBACKS)
        again = fc.book_period(signal, prev, closes, {}, day, cost_bps_per_side=wb.COST_BPS_PER_SIDE)
        assert row["weights"] == again["weights"]
        assert row["gross"] == again["gross"]
        assert row["funding"] == again["funding"]
        assert row["cost"] == again["cost"]
        assert row["net"] == again["net"]
        assert row["net"] == pytest.approx(row["gross"] + row["funding"] - row["cost"])
        prev = row["weights"]
        checked += 1
        if checked == 3:
            break
    assert checked == 3


def test_basket_is_the_fixed_index20_members_and_not_u100() -> None:
    result, _ = _run()
    assert result["universe"] == "index20"
    assert result["membership"] == "FIXED_2026_12_PERP_MEMBERS"
    assert result["snapshot_month"] == "2026-12"
    assert result["pit_universe"] is False
    assert tuple(result["members"]) == research.BASKET
    assert "1000PEPEUSDT" in result["members"]
    assert result["universe"] != "u100"
    assert "u100" not in result["members"]


def test_rebalance_days_are_mondays_and_signals_ignore_later_closes() -> None:
    result, closes = _run()
    assert result["weeks"]
    assert all(date.fromisoformat(row["day"]).weekday() == 0 for row in result["weeks"])
    sample = next(row for row in result["weeks"] if row["exit_status"] == "COMPLETE" and row["weights"])
    day = date.fromisoformat(sample["day"])
    before = wb.trend_weights(closes, research.BASKET, day, research.LOOKBACKS)
    monday = day.isoformat()
    closes[research.BASKET[0]][monday] *= 3
    after = wb.trend_weights(closes, research.BASKET, day, research.LOOKBACKS)
    assert after == before
    sunday = (day - timedelta(days=1)).isoformat()
    assert trend_signal(closes[research.BASKET[0]], day, research.LOOKBACKS) is not None
    assert realized_vol(closes[research.BASKET[0]], day) is not None
    assert sunday < monday


def test_complete_weeks_exit_on_sunday_and_a_missing_sunday_is_not_complete() -> None:
    result, closes = _run()
    complete = [row for row in result["weeks"] if row["exit_status"] == "COMPLETE"]
    assert complete
    for row in complete:
        exit_day = date.fromisoformat(row["exit_day"])
        assert exit_day.weekday() == 6
        assert exit_day == date.fromisoformat(row["day"]) + timedelta(days=6)
        for symbol in row["weights"]:
            assert closes[symbol][row["exit_day"]] > 0
    target = complete[len(complete) // 2]
    symbol = next(iter(target["weights"]))
    removed = closes[symbol].pop(target["exit_day"])
    end = date.fromisoformat(result["window"]["end"])
    revised = research.run_index20_fixed_trend(closes, {}, start=START, end=end)
    marked = next(row for row in revised["weeks"] if row["day"] == target["day"])
    assert marked["exit_status"] == "INCOMPLETE_EXIT"
    assert marked["day"] not in {row["day"] for row in revised["weeks"] if row["exit_status"] == "COMPLETE"}
    assert revised["summary"]["weeks"] == result["summary"]["weeks"] - 1
    closes[symbol][target["exit_day"]] = removed


def test_summary_uses_the_saved_weekly_net_once() -> None:
    result, _ = _run()
    complete = [row for row in result["weeks"] if row["exit_status"] == "COMPLETE"]
    assert result["summary"]["weeks"] == len(complete)
    assert result["cost_bps_per_side"] == 8.5 == wb.COST_BPS_PER_SIDE
    assert result["summary"]["mean_weekly"] == pytest.approx(sum(row["net"] for row in complete) / len(complete))
    held = next(row for row in complete if row["weights"])
    assert held["cost"] == pytest.approx(held["turnover"] * 8.5 / 10_000)


def test_funding_is_the_weekly_book_funding_and_is_not_charged_twice() -> None:
    closes = _closes(420)
    end = research.last_monday_with_sunday_on_or_before(START + timedelta(days=419))
    bare = research.run_index20_fixed_trend(closes, {}, start=START, end=end)
    held = next(row for row in bare["weeks"] if row["exit_status"] == "COMPLETE" and row["weights"])
    symbol, weight = next(iter(held["weights"].items()))
    monday = date.fromisoformat(held["day"])
    stamp = int(datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000
    funded = research.run_index20_fixed_trend(closes, {symbol: [(stamp, 0.01)]}, start=START, end=end)
    row = next(item for item in funded["weeks"] if item["day"] == held["day"])
    assert row["funding"] == pytest.approx(-weight * 0.01)
    assert row["net"] == pytest.approx(row["gross"] + row["funding"] - row["cost"])
    assert row["net"] != pytest.approx(held["net"])


def test_result_stays_exploratory_and_cannot_authorize_orders() -> None:
    result, _ = _run()
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["authorizes_orders"] is False
    assert result["run_status"] == "OK"
    assert result["summary"]["weeks"] >= 26
    source = inspect.getsource(research)
    assert "simulation_ledger" not in source
    assert "TradeIntent" not in source
    assert "weekly_rebalance_spine" not in source


def test_changed_inputs_change_the_fingerprint_and_a_repeat_matches() -> None:
    result, closes = _run()
    assert research.inputs_match(result, closes, {})
    again = research.run_index20_fixed_trend(closes, {}, start=START, end=date.fromisoformat(result["window"]["end"]))
    assert again["inputs_sha256"] == result["inputs_sha256"]
    assert [row["weights"] for row in again["weeks"]] == [row["weights"] for row in result["weeks"]]
    day = (START + timedelta(days=30)).isoformat()
    closes[research.BASKET[0]][day] *= 1.5
    assert not research.inputs_match(result, closes, {})
    moved = research.run_index20_fixed_trend(closes, {}, start=START, end=date.fromisoformat(result["window"]["end"]))
    assert moved["inputs_sha256"] != result["inputs_sha256"]


def test_short_window_missing_symbol_and_bad_window_stay_closed() -> None:
    short_end = research.last_monday_with_sunday_on_or_before(START + timedelta(days=200))
    short = research.run_index20_fixed_trend(_closes(200), {}, start=START, end=short_end)
    assert short["run_status"] == "INSUFFICIENT_COMPLETE_WEEKS"
    assert short["authorizes_orders"] is False
    assert short["summary"]["weeks"] < 26
    closes = _closes(420)
    del closes[research.BASKET[-1]]
    end = research.last_monday_with_sunday_on_or_before(START + timedelta(days=419))
    partial = research.run_index20_fixed_trend(closes, {}, start=START, end=end)
    assert research.BASKET[-1] in partial["members"]
    assert all(research.BASKET[-1] not in row["weights"] for row in partial["weeks"])
    assert partial["authorizes_orders"] is False
    with pytest.raises(ValueError, match="end is before start"):
        research.run_index20_fixed_trend(closes, {}, start=end, end=START)
    with pytest.raises(ValueError, match="none of the fixed basket"):
        research.run_index20_fixed_trend({}, {}, start=START, end=end)


def test_written_result_reloads_the_same_weights(tmp_path) -> None:
    result, _ = _run()
    path = tmp_path / "index20_fixed_trend.json"
    research.write_result(result, path)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["authorizes_orders"] is False
    assert loaded["weeks"][0]["weights"] == result["weeks"][0]["weights"]
    assert not path.with_suffix(".json.tmp").exists()


@requires_local_data(
    "data/universe/binance_index20_v1.json",
    "data/research/universe100/perp_daily.db",
    "data/research/universe100/derivatives.db",
)
def test_local_history_has_at_least_26_complete_sunday_weeks() -> None:
    from sigforge.layer7_evolution.research import weekly_research_data as wrd

    result = research.run_from_data_dir(REPO_ROOT / "data")
    assert result["run_status"] == "OK"
    assert result["summary"]["weeks"] >= 26
    assert result["authorizes_orders"] is False
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["universe"] == "index20"
    assert tuple(result["members"]) == research.BASKET
    assert result["sources"]["contract_fingerprint"]
    assert len(result["sources"]["daily_closes_sha256"]) == 64
    end = date.fromisoformat(result["window"]["end"])
    assert end == research.last_monday_with_sunday_on_or_before(date(2026, 11, 28))
    closes = wrd.load_closes(REPO_ROOT / "data")
    funding = wrd.load_funding(REPO_ROOT / "data")
    assert research.inputs_match(result, closes, funding)
    prev: dict[str, float] = {}
    seen = 0
    for row in result["weeks"]:
        day = date.fromisoformat(row["day"])
        assert day.weekday() == 0
        if row["exit_status"] == "COMPLETE":
            assert date.fromisoformat(row["exit_day"]).weekday() == 6
            signal = wb.trend_weights(closes, research.BASKET, day, research.LOOKBACKS)
            again = fc.book_period(signal, prev, closes, funding, day, cost_bps_per_side=wb.COST_BPS_PER_SIDE)
            assert row["weights"] == again["weights"]
            assert row["net"] == again["net"]
            seen += 1
        prev = row["weights"]
    assert seen >= 26
    repeat = research.run_from_data_dir(REPO_ROOT / "data")
    assert repeat["inputs_sha256"] == result["inputs_sha256"]
    assert repeat["summary"]["weeks"] == result["summary"]["weeks"]
