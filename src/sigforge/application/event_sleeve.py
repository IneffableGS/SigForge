"""Event strategy (事件型策略): S4 new-perpetual fade in the live ladder (owner 2026-11-06 "S4 的第二阶段选乙",
CHG-2026-11-038). Pure functions; the experimental trader's ``event-sleeve`` command reads the venue, executes
through ``experimental_live`` and persists the state in ``<state dir>/s4_events.json``.

The events are the holdout's (``layer7_evolution/research/listing_events.build_events``, spec
``config/research/incubation/2026-11-06-s4-new-perp-fade-holdout.json``): a Binance spot listing whose perpetual
trades by the next day, or a single-contract futures launch, one event per perpetual (its earliest announcement),
entered at the close of ``max(announcement day, first day) + 1`` and held to the close of day 21.

- ``perpetual_onboard_days``: USDT crypto perpetuals only (underlying COIN, contract PERPETUAL); TradFi, index and
  pre-market contracts are never events;
- ``advance``: one daily run. New events whose entry close falls before ``active_from`` are history and never
  traded. A pending event is entered at the first run after its entry-day close, at most ``entry_late_days`` late
  (later: MISSED); a blocked contract (the S1 book, the event-risk exclusions, the scope's excluded symbols, the
  hedge) or one the venue does not trade is SKIPPED, as is one beyond ``max_concurrent``; without new risk (a stop,
  the warning line, no funding, stale announcements) it waits inside its window. An open event whose short the
  venue no longer holds is GONE (isolated liquidation or the event-risk guard); one past the close of day 21 is
  closed, which never needs new risk. A pending event the venue already holds short (an earlier run filled it and
  stopped before saving) is adopted, so nothing is entered twice;
- the hedge is one long of ``hedge_symbol`` (ALLUSDT, Binance's equal-weight index of all its crypto perpetuals:
  the market leg the holdout measured) at ``notional_usdt`` per open event;
- ``record_fills``: after the orders, OPEN / CLOSED from what the venue then holds.
"""
from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sigforge.layer7_evolution.research.listing_events import build_events

RULE = "S4-NEWPERP-FADE"
STATE_FILE = "s4_events.json"
STOP_FILE = "STOP_S4"
PLAN_PREFIX = "s4"  # plan ids s4YYYYmmddHHMM; client order ids <prefix>-s4...-<i>
PENDING, OPEN, CLOSED, GONE, MISSED, SKIPPED = "PENDING", "OPEN", "CLOSED", "GONE", "MISSED", "SKIPPED"
HISTORY_START = date(2017, 1, 1)


@dataclass(frozen=True)
class EventSpec:
    notional_usdt: float
    max_concurrent: int
    hold_days: int
    short_leverage: int
    hedge_symbol: str
    hedge_leverage: int
    entry_late_days: int
    min_wallet_usdt: float
    warning_loss_usdt: float
    active_from: date | None  # None: not activated, detection only
    funded: bool  # the owner confirmed the transfer of the strategy's equity

    @property
    def can_enter(self) -> bool:
        return self.funded and self.active_from is not None


def parse_event_spec(raw: Mapping[str, Any]) -> EventSpec:
    spec = EventSpec(
        notional_usdt=float(raw["notional_usdt"]), max_concurrent=int(raw["max_concurrent"]),
        hold_days=int(raw["hold_days"]), short_leverage=int(raw["short_leverage"]),
        hedge_symbol=str(raw["hedge_symbol"]), hedge_leverage=int(raw["hedge_leverage"]),
        entry_late_days=int(raw.get("entry_late_days", 1)), min_wallet_usdt=float(raw["min_wallet_usdt"]),
        warning_loss_usdt=float(raw["warning_loss_usdt"]),
        active_from=date.fromisoformat(raw["active_from"]) if raw.get("active_from") else None,
        funded=bool(raw.get("funded")))
    for name in ("short_leverage", "hedge_leverage"):
        if not 1 <= getattr(spec, name) <= 3:
            raise ValueError(f"{name} {getattr(spec, name)}: isolated leverage 1..3 only")
    if spec.notional_usdt <= 0 or spec.max_concurrent < 1 or spec.hold_days < 1 or spec.entry_late_days < 0:
        raise ValueError("notional, max_concurrent, hold_days and entry_late_days must be positive")
    return spec


