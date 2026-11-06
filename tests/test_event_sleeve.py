"""S4 new-perpetual fade as a live event strategy (事件型策略; owner 2026-11-06 "S4 的第二阶段选乙", CHG-2026-11-038):
events from the announcements exactly as the holdout defined them, entered at the first run after the entry-day
close (at most one day late), held to the close of day 21, at most six at once, hedged with the equal-weight
index of all crypto perpetuals; a position the venue closed (isolated liquidation, the event-risk guard) is gone."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.application import event_sleeve as es

SPEC = es.EventSpec(notional_usdt=10.0, max_concurrent=2, hold_days=21, short_leverage=2, hedge_symbol="ALLUSDT",
                    hedge_leverage=2, entry_late_days=1, min_wallet_usdt=200.0, warning_loss_usdt=20.0,
                    active_from=date(2026, 11, 7), funded=True)


def _at(day: str, hour: int = 0, minute: int = 5) -> datetime:
    d = date.fromisoformat(day)
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=timezone.utc)


def _ms(day: str, hour: int = 10) -> int:
    return int(_at(day, hour, 0).timestamp() * 1000)


def _event(symbol: str, entry_day: str) -> dict:
    return {"symbol": symbol, "kind": "futures_launch", "title": f"Binance Futures Will Launch {symbol} Perpetual",
            "announced": _at(entry_day, 9).isoformat(), "entry_day": entry_day}


def test_the_spec_is_read_from_the_scope_and_refuses_unsafe_leverage():
    raw = {"notional_usdt": 10, "max_concurrent": 6, "hold_days": 21, "short_leverage": 2, "hedge_symbol": "ALLUSDT",
           "hedge_leverage": 2, "entry_late_days": 1, "min_wallet_usdt": 200, "warning_loss_usdt": 20,
           "active_from": None, "funded": None}
    spec = es.parse_event_spec(raw)
    assert (spec.max_concurrent, spec.short_leverage, spec.active_from, spec.funded) == (6, 2, None, False)
    assert not spec.can_enter  # not funded and not activated: detection only
    with pytest.raises(ValueError, match="leverage"):
        es.parse_event_spec({**raw, "short_leverage": 5})
    funded = es.parse_event_spec({**raw, "active_from": "2026-11-07", "funded": {"at": "2026-11-07", "amount_usdt": 120}})
    assert funded.can_enter and funded.active_from == date(2026, 11, 7)


def test_only_usdt_crypto_perpetuals_count_as_new_contracts():
    rows = [{"symbol": "NEWUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "underlyingType": "COIN",
             "onboardDate": _ms("2026-11-05", 8)},
            {"symbol": "TSLAUSDT", "quoteAsset": "USDT", "contractType": "TRADIFI_PERPETUAL",
             "underlyingType": "EQUITY", "onboardDate": _ms("2026-11-05")},
            {"symbol": "ALLUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "underlyingType": "INDEX",
             "onboardDate": _ms("2025-08-06")},
            {"symbol": "PREDICTUSDT", "quoteAsset": "USDT", "contractType": "PERPETUAL", "underlyingType": "PREMARKET",
             "onboardDate": _ms("2026-11-01")},
            {"symbol": "BTCUSDT_261225", "quoteAsset": "USDT", "contractType": "CURRENT_QUARTER",
             "underlyingType": "COIN", "onboardDate": _ms("2026-06-01")},
            {"symbol": "NEWUSDC", "quoteAsset": "USDC", "contractType": "PERPETUAL", "underlyingType": "COIN",
             "onboardDate": _ms("2026-11-05")}]
    assert es.perpetual_onboard_days(rows) == {"NEWUSDT": "2026-11-05"}


def test_events_follow_the_holdout_definition_one_per_contract():
    rows = [("Binance Futures Will Launch USDⓈ-Margined NEWUSDT Perpetual Contract (2026-11-05)", _ms("2026-11-04")),
            ("Binance Will List New Token (NEW) with Seed Tag Applied", _ms("2026-11-06")),  # same perp, later
            ("Binance Futures Will Launch Multiple USDⓈ-Margined TradFi Perpetual Contracts", _ms("2026-11-05"))]
    events = es.detect_events(rows, {"NEWUSDT": "2026-11-05"}, now=_at("2026-11-07"))
    assert [(e["symbol"], e["kind"], e["entry_day"]) for e in events] == [("NEWUSDT", "futures_launch", "2026-11-06")]


def _advance(state, events, now, *, held=None, blocked=(), status=None, new_risk=True, spec=SPEC):
    tradable = {e["symbol"]: "TRADING" for e in events} | dict(status or {})
    return es.advance(state, events, now=now, spec=spec, held=dict(held or {}), tradable=tradable,
                      blocked=set(blocked), new_risk=new_risk)


def test_an_event_is_entered_at_the_first_run_after_its_entry_day_close():
    events = [_event("AUSDT", "2026-11-07")]
    state, plan = _advance({}, events, _at("2026-11-07"))  # before the close of the entry day
    assert plan.entries == [] and state["events"]["AUSDT"]["status"] == es.PENDING
    state, plan = _advance(state, events, _at("2026-11-08"))
    assert plan.entries == ["AUSDT"] and plan.hedge_target_usdt == 10.0
    assert plan.targets() == {"AUSDT": -10.0, "ALLUSDT": 10.0}
    assert plan.leverage() == {"AUSDT": 2, "ALLUSDT": 2}


def test_events_before_activation_are_history_and_never_traded():
    state, plan = _advance({}, [_event("OLDUSDT", "2026-11-05")], _at("2026-11-07"))
    assert plan.entries == [] and "OLDUSDT" not in state["events"]


def test_a_run_more_than_a_day_late_misses_the_entry():
    state, _ = _advance({}, [_event("AUSDT", "2026-11-07")], _at("2026-11-07"))
    state, plan = _advance(state, [_event("AUSDT", "2026-11-07")], _at("2026-11-09", 23, 0))  # one day late: entered
    assert plan.entries == ["AUSDT"]
    state2, plan2 = _advance({}, [_event("BUSDT", "2026-11-07")], _at("2026-11-10"))  # two days late
    assert plan2.entries == [] and state2["events"]["BUSDT"]["status"] == es.MISSED


def test_at_most_max_concurrent_events_are_held_and_later_ones_are_skipped():
    events = [_event("AUSDT", "2026-11-07"), _event("BUSDT", "2026-11-07"), _event("CUSDT", "2026-11-07")]
    state, plan = _advance({}, events, _at("2026-11-08"))
    assert plan.entries == ["AUSDT", "BUSDT"] and state["events"]["CUSDT"]["status"] == es.SKIPPED
    assert "max_concurrent" in state["events"]["CUSDT"]["note"]


def test_blocked_or_not_trading_contracts_are_skipped():
    events = [_event("AUSDT", "2026-11-07"), _event("BUSDT", "2026-11-07")]
    state, plan = _advance({}, events, _at("2026-11-08"), blocked={"AUSDT"}, status={"BUSDT": "SETTLING"})
    assert plan.entries == []
    assert {s: e["status"] for s, e in state["events"].items()} == {"AUSDT": es.SKIPPED, "BUSDT": es.SKIPPED}


def test_without_new_risk_an_event_waits_inside_its_window_then_is_missed():
    events = [_event("AUSDT", "2026-11-07")]
    state, plan = _advance({}, events, _at("2026-11-08"), new_risk=False)
    assert plan.entries == [] and state["events"]["AUSDT"]["status"] == es.PENDING
    state, plan = _advance(state, events, _at("2026-11-10"), new_risk=False)
    assert state["events"]["AUSDT"]["status"] == es.MISSED


def _opened(symbol: str, entry_day: str) -> dict:
    state, _ = _advance({}, [_event(symbol, entry_day)], _at(entry_day))
    entered = (date.fromisoformat(entry_day) + timedelta(days=1)).isoformat()
    state, plan = _advance(state, [_event(symbol, entry_day)], _at(entered))
    return es.record_fills(state, plan, held={symbol: -1.0}, marks={symbol: 10.0}, at=_at(entered))


def test_an_open_event_is_closed_at_the_first_run_after_the_close_of_day_21():
    state = _opened("AUSDT", "2026-11-07")
    assert state["events"]["AUSDT"]["status"] == es.OPEN and state["events"]["AUSDT"]["exit_day"] == "2026-11-28"
    state, plan = _advance(state, [], _at("2026-11-28"), held={"AUSDT": -1.0})
    assert plan.exits == [] and plan.hedge_target_usdt == 10.0  # still held
    state, plan = _advance(state, [], _at("2026-11-29", 9), held={"AUSDT": -1.0}, new_risk=False)
    assert plan.exits == ["AUSDT"] and plan.targets() == {"AUSDT": 0.0, "ALLUSDT": 0.0}  # exits need no new risk
    state = es.record_fills(state, plan, held={}, marks={}, at=_at("2026-11-29", 9))
    assert state["events"]["AUSDT"]["status"] == es.CLOSED


def test_a_position_the_venue_closed_is_gone_and_the_hedge_follows():
    state = _opened("AUSDT", "2026-11-07")
    state, plan = _advance(state, [], _at("2026-11-12"), held={})  # liquidated (isolated) or closed by the guard
    assert state["events"]["AUSDT"]["status"] == es.GONE and plan.exits == []
    assert plan.targets() == {"ALLUSDT": 0.0}


def test_an_entry_that_did_not_fill_is_recorded_as_skipped():
    state, _ = _advance({}, [_event("AUSDT", "2026-11-07")], _at("2026-11-07"))
    state, plan = _advance(state, [_event("AUSDT", "2026-11-07")], _at("2026-11-08"))
    state = es.record_fills(state, plan, held={}, marks={}, at=_at("2026-11-08"))
    assert state["events"]["AUSDT"]["status"] == es.SKIPPED and "not filled" in state["events"]["AUSDT"]["note"]


def test_the_symbols_the_strategy_manages_include_the_hedge():
    state = _opened("AUSDT", "2026-11-07")
    assert es.managed_symbols(state, SPEC) == {"AUSDT", "ALLUSDT"}
    assert es.managed_symbols({}, SPEC) == {"ALLUSDT"}
