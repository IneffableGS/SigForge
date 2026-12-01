"""Monthly index20 trend research: membership, economic weeks, and the order boundary."""
from __future__ import annotations

import inspect
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.layer7_evolution.research import funding_carry as fc
from sigforge.layer7_evolution.research import index20_pit_trend as research
from sigforge.layer7_evolution.research import weekly_backtest as wb
from tests.conftest import REPO_ROOT, requires_local_data

START = date(2024, 1, 1)
HISTORY = date(2023, 6, 1)
UP = "UPUSDT"
DOWN = "DOWNUSDT"
LATER = "LATERUSDT"
DECEMBER = "DECEMBERUSDT"


def _closes(symbols: list[str], until: date) -> dict[str, dict[str, float]]:
    closes: dict[str, dict[str, float]] = {}
    n_days = (until - HISTORY).days + 1
    for index, symbol in enumerate(symbols):
        price = 40.0 + index
        row: dict[str, float] = {}
        drift = 0.002 if index % 2 == 0 else -0.001
        for step in range(n_days):
            price *= 1 + drift + (0.01 if step % 7 == 0 else -0.002)
            row[(HISTORY + timedelta(days=step)).isoformat()] = price
        closes[symbol] = row
    return closes


def _months(start: date, end: date) -> list[str]:
    months: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months


def _members(start: date, end: date, names: list[str], *, skip: set[str] | None = None) -> dict[str, list[str]]:
    skipped = skip or set()
    return {month: [] if month in skipped else list(names) for month in _months(start, end)}


def _end(until: date) -> date:
    return research.last_monday_with_sunday_on_or_before(until)


def _run(until: date, members: dict[str, list[str]], closes: dict[str, dict[str, float]] | None = None, **over: object):
    built = closes if closes is not None else _closes(sorted({sym for names in members.values() for sym in names}), until)
    end = _end(until)
    result = research.run_index20_pit_trend(built, {}, members, start=START, end=end, **over)
    return result, built, end


def _economic(result: dict) -> list[dict]:
    return [row for row in result["weeks"] if row["economic_status"] in {"COMPLETE", "FLAT_COST"}]


def test_a_later_months_member_is_absent_from_earlier_weeks() -> None:
    until = date(2024, 12, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN])
    for month in members:
        if month >= "2024-09":
            members[month] = [UP, DOWN, LATER]
    result, _, _ = _run(until, members)
    early = [row for row in result["weeks"] if row["member_month"] < "2024-09"]
    late = [row for row in result["weeks"] if row["member_month"] >= "2024-09"]
    assert early and late
    assert all(LATER not in row["month_members"] for row in early)
    assert all(LATER not in row["weights"] for row in early)
    assert all(LATER in row["month_members"] for row in late)
    assert all(set(row["weights"]) <= set(row["month_members"]) for row in result["weeks"])


def test_the_december_2026_list_is_not_copied_into_earlier_months() -> None:
    until = date(2024, 8, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN])
    members["2026-12"] = [UP, DOWN, DECEMBER]
    result, closes, _ = _run(until, members)
    assert all(DECEMBER not in row["month_members"] for row in result["weeks"])
    assert all(DECEMBER not in row["weights"] for row in result["weeks"])
    assert all(row["member_month"] < "2026-12" for row in result["weeks"])
    assert "2026-12" not in result["members_by_month"]
    january = result["members_by_month"]["2024-01"]
    assert january == [UP, DOWN]
    assert DECEMBER not in january
    identity = research.research_identity(closes, {}, members, start=START, end=end)
    assert "2026-12" not in identity["members_by_month"]


