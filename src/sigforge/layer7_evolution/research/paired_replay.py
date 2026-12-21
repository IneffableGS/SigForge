"""Common-clock adapter for four CS-MAPT arms using the strict event account."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np

from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.contracts.funding_semantics import FundingIndex

from .cross_sectional_momentum import Holding
from .market_snapshot import ContractState, MarketHistory
from .paired_execution_adapter import (
    FeeInterval,
    MarginInterval,
    RuleInterval,
    TimeVaryingEventAccount,
    compute_pair_primary_statistics,
)
from .paired_momentum import CASES, prepare_pair_decision
from .shared_capital_portfolio import AssetBarPanel, SharedPortfolioSpec
from .shared_events import SharedExecution, _EventAccount


def _queue(account: _EventAccount, bar: int, clock: int, orders) -> None:
    if not orders:
        return
    fill = bar + 1 + account.x.delay_bars
    if fill >= len(account.ts):
        raise ValueError("PAIR_EXECUTION_AFTER_CUTOFF")
    if fill in account.decision_clock or len({o.symbol for o in orders}) != len(orders):
        raise ValueError("PAIR_DUPLICATE_BATCH")
    account.decision_clock[fill] = (bar, clock)
    for order in orders:
        if order.decision_ms != clock or order.symbol not in account.symbols:
            raise ValueError("PAIR_WRONG_DECISION_OR_SYMBOL")
        account.by_open[fill][order.symbol] = order.terms
        account.signals[order.symbol][bar] = order.weight


def _receipt(account: _EventAccount, equity: list[dict]) -> dict:
    if account.positions:
        raise ValueError("PAIR_TERMINAL_POSITION_OPEN")
    fees = math.fsum(f["fee_usdt"] for f in account.fills)
    slip = math.fsum(f["slippage_usdt"] for f in account.fills)
    funding = math.fsum(f["cashflow_usdt"] for f in account.funding)
    gross = -math.fsum(f["filled_qty"] * f["point_value"] * f["fill_price"] for f in account.fills)
    cash_delta = account.cash - account.spec.initial_equity
    if not math.isclose(gross - fees + funding, cash_delta, abs_tol=1e-7, rel_tol=1e-9):
        raise ValueError("PAIR_LEDGER_RECONCILIATION")
    attribution = {}
    for symbol in account.symbols:
        fills = [f for f in account.fills if f["symbol"] == symbol]
        events = [f for f in account.funding if f["symbol"] == symbol]
        fee = math.fsum(f["fee_usdt"] for f in fills)
        received = math.fsum(f["cashflow_usdt"] for f in events)
        pnl = math.fsum(f["realized_pnl_usdt"] for f in fills)
        attribution[symbol] = {"gross_pnl": pnl, "fees": fee, "funding": received,
                               "net_pnl": pnl - fee + received}
    if not math.isclose(math.fsum(x["net_pnl"] for x in attribution.values()), cash_delta,
                        abs_tol=1e-7, rel_tol=1e-9):
        raise ValueError("PAIR_ATTRIBUTION_RECONCILIATION")
    return {"orders": account.orders, "fills": account.fills, "funding_events": account.funding,
            "attribution": attribution,
            "daily_equity": equity, "gross_pnl": gross, "fees": fees, "slippage": slip,
            "funding": funding, "net_pnl": cash_delta, "net_pnl_double_variable_cost": cash_delta-fees-slip}


def replay_segment(
    ts: np.ndarray, panels: Mapping[str, AssetBarPanel], histories: Mapping[str, MarketHistory],
    states: Sequence[ContractState], rosters: Mapping[int, Sequence[str]], spec: SharedPortfolioSpec,
    execution: SharedExecution, precision: Mapping, rates: Mapping[str, FundingIndex],
    calendar: Mapping[str, Sequence[int]], *, start: int, end: int, final_open: int,
    rule_schedules: Mapping[str, Sequence[RuleInterval]] | None = None,
    fee_schedules: Mapping[str, Sequence[FeeInterval]] | None = None,
    margin_schedules: Mapping[str, Sequence[MarginInterval]] | None = None,
    include_primary_statistics: bool = False,
) -> dict:
    """Stream the four independent accounts together; only daily snapshots are retained.

    The first three priced minutes are capacity context, with zero inherited positions.
    Inputs, time coverage and qualifications are verified by the calling research job.
    """
    if (start % DAY_MS or end % DAY_MS or start >= end or not start < final_open < end
            or spec.vol_window != 3 or spec.liquidate_at_end or spec.bar_hours != 1/60
            or execution.book != "CS" or execution.terms
            or not np.array_equal(ts, np.arange(start-3*MINUTE_MS, end, MINUTE_MS, dtype=np.int64))):
        raise ValueError("PAIR_SEGMENT_CLOCK_OR_ACCOUNT")
    clocks = set(range(start + MINUTE_MS, end, DAY_MS))
    if set(rosters) != clocks:
        raise ValueError("PAIR_INCOMPLETE_DECISION_ROSTER")
    books = {}
    journal = {}
    equity = {}
    use_tv = bool(rule_schedules or fee_schedules or margin_schedules)
    for case in CASES:
        delay = int(case[-1])
        signals = {s: np.zeros(len(ts)) for s in spec.symbols}
        if use_tv:
            books[case] = TimeVaryingEventAccount(
                replace(execution, delay_bars=delay), spec, ts, MINUTE_MS,
                panels, signals, precision, rates, calendar,
                rule_schedules=rule_schedules,
                fee_schedules=fee_schedules,
                margin_schedules=margin_schedules,
            )
        else:
            books[case] = _EventAccount(replace(execution, delay_bars=delay), spec, ts, MINUTE_MS,
                                        panels, signals, precision, rates, calendar)
        equity[case] = [{"ts_ms": start, "equity": spec.initial_equity, "equity_2x": spec.initial_equity,
                         "gross_exposure": 0.0, "net_exposure": 0.0, "planned_loss_usdt": 0.0}]
    for bar in range(3, len(ts)):
        clock = int(ts[bar]) + MINUTE_MS
        for case, account in books.items():
            period = account.step(bar)
            if clock % DAY_MS == 0:
                equity[case].append({k: period[k] for k in (
                    "ts_ms", "equity", "gross_exposure", "net_exposure", "planned_loss_usdt", "risk_halt",
                )} | {"equity_2x": period["equity"] - account.cost})
        if clock not in clocks:
            continue
        holdings = {case: {s: Holding(1 if p.qty > 0 else -1, p.opened)
                           for s, p in account.positions.items()} for case, account in books.items()}
        decision = prepare_pair_decision(histories, states, members=rosters[clock], decision_ms=clock,
                                         final_open_decision_ms=final_open, holdings=holdings)
        journal[clock] = {"snapshot_sha256": decision.common_snapshot_sha256, "symbols": decision.symbols,
                          "roster": tuple(rosters[clock]),
                          "weights": {case: {o.symbol: o.weight for o in orders}
                                      for case, orders in decision.instructions.items()}}
        for case, account in books.items():
            _queue(account, bar, clock, decision.instructions[case])
    arms = {case: _receipt(account, equity[case]) for case, account in books.items()}
    contrasts = {}
    for delay in (1, 2):
        left, right = arms[f"A00-LO-D{delay}"], arms[f"A02-LS-D{delay}"]
        contrasts[str(delay)] = {k: right[k] - left[k] for k in
                                 ("net_pnl", "net_pnl_double_variable_cost", "fees", "funding")}
    out = {"journal": journal, "arms": arms, "contrasts": contrasts, "authorizes_orders": False}
    if include_primary_statistics:
        out["primary_statistics"] = compute_pair_primary_statistics(out, start_ms=start, end_ms=end)
    return out
