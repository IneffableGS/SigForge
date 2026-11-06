"""The weekly ladder report (资金阶梯进级报告; docs/governance/2026-11-05-staged-capital-proposal.md §2.2-2.4,
CHG-2026-11-033). Pure functions; the data comes from the trader's state (``sleeves.json``, ``unattended_runs.jsonl``,
plans) and the account fills.

Per strategy: the tier, the weeks observed and the promotion criteria -

- operations: every rebalance executed or was blocked by a check, none failed;
- cost: fees plus slippage against the planned price, per side, at most the assumed round trip + 5 bps
  (``None`` without fills: unknown is never a pass);
- returns: the cumulative return on the tier's equity against the halved expectation (tier 1: >= expected - 2
  sigma sqrt(n); tier 2: > 0 and >= expected - 1.5 sigma sqrt(n); tier 3: t >= 1). Below expected - 3 sigma
  sqrt(n) the strategy is demoted at once.

Tier 0 (demo) checks only that two rebalances executed without a failure. A verdict ``PROMOTABLE`` is a report,
never an action: the owner transfers the funds and confirms.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

MIN_WEEKS = {1: 4, 2: 12, 3: 26}
TIER0_REBALANCES = 2
FLOOR_SIGMAS = 3.0
COST_TOLERANCE_BPS = 5.0
PROMOTABLE, OBSERVING, DEMOTE, STOPPED = "PROMOTABLE", "OBSERVING", "DEMOTE", "STOPPED"


def _band(expectation: Mapping[str, float], n: int, sigmas: float) -> float:
    return expectation["weekly_return"] * n - sigmas * expectation["weekly_std"] * math.sqrt(n)


def returns_ok(tier: int, cum_return: float, n: int, expectation: Mapping[str, float]) -> bool:
    if n <= 0:
        return False
    if tier == 1:
        return cum_return >= _band(expectation, n, 2.0)
    if tier == 2:
        return cum_return > 0 and cum_return >= _band(expectation, n, 1.5)
    if tier == 3:
        return cum_return >= expectation["weekly_std"] * math.sqrt(n)
    return False  # tier 4 and above: a full review, not a rule


def below_floor(cum_return: float, n: int, expectation: Mapping[str, float]) -> bool:
    return n > 0 and cum_return < _band(expectation, n, FLOOR_SIGMAS)


MIN_EVENTS = {1: 4, 2: 12, 3: 26}  # an event strategy: completed events next to the weeks (CHG-2026-11-038)


def event_verdict(*, tier: int, completed: int, weeks: int, cum_pnl_usdt: float,
                  expectation: Mapping[str, float] | None, runs_failed: int, stopped: bool = False) -> dict[str, Any]:
    """An event strategy (S4): the unit is the completed event (closed at its exit or by the venue), the bands are
    the halved expectation per event on its notional, in USDT; the tier still needs its weeks."""
    out: dict[str, Any] = {"tier": tier, "weeks": weeks, "events_completed": completed, "cum_pnl_usdt": cum_pnl_usdt}
    if stopped:
        return {**out, "verdict": STOPPED, "criteria": {}}
    per = ({"weekly_return": expectation["event_return"] * expectation["notional_usdt"],
            "weekly_std": expectation["event_std"] * expectation["notional_usdt"]} if expectation else None)
    if per and below_floor(cum_pnl_usdt, completed, per):
        return {**out, "verdict": DEMOTE, "criteria": {"returns": False}, "floor": _band(per, completed, FLOOR_SIGMAS)}
    need_weeks, need_events = MIN_WEEKS.get(tier, 0), MIN_EVENTS.get(tier, 0)
    criteria = {"weeks": weeks >= need_weeks, "events": completed >= need_events, "operations": runs_failed == 0,
                "returns": bool(per) and returns_ok(tier, cum_pnl_usdt, completed, per)}
    return {**out, "criteria": criteria, "weeks_to_go": max(0, need_weeks - weeks),
            "events_to_go": max(0, need_events - completed),
            "verdict": PROMOTABLE if all(criteria.values()) else OBSERVING}


def measured_cost(orders: Sequence[Mapping[str, Any]]) -> dict[str, float] | None:
    """Per side, notional weighted: fees, and the adverse move of the fill against the planned price."""
    total = sum(float(o["notional"]) for o in orders)
    if total <= 0:
        return None
    fees = sum(float(o["fee"]) for o in orders)
    slip = sum(float(o["notional"]) * (float(o["fill_price"]) / float(o["planned_price"]) - 1)
               * (1 if o["side"] == "BUY" else -1) for o in orders)
    return {"fee_bps_per_side": fees / total * 1e4, "slippage_bps_per_side": slip / total * 1e4,
            "notional_usdt": total, "orders": len(orders)}


def cost_ok(cost: Mapping[str, float] | None, *, assumed_round_trip_bps: float) -> bool | None:
    if not cost:
        return None
    round_trip = 2 * (cost["fee_bps_per_side"] + cost["slippage_bps_per_side"])
    return round_trip <= assumed_round_trip_bps + COST_TOLERANCE_BPS


def verdict(*, tier: int, history: Sequence[Mapping[str, Any]], equity: float, expectation: Mapping[str, float] | None,
            runs_failed: int, cost: Mapping[str, float] | None, assumed_round_trip_bps: float, stopped: bool = False,
            executions: int | None = None) -> dict[str, Any]:
    n = len(history)
    cum = sum(float(h["pnl_usdt"]) for h in history) / equity if equity else 0.0
    out: dict[str, Any] = {"tier": tier, "weeks": n, "cum_return": cum, "cum_pnl_usdt": cum * equity}
    if stopped:
        return {**out, "verdict": STOPPED, "criteria": {}}
    if tier == 0:
        done = executions if executions is not None else (n + 1 if n else 0)
        criteria = {"rebalances": done >= TIER0_REBALANCES, "operations": runs_failed == 0}
        return {**out, "executions": done, "criteria": criteria,
                "verdict": PROMOTABLE if all(criteria.values()) else OBSERVING}
    if expectation and below_floor(cum, n, expectation):
        return {**out, "verdict": DEMOTE, "criteria": {"returns": False},
                "floor": _band(expectation, n, FLOOR_SIGMAS)}
    need = MIN_WEEKS.get(tier, 0)
    criteria = {"weeks": n >= need, "operations": runs_failed == 0,
                "cost": cost_ok(cost, assumed_round_trip_bps=assumed_round_trip_bps) is True,
                "returns": bool(expectation) and returns_ok(tier, cum, n, expectation)}
    return {**out, "criteria": criteria, "weeks_to_go": max(0, need - n), "cost": cost,
            "verdict": PROMOTABLE if all(criteria.values()) else OBSERVING}