def test_weights_match_that_months_members_and_the_saved_return() -> None:
    until = date(2024, 12, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN])
    for month in members:
        if month >= "2024-07":
            members[month] = [DOWN]
    result, closes, _ = _run(until, members)
    prev: dict[str, float] = {}
    checked = 0
    for row in result["weeks"]:
        day = date.fromisoformat(row["day"])
        assert day.weekday() == 0
        assert row["member_month"] == day.strftime("%Y-%m")
        assert row["month_members"] == members[row["member_month"]]
        assert set(row["weights"]) <= set(row["month_members"])
        signal = wb.trend_weights(closes, row["month_members"], day, research.LOOKBACKS)
        again = fc.book_period(signal, prev, closes, {}, day, cost_bps_per_side=wb.COST_BPS_PER_SIDE)
        assert row["weights"] == again["weights"]
        assert row["gross"] == again["gross"]
        assert row["funding"] == again["funding"]
        assert row["cost"] == again["cost"]
        assert row["net"] == again["net"]
        prev = row["weights"]
        checked += 1
    assert checked >= 26
    july = [row for row in result["weeks"] if row["member_month"] >= "2024-07" and row["weights"]]
    assert july
    assert all(set(row["weights"]) == {DOWN} for row in july)


def test_flat_cost_enters_the_economic_summary_and_flat_does_not() -> None:
    until = date(2024, 12, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN])
    members["2024-10"] = []
    result, _, _ = _run(until, members)
    flat_cost = [row for row in result["weeks"] if row["economic_status"] == "FLAT_COST"]
    flat = [row for row in result["weeks"] if row["economic_status"] == "FLAT"]
    assert flat_cost and flat
    assert all(row["data_quality"] == "OK" for row in flat_cost)
    assert all(row["weights"] == {} and (row["cost"] != 0 or row["turnover"] != 0) for row in flat_cost)
    economic = _economic(result)
    assert result["economic_summary"]["weeks"] == len(economic) == result["counts"]["economic"]
    assert result["counts"]["complete"] + result["counts"]["flat_cost"] == len(economic)
    assert result["economic_summary"]["mean_weekly"] == pytest.approx(
        sum(row["net"] for row in economic) / len(economic)
    )
    assert all(row["day"] not in {item["day"] for item in economic} for row in flat)
    with_flat = [row["net"] for row in economic] + [row["net"] for row in flat]
    assert result["economic_summary"]["mean_weekly"] != pytest.approx(sum(with_flat) / len(with_flat))
    assert result["counts"]["complete"] >= 26
    assert result["run_status"] == "OK"
    assert result["counts"]["flat_cost"] >= 1
    assert result["economic_summary"]["weeks"] > result["counts"]["complete"]


def test_an_incomplete_sunday_stays_out_of_the_economic_summary() -> None:
    until = date(2024, 12, 31)
    members = _members(START, _end(until), [UP, DOWN])
    result, closes, end = _run(until, members)
    target = next(row for row in result["weeks"] if row["economic_status"] == "COMPLETE" and row["weights"])
    symbol = next(iter(target["weights"]))
    closes[symbol].pop(target["exit_day"])
    revised = research.run_index20_pit_trend(closes, {}, members, start=START, end=end)
    marked = next(row for row in revised["weeks"] if row["day"] == target["day"])
    assert marked["economic_status"] == "INCOMPLETE_EXIT"
    assert marked["net"] == pytest.approx(marked["gross"] + marked["funding"] - marked["cost"])
    economic_days = {row["day"] for row in _economic(revised)}
    assert marked["day"] not in economic_days
    assert marked["day"] not in {row["day"] for row in revised["weeks"] if row["economic_status"] == "COMPLETE"}
    kept = [row["net"] for row in revised["weeks"] if row["day"] in economic_days]
    assert revised["economic_summary"]["weeks"] == len(kept)
    assert revised["economic_summary"]["mean_weekly"] == pytest.approx(sum(kept) / len(kept))
    with_incomplete = kept + [marked["net"]]
    assert revised["economic_summary"]["mean_weekly"] != pytest.approx(sum(with_incomplete) / len(with_incomplete))


