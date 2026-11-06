"""Several strategies in one account (多策略组合层; staged-capital ladder, CHG-2026-11-032).

The signed scope may declare ``sleeves``: each strategy with its environments, ladder tier, equity, sizing and its
own stop. Without them the account runs the single legacy book (S1), unchanged.

- ``combine``: orders go on the net target of all strategies per contract;
- ``record_execution`` / ``provisional_pnl``: each strategy's PnL is attributed virtually, its own targets at the
  last executed rebalance times the change of the mark prices since; the history feeds the ladder report;
- ``stopped`` / ``apply_stops``: a strategy whose virtual cumulative loss reaches its stop is zeroed (and stays
  zeroed until the owner restarts it); the others go on. The account stop of the scope still applies.

Pure functions; the trader persists the state in ``<state dir>/sleeves.json``.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any


@dataclass(frozen=True)
class SleeveSpec:
    id: str
    rule: str
    environments: tuple[str, ...]
    tier: int
    equity_usdt: float
    stop_usdt: float
    gross_cap_usdt: float | None = None
    target_annual_vol: float | None = None
    risk_multiplier: float = 1.0
    max_gross_usdt: float | None = None
    excluded_symbols: tuple[str, ...] = ()
    # an event strategy's parameters (application/event_sleeve.parse_event_spec; CHG-2026-11-038); None = a weekly book
    event: Any = field(default=None, compare=False, hash=False)
    # exits inside the week for one leg (application/leg_exits.parse_exit_spec; CHG-2026-11-042); None = none
    exits: Any = field(default=None, compare=False, hash=False)
    # per environment (CHG-2026-11-047): the tier there, the first day there, and whether the demo tier 0 must have
    # passed first (2 rebalances executed, none failed)
    tiers: Any = field(default=None, compare=False, hash=False)
    active_from: Any = field(default=None, compare=False, hash=False)
    requires_demo_promotable: tuple[str, ...] = ()

    def needs_demo_promotion(self, env: str) -> bool:
        return env in self.requires_demo_promotable


def parse_sleeves(raw: Iterable[Mapping[str, Any]] | None) -> tuple[SleeveSpec, ...]:
    out, seen = [], set()
    for r in raw or ():
        sid = str(r["id"])
        if sid in seen:
            raise ValueError(f"duplicate sleeve id {sid}")
        if r.get("stop_usdt") in (None, ""):
            raise ValueError(f"sleeve {sid} needs its own stop_usdt")
        seen.add(sid)
        out.append(SleeveSpec(
            id=sid, rule=str(r["rule"]), environments=tuple(r["environments"]), tier=int(r["tier"]),
            equity_usdt=float(r["equity_usdt"]), stop_usdt=float(r["stop_usdt"]),
            gross_cap_usdt=None if r.get("gross_cap_usdt") is None else float(r["gross_cap_usdt"]),
            target_annual_vol=None if r.get("target_annual_vol") is None else float(r["target_annual_vol"]),
            risk_multiplier=float(r.get("risk_multiplier", 1.0)),
            max_gross_usdt=None if r.get("max_gross_usdt") is None else float(r["max_gross_usdt"]),
            excluded_symbols=tuple(r.get("excluded_symbols") or ()),
            event=dict(r["event"]) if r.get("event") else None,
            exits=dict(r["exits"]) if r.get("exits") else None,
            tiers=dict(r["tiers"]) if r.get("tiers") else None,
            active_from=dict(r["active_from"]) if r.get("active_from") else None,
            requires_demo_promotable=tuple(r.get("requires_demo_promotable") or ())))
    return tuple(out)


def for_environment(specs: Iterable[SleeveSpec], env: str) -> list[SleeveSpec]:
    return [s for s in specs if env in s.environments]


def active(specs: Iterable[SleeveSpec], env: str, now: datetime) -> list[SleeveSpec]:
    """The strategies of ``env`` on ``now``'s day, each at its tier there (one that starts later is left out)."""
    out = []
    for s in for_environment(specs, env):
        start = (s.active_from or {}).get(env)
        if start and now.date() < date.fromisoformat(start):
            continue
        out.append(replace(s, tier=int((s.tiers or {}).get(env, s.tier))))
    return out


def combine(books: Mapping[str, Mapping[str, float]]) -> dict[str, float]:
    net: dict[str, float] = {}
    for book in books.values():
        for sym, n in book.items():
            net[sym] = net.get(sym, 0.0) + float(n)
    return {s: n for s, n in net.items() if abs(n) > 1e-12}


def _empty() -> dict[str, Any]:
    return {"cum_pnl_usdt": 0.0, "targets": {}, "marks": {}, "history": [], "stopped": False, "last_at": None}


def provisional_pnl(entry: Mapping[str, Any], marks: Mapping[str, float]) -> float:
    """The cumulative virtual PnL including the move since the last executed rebalance."""
    moved = sum(float(n) * (marks[s] / entry["marks"][s] - 1)
                for s, n in (entry.get("targets") or {}).items()
                if s in marks and (entry.get("marks") or {}).get(s))
    return float(entry.get("cum_pnl_usdt", 0.0)) + moved


def record_execution(state: Mapping[str, Mapping[str, Any]], books: Mapping[str, Mapping[str, float]], *,
                     marks: Mapping[str, float], at: str, stopped: Iterable[str] = ()) -> dict[str, dict[str, Any]]:
    """The state after a rebalance executed ``books`` at ``marks``: the move since the last one is booked."""
    out = {k: {**v, "history": list(v.get("history") or [])} for k, v in state.items()}
    halted = set(stopped)
    for sid, book in books.items():
        entry = out.get(sid) or _empty()
        if entry.get("targets"):
            pnl = provisional_pnl(entry, marks) - float(entry.get("cum_pnl_usdt", 0.0))
            entry["cum_pnl_usdt"] = float(entry.get("cum_pnl_usdt", 0.0)) + pnl
            entry["history"].append({"at": at, "pnl_usdt": pnl, "cum_pnl_usdt": entry["cum_pnl_usdt"],
                                     "gross_usdt": sum(abs(float(n)) for n in entry["targets"].values())})
        entry["targets"] = {s: float(n) for s, n in book.items()}
        entry["marks"] = {s: float(marks[s]) for s in book if s in marks}
        entry["last_at"] = at
        if sid in halted:
            entry["stopped"] = True
        out[sid] = entry
    return out


def stopped(state: Mapping[str, Mapping[str, Any]], specs: Iterable[SleeveSpec],
            marks: Mapping[str, float]) -> dict[str, float]:
    """sleeve id -> provisional PnL, for the strategies newly at or beyond their stop."""
    out = {}
    for spec in specs:
        entry = state.get(spec.id)
        if not entry or entry.get("stopped"):
            continue
        pnl = provisional_pnl(entry, marks)
        if pnl <= -spec.stop_usdt:
            out[spec.id] = pnl
    return out


def already_stopped(state: Mapping[str, Mapping[str, Any]]) -> set[str]:
    return {sid for sid, e in state.items() if e.get("stopped")}


def apply_stops(books: Mapping[str, Mapping[str, float]], stopped_ids: Iterable[str]) -> dict[str, dict[str, float]]:
    halted = set(stopped_ids)
    return {sid: ({} if sid in halted else dict(book)) for sid, book in books.items()}
