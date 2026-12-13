"""Reconcile independent funded sleeves from completed intraday job reports."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from math import fsum
from typing import Any

from sigforge.application.research_authoring import spec_sha256
from sigforge.application.research_comparison import comparison_series
from sigforge.layer7_evolution.research.validation_diagnostics import daily_net_returns


def synchronized_cash(
    results: Sequence[Mapping[str, Any]], *, expected_specs: Mapping[str, str],
) -> dict[str, Any]:
    """Add realized USD cash, without rebalancing or imputing missing markets.

    Caller supplies the complete preselected symbol -> canonical spec digest map.
    Each account starts with its own full risk capital. No pooled margin or MTM.
    """
    if len(expected_specs) < 2 or len(results) != len(expected_specs):
        raise ValueError("INCOMPLETE_BOOK")
    accounts = {}
    capital = {}
    ids = set()
    dates = None
    for result in results:
        spec = result["spec"]
        symbol = spec["symbol"]
        if (result["kind"] != "intraday_spec" or spec.get("research_clock") is not None
                or spec["strategy_id"] != "configurable_ta_rule" or spec["params"]["signal_kind"] != "dual_tsmom"):
            raise ValueError("UNSUPPORTED_CASH_CLOCK")
        if (symbol in accounts or not result["record_id"] or result["record_id"] in ids
                or expected_specs.get(symbol) != result["spec_sha256"]
                or spec_sha256(spec) != result["spec_sha256"]):
            raise ValueError("UNEXPECTED_SLEEVE")
        ids.add(result["record_id"])
        comparison_series(result)  # validates account returns, UTC order, effective spec and exploratory status
        rows = result["daily_pnl"]
        days = tuple(row["date"] for row in rows)
        count = (date.fromisoformat(spec["end"]) - date.fromisoformat(spec["start"])).days + 1
        tf = spec["exec_timeframe_minutes"]
        if (days[0] != spec["start"] or days[-1] != spec["end"] or len(days) != count
                or tf not in (5, 15, 60, 240) or result["bars"] != count * (1440 // tf)
                or (dates is not None and dates != days)):
            raise ValueError("UNALIGNED_SESSION")
        dates = days
        summary = result["summary"]
        capital[symbol] = summary["initial_equity"]
        accounts[symbol] = [r["net_pnl"] for r in rows]
        # The engine rounds each daily P&L to four decimals and final cash to cents.
        total = fsum(accounts[symbol])
        cash = capital[symbol] + total
        if not (abs(total - summary["total_net_pnl"]) <= (count + 1) * .00005 + 1e-9
                and abs(cash - summary["ending_equity"]) <= count * .00005 + .005 + 1e-9
                and cash > 0):
            raise ValueError("UNRECONCILED_CASH")
    initial = fsum(capital.values())
    daily = []
    for i, day in enumerate(dates or ()):
        pnl = {s: path[i] for s, path in accounts.items()}
        daily.append({"date": day, "by_symbol": pnl, "net_pnl": fsum(pnl.values())})
    return {
        "stat_kind": "EXPLORATORY", "authorizes_orders": False, "basis": "REALIZED_SEPARATE_ACCOUNTS",
        "specs": dict(expected_specs), "starting_cash": capital, "initial_equity": initial,
        "ending_equity": initial + fsum(d["net_pnl"] for d in daily),
        "daily_pnl": daily, "returns": daily_net_returns(daily, initial),
    }