def test_a_data_gap_flatten_is_booked_once() -> None:
    until = date(2024, 12, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN], skip={"2024-10"})
    del members["2024-10"]
    result, closes, _ = _run(until, members)
    gaps = [row for row in result["weeks"] if row["data_quality"] == "DATA_GAP"]
    assert gaps
    assert all(row["weights"] == {} for row in gaps)
    assert all(row["economic_status"] in {"FLAT", "FLAT_COST"} for row in gaps)
    flatten = next(row for row in gaps if row["economic_status"] == "FLAT_COST")
    assert flatten["cost"] > 0
    assert flatten["cost"] == pytest.approx(flatten["turnover"] * wb.COST_BPS_PER_SIDE / 10_000)
    assert flatten["net"] == pytest.approx(flatten["gross"] + flatten["funding"] - flatten["cost"])
    assert sum(1 for row in _economic(result) if row["day"] == flatten["day"]) == 1
    day = date.fromisoformat(flatten["day"])
    again = fc.book_period({}, result["weeks"][result["weeks"].index(flatten) - 1]["weights"],
                           closes, {}, day, cost_bps_per_side=wb.COST_BPS_PER_SIDE)
    assert flatten["net"] == again["net"]
    assert flatten["cost"] == again["cost"]
    assert "2024-10" in result["missing_months"]
    assert result["counts"]["data_gap"] == len(gaps)
    assert result["economic_summary"]["weeks"] == result["counts"]["complete"] + result["counts"]["flat_cost"]


def test_funding_and_transaction_cost_are_each_booked_once() -> None:
    until = date(2024, 12, 31)
    members = _members(START, _end(until), [UP, DOWN])
    bare, closes, end = _run(until, members)
    held = next(row for row in bare["weeks"] if row["economic_status"] == "COMPLETE" and row["weights"])
    symbol, weight = next(iter(held["weights"].items()))
    monday = date.fromisoformat(held["day"])
    stamp = int(datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000
    funded = research.run_index20_pit_trend(closes, {symbol: [(stamp, 0.01)]}, members, start=START, end=end)
    row = next(item for item in funded["weeks"] if item["day"] == held["day"])
    assert row["funding"] == pytest.approx(-weight * 0.01)
    assert row["cost"] == pytest.approx(row["turnover"] * 8.5 / 10_000)
    assert funded["cost_bps_per_side"] == 8.5 == wb.COST_BPS_PER_SIDE
    assert row["net"] == pytest.approx(row["gross"] + row["funding"] - row["cost"])
    assert row["net"] != pytest.approx(held["net"])
    assert funded["economic_summary"]["mean_weekly"] == pytest.approx(
        sum(item["net"] for item in _economic(funded)) / funded["economic_summary"]["weeks"]
    )


def test_the_fingerprint_covers_membership_cost_window_and_consumed_rows() -> None:
    until = date(2024, 12, 31)
    members = _members(START, _end(until), [UP, DOWN])
    result, closes, end = _run(until, members, contract_fingerprint="contract-a")
    identity = research.research_identity(
        closes, {}, members, start=START, end=end, contract_fingerprint="contract-a",
    )
    assert identity["membership"] == "MONTHLY_INDEX20_PIT"
    assert identity["rule"] == {"kind": "trend_sign", "lookbacks_days": [28, 84]}
    assert identity["cost_bps_per_side"] == 8.5
    assert identity["members_by_month"]["2024-01"] == [UP, DOWN]
    assert set(identity["closes"]) == {UP, DOWN}
    assert research.inputs_match(result, closes, {}, members)
    repeat = research.run_index20_pit_trend(
        closes, {}, members, start=START, end=end, contract_fingerprint="contract-a",
    )
    assert repeat["inputs_sha256"] == result["inputs_sha256"]
    other_members = {month: list(names) for month, names in members.items()}
    other_members["2024-05"] = [UP]
    changed_members = research.run_index20_pit_trend(
        closes, {}, other_members, start=START, end=end, contract_fingerprint="contract-a",
    )
    assert changed_members["inputs_sha256"] != result["inputs_sha256"]
    other_fingerprint = research.run_index20_pit_trend(
        closes, {}, members, start=START, end=end, contract_fingerprint="contract-b",
    )
    assert other_fingerprint["inputs_sha256"] != result["inputs_sha256"]
    outsider = dict(closes)
    outsider["OUTSIDERUSDT"] = {"2024-06-03": 10.0}
    assert research.inputs_match(result, outsider, {}, members)
    touched = {symbol: dict(row) for symbol, row in closes.items()}
    touched[UP]["2024-06-03"] *= 1.25
    assert not research.inputs_match(result, touched, {}, members)
    funded = research.run_index20_pit_trend(
        closes, {UP: [(1_700_000_000_000, 0.001)]}, members,
        start=START, end=end, contract_fingerprint="contract-a",
    )
    assert funded["inputs_sha256"] != result["inputs_sha256"]
    outside = dict(members)
    outside["2026-12"] = [UP, DOWN, DECEMBER]
    assert research.inputs_sha256(
        closes, {}, outside, start=START, end=end, contract_fingerprint="contract-a",
    ) == result["inputs_sha256"]


def test_fewer_than_26_complete_weeks_stays_insufficient_when_flat_cost_exists() -> None:
    until = date(2024, 5, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN], skip={"2024-04"})
    del members["2024-04"]
    result, _, _ = _run(until, members)
    assert result["counts"]["complete"] < 26
    assert result["counts"]["flat_cost"] >= 1
    assert result["economic_summary"]["weeks"] == result["counts"]["complete"] + result["counts"]["flat_cost"]
    assert result["economic_summary"]["weeks"] > result["counts"]["complete"]
    assert result["run_status"] == "INSUFFICIENT_COMPLETE_WEEKS"
    assert result["authorizes_orders"] is False
    assert result["stat_kind"] == "EXPLORATORY"