def perpetual_onboard_days(symbols: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """exchangeInfo rows -> {USDT crypto perpetual: its onboard day (UTC)}."""
    out = {}
    for s in symbols:
        if (s.get("quoteAsset") == "USDT" and s.get("contractType") == "PERPETUAL"
                and s.get("underlyingType") == "COIN" and s.get("onboardDate")):
            out[s["symbol"]] = datetime.fromtimestamp(int(s["onboardDate"]) / 1000, tz=timezone.utc).date().isoformat()
    return out


def detect_events(rows: Iterable[tuple[str, int]], onboard_days: Mapping[str, str], *, now: datetime) -> list[dict]:
    """The holdout's events over the whole announcement history (so each perpetual keeps its earliest one)."""
    return build_events(rows, onboard_days, start=HISTORY_START, end=now.astimezone(timezone.utc).date())


@dataclass(frozen=True)
class EventPlan:
    entries: list[str]
    exits: list[str]
    hedge_symbol: str
    hedge_target_usdt: float
    notional_usdt: float
    short_leverage: int
    hedge_leverage: int
    notes: list[str] = field(default_factory=list)

    def targets(self) -> dict[str, float]:
        """Signed USDT targets of the symbols this run acts on (held events it does not touch are left out)."""
        out = {s: -self.notional_usdt for s in self.entries}
        out.update({s: 0.0 for s in self.exits})
        out[self.hedge_symbol] = self.hedge_target_usdt
        return out

    def leverage(self) -> dict[str, int]:
        return {**{s: self.short_leverage for s in self.entries}, self.hedge_symbol: self.hedge_leverage}


def _day(value: str) -> date:
    return date.fromisoformat(value)


def advance(state: Mapping[str, Any], events: Iterable[Mapping[str, Any]], *, now: datetime, spec: EventSpec,
            held: Mapping[str, float], tradable: Mapping[str, str], blocked: Iterable[str],
            new_risk: bool) -> tuple[dict[str, Any], EventPlan]:
    st = copy.deepcopy(dict(state)) if state else {}
    evs: dict[str, dict[str, Any]] = st.setdefault("events", {})
    today, stamp = now.astimezone(timezone.utc).date(), now.isoformat()
    hold, late, blocked = timedelta(days=spec.hold_days), timedelta(days=spec.entry_late_days), set(blocked)
    for e in events:
        sym = e["symbol"]
        if sym in evs or spec.active_from is None:
            continue
        entry = _day(e["entry_day"])
        if entry + timedelta(days=1) < spec.active_from:
            continue  # its entry close is before the strategy went live: history
        evs[sym] = {**dict(e), "exit_day": (entry + hold).isoformat(), "status": PENDING, "registered_at": stamp}
    order = sorted(evs, key=lambda s: (evs[s]["entry_day"], evs[s].get("announced", ""), s))
    exits: list[str] = []
    notes: list[str] = []
    for sym in order:
        ev = evs[sym]
        if ev["status"] != OPEN:
            continue
        due = today >= _day(ev["exit_day"]) + timedelta(days=1)
        if float(held.get(sym, 0.0)) >= 0:
            ev.update(status=CLOSED if due else GONE, closed_at=stamp,
                      note=("closed at the exit" if due else
                            "the venue no longer holds the short (isolated liquidation or the event-risk guard)"))
        elif due:
            exits.append(sym)
    open_after = [s for s in order if evs[s]["status"] == OPEN and s not in exits]
    entries: list[str] = []
    for sym in order:
        ev = evs[sym]
        if ev["status"] != PENDING:
            continue
        first_run = _day(ev["entry_day"]) + timedelta(days=1)
        if today < first_run:
            continue
        if float(held.get(sym, 0.0)) < 0:  # filled by a run that stopped before saving its state
            ev.update(status=OPEN, opened_at=stamp, note="adopted: the venue already holds the short")
            open_after.append(sym)
            continue
        if today > first_run + late:
            ev.update(status=MISSED, note=f"no run within {spec.entry_late_days} day(s) after the entry close "
                                          f"(first run {today.isoformat()})")
            continue
        if sym in blocked:
            ev.update(status=SKIPPED, note="blocked: the S1 book, an event-risk exclusion, the scope or the hedge")
            continue
        if tradable.get(sym) != "TRADING":
            ev.update(status=SKIPPED, note=f"venue status {tradable.get(sym)}")
            continue
        if not new_risk:
            notes.append(f"{sym}: waits, no new risk this run")
            continue
        if len(open_after) + len(entries) >= spec.max_concurrent:
            ev.update(status=SKIPPED, note=f"max_concurrent {spec.max_concurrent} events already held")
            continue
        entries.append(sym)
    st["last_run_at"] = stamp
    plan = EventPlan(entries=entries, exits=exits, hedge_symbol=spec.hedge_symbol,
                     hedge_target_usdt=spec.notional_usdt * (len(open_after) + len(entries)),
                     notional_usdt=spec.notional_usdt, short_leverage=spec.short_leverage,
                     hedge_leverage=spec.hedge_leverage, notes=notes)
    return st, plan


def record_fills(state: Mapping[str, Any], plan: EventPlan, *, held: Mapping[str, float],
                 marks: Mapping[str, float], at: datetime) -> dict[str, Any]:
    st = copy.deepcopy(dict(state))
    evs = st.setdefault("events", {})
    stamp = at.isoformat()
    for sym in plan.entries:
        qty = float(held.get(sym, 0.0))
        if qty < 0:
            evs[sym].update(status=OPEN, opened_at=stamp, entry_qty=qty, entry_mark=marks.get(sym))
        else:
            evs[sym].update(status=SKIPPED, note="entry not filled (venue minimum, closed for opening or no fill)")
    for sym in plan.exits:
        if float(held.get(sym, 0.0)) == 0:
            evs[sym].update(status=CLOSED, closed_at=stamp, exit_mark=marks.get(sym), note="closed at the exit")
        else:
            evs[sym]["note"] = f"exit not filled at {stamp}; retried at the next run"
    return st


def managed_symbols(state: Mapping[str, Any], spec: EventSpec) -> set[str]:
    """The contracts this strategy holds or may hold now (S1's weekly rebalance never touches them)."""
    evs = (state or {}).get("events") or {}
    return {s for s, e in evs.items() if e.get("status") == OPEN} | {spec.hedge_symbol}