def test_result_stays_exploratory_and_cannot_authorize_orders() -> None:
    until = date(2024, 12, 31)
    result, _, _ = _run(until, _members(START, _end(until), [UP, DOWN]))
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["authorizes_orders"] is False
    assert result["pit_universe"] is True
    assert result["membership"] == "MONTHLY_INDEX20_PIT"
    assert result["universe"] == "index20"
    assert result["cost_bps_per_side"] == wb.COST_BPS_PER_SIDE
    source = inspect.getsource(research)
    assert "index20_fixed_trend" not in source
    assert "simulation_ledger" not in source
    assert "TradeIntent" not in source
    assert "weekly_rebalance_spine" not in source
    assert "experimental_live" not in source
    assert "layer5_execution" not in source
    with pytest.raises(ValueError, match="end is before start"):
        research.run_index20_pit_trend({}, {}, {"2024-01": [UP]}, start=date(2024, 2, 1), end=START)
    with pytest.raises(ValueError, match="no index20 monthly members"):
        research.run_index20_pit_trend(_closes([UP], until), {}, {}, start=START, end=_end(until))


def test_written_result_reloads_the_same_week(tmp_path) -> None:
    result, _, _ = _run(date(2024, 12, 31), _members(START, _end(date(2024, 12, 31)), [UP, DOWN]))
    path = tmp_path / "index20_pit_trend.json"
    research.write_result(result, path)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["authorizes_orders"] is False
    assert loaded["weeks"][0]["economic_status"] == result["weeks"][0]["economic_status"]
    assert loaded["weeks"][0]["weights"] == result["weeks"][0]["weights"]
    assert not path.with_suffix(".json.tmp").exists()


def test_symbols_with_no_bars_are_a_data_gap_and_not_a_second_cost() -> None:
    until = date(2024, 12, 31)
    end = _end(until)
    members = _members(START, end, [UP, DOWN])
    members["2024-11"] = ["GHOSTUSDT"]
    closes = _closes([UP, DOWN], until)
    result = research.run_index20_pit_trend(closes, {}, members, start=START, end=end)
    ghost = [row for row in result["weeks"] if row["member_month"] == "2024-11"]
    assert ghost
    assert all(row["data_quality"] == "DATA_GAP" for row in ghost)
    assert all(row["weights"] == {} for row in ghost)
    booked = [row for row in ghost if row["economic_status"] == "FLAT_COST"]
    assert len(booked) == 1
    assert booked[0]["net"] == pytest.approx(booked[0]["gross"] + booked[0]["funding"] - booked[0]["cost"])
    assert sum(1 for row in _economic(result) if row["day"] == booked[0]["day"]) == 1


@requires_local_data(
    "data/universe/binance_index20_v1.json",
    "data/research/universe100/perp_daily.db",
    "data/research/universe100/derivatives.db",
)
def test_local_history_replays_every_week_from_that_months_members() -> None:
    from sigforge.layer7_evolution.research import index20_fixed_trend as fixed
    from sigforge.layer7_evolution.research import weekly_research_data as wrd

    data = REPO_ROOT / "data"
    result = research.run_from_data_dir(data)
    fixed_result = fixed.run_from_data_dir(data)
    assert result["window"] == fixed_result["window"]
    assert result["window"] == {"start": "2024-01-01", "end": "2026-11-16"}
    assert result["counts"]["complete"] >= 26
    assert result["run_status"] == "OK"
    assert result["economic_summary"]["weeks"] == result["counts"]["complete"] + result["counts"]["flat_cost"]
    assert result["authorizes_orders"] is False
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["pit_universe"] is True
    assert result["membership"] == "MONTHLY_INDEX20_PIT"
    assert result["cost_bps_per_side"] == 8.5
    assert result["sources"]["window_anchor_role"] == "coverage_end_only"
    assert result["contract_fingerprint"] == result["sources"]["contract_fingerprint"]
    assert len(result["sources"]["daily_closes_sha256"]) == 64
    assert result["inputs_sha256"] != fixed_result["inputs_sha256"]
    members = wrd.load_members(data, "index20")
    closes = wrd.load_closes(data)
    funding = wrd.load_funding(data)
    assert research.inputs_match(result, closes, funding, members)
    anchor = set(members["2026-12"])
    assert any(set(names) != anchor for names in result["members_by_month"].values())
    prev: dict[str, float] = {}
    economic_nets = []
    for row in result["weeks"]:
        day = date.fromisoformat(row["day"])
        assert day.weekday() == 0
        assert row["member_month"] == day.strftime("%Y-%m")
        assert row["month_members"] == list(members[row["member_month"]])
        assert set(row["weights"]) <= set(row["month_members"])
        if row["data_quality"] == "DATA_GAP":
            assert row["weights"] == {}
            assert row["economic_status"] in {"FLAT", "FLAT_COST"}
        signal = wb.trend_weights(closes, row["month_members"], day, research.LOOKBACKS)
        again = fc.book_period(signal, prev, closes, funding, day, cost_bps_per_side=wb.COST_BPS_PER_SIDE)
        assert row["weights"] == again["weights"]
        assert row["gross"] == again["gross"]
        assert row["funding"] == again["funding"]
        assert row["cost"] == again["cost"]
        assert row["net"] == again["net"]
        assert row["net"] == pytest.approx(row["gross"] + row["funding"] - row["cost"])
        assert row["cost"] == pytest.approx(row["turnover"] * 8.5 / 10_000)
        if row["economic_status"] == "COMPLETE":
            assert date.fromisoformat(row["exit_day"]).weekday() == 6
            assert all(closes[symbol][row["exit_day"]] > 0 for symbol in row["weights"])
        if row["economic_status"] == "INCOMPLETE_EXIT":
            assert row["day"] not in {item["day"] for item in _economic(result)}
        if row["economic_status"] in {"COMPLETE", "FLAT_COST"}:
            economic_nets.append(row["net"])
        prev = row["weights"]
    assert economic_nets
    assert result["economic_summary"]["mean_weekly"] == pytest.approx(sum(economic_nets) / len(economic_nets))
    assert len(economic_nets) == result["economic_summary"]["weeks"]
    repeat = research.run_from_data_dir(data)
    assert repeat["inputs_sha256"] == result["inputs_sha256"]
    assert [row["net"] for row in repeat["weeks"]] == [row["net"] for row in result["weeks"]]
