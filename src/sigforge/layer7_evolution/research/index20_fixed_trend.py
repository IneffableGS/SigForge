"""Fixed December 2026 index20 trend research. Exploration evidence only.

The basket is the 20 perpetual symbols in the 2026-12 index contract, held as a
fixed list for the whole window. It is not ``u100`` and it is not every name
that has ever been in the index. Weights and weekly returns come from
``trend_weights``, ``weekly_backtest.run`` and ``funding_carry.book_period``.
This module does not reprice a week and does not write a simulation ledger.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.research_input_manifest import file_sha256

UNIVERSE = "index20"
SNAPSHOT_MONTH = "2026-12"
MEMBERSHIP = "FIXED_2026_12_PERP_MEMBERS"
LOOKBACKS = (28, 84)
MIN_COMPLETE_WEEKS = 26
DEFAULT_START = date(2024, 1, 1)
BASKET = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "ZECUSDT",
    "XRPUSDT",
    "NEARUSDT",
    "BNBUSDT",
    "UNIUSDT",
    "DOGEUSDT",
    "SUIUSDT",
    "ENAUSDT",
    "1000PEPEUSDT",
    "TRXUSDT",
    "WLDUSDT",
    "ADAUSDT",
    "LINKUSDT",
    "TAOUSDT",
    "PUMPUSDT",
    "LTCUSDT",
    "AAVEUSDT",
)
RULE = {"kind": "trend_sign", "lookbacks_days": list(LOOKBACKS)}
_COMPLETE = "COMPLETE"
_INCOMPLETE = "INCOMPLETE_EXIT"
_FLAT = "NO_POSITION"


def last_monday_with_sunday_on_or_before(day: date) -> date:
    """Monday whose next Sunday is the last Sunday on or before ``day``."""
    sunday = day - timedelta(days=(day.weekday() - 6) % 7)
    return sunday - timedelta(days=6)


def inputs_sha256(
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    *,
    start: date,
    end: date,
) -> str:
    """Hash of the basket, the cost, and the close and funding rows this run can read."""
    body = {
        "basket": list(BASKET),
        "lookbacks_days": list(LOOKBACKS),
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "closes": {
            symbol: sorted((day, float(price)) for day, price in closes.get(symbol, {}).items())
            for symbol in BASKET
        },
        "funding": {
            symbol: sorted((int(ts), float(rate)) for ts, rate in funding.get(symbol, ()))
            for symbol in BASKET
        },
    }
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def inputs_match(
    result: Mapping[str, Any],
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
) -> bool:
    """True when ``result`` was built from these closes and funding rows."""
    window = result.get("window") if isinstance(result.get("window"), Mapping) else {}
    try:
        start = date.fromisoformat(str(window.get("start")))
        end = date.fromisoformat(str(window.get("end")))
    except ValueError:
        return False
    return result.get("inputs_sha256") == inputs_sha256(closes, funding, start=start, end=end)


def run_index20_fixed_trend(
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    *,
    start: date,
    end: date,
    sources: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One fixed-basket trend run. Incomplete Sunday exits stay marked and out of the summary."""
    if end < start:
        raise ValueError("end is before start")
    if not any(closes.get(symbol) for symbol in BASKET):
        raise ValueError("none of the fixed basket symbols have closes")
    months = _months(start, end)
    members = {month: list(BASKET) for month in months}
    periods = wb.run(
        RULE,
        members_by_month=members,
        closes_by_symbol=closes,
        funding=funding,
        start=start,
        end=end,
        cost_bps_per_side=wb.COST_BPS_PER_SIDE,
    )
    weeks = [_annotate(period, closes) for period in periods]
    complete = [row for row in weeks if row["exit_status"] == _COMPLETE]
    summary = wb.summarize(complete)
    complete_n = int(summary.get("weeks") or 0)
    return {
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "universe": UNIVERSE,
        "membership": MEMBERSHIP,
        "snapshot_month": SNAPSHOT_MONTH,
        "members": list(BASKET),
        "pit_universe": False,
        "rule": {"kind": "trend_sign", "lookbacks_days": list(LOOKBACKS)},
        "rebalance": "WEEKLY_MONDAY",
        "holding": "SUNDAY_CLOSE_TO_NEXT_SUNDAY_CLOSE",
        "weighting": "trend_weights",
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE,
        "run_status": "OK" if complete_n >= MIN_COMPLETE_WEEKS else "INSUFFICIENT_COMPLETE_WEEKS",
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "inputs_sha256": inputs_sha256(closes, funding, start=start, end=end),
        "sources": dict(sources or {}),
        "counts": {
            "weeks": len(weeks),
            "complete": sum(1 for row in weeks if row["exit_status"] == _COMPLETE),
            "incomplete_exit": sum(1 for row in weeks if row["exit_status"] == _INCOMPLETE),
            "no_position": sum(1 for row in weeks if row["exit_status"] == _FLAT),
        },
        "summary": summary,
        "weeks": weeks,
    }


def run_from_data_dir(data_dir: Path | str, *, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Run the fixed basket on the local research stores. Raises when the 2026-12 contract differs."""
    data_dir = Path(data_dir)
    contract_path = data_dir / "universe" / "binance_index20_v1.json"
    daily_path = data_dir / "research" / "universe100" / "perp_daily.db"
    funding_path = data_dir / "research" / "universe100" / "derivatives.db"
    contract = load_index_contract(contract_path)
    _require_snapshot(contract)
    closes = wrd.load_closes(data_dir)
    funding = wrd.load_funding(data_dir)
    if end is None:
        days = [date.fromisoformat(day) for symbol in BASKET for day in closes.get(symbol, {})]
        if not days:
            raise ValueError("fixed basket has no daily closes")
        end = last_monday_with_sunday_on_or_before(max(days))
    if start is None:
        start = DEFAULT_START
    sources = {
        "daily_closes": "research/universe100/perp_daily.db",
        "funding": "research/universe100/derivatives.db",
        "index_contract": "universe/binance_index20_v1.json",
        "contract_fingerprint": contract.fingerprint,
        "contract_generated_at": contract.generated_at,
        "daily_closes_sha256": file_sha256(daily_path),
        "funding_sha256": file_sha256(funding_path),
        "index_contract_sha256": file_sha256(contract_path),
    }
    return run_index20_fixed_trend(closes, funding, start=start, end=end, sources=sources)


def write_result(result: Mapping[str, Any], path: Path | str) -> None:
    """Atomically write one research result. This is not a simulation ledger."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)


def _require_snapshot(contract: Any) -> None:
    month = contract.months.get(SNAPSHOT_MONTH)
    if month is None:
        raise ValueError(f"index contract has no {SNAPSHOT_MONTH} snapshot")
    mapped = [contract.perp_symbol(symbol) for symbol in month.members]
    if len(mapped) != len(BASKET) or set(mapped) != set(BASKET):
        raise ValueError(f"{SNAPSHOT_MONTH} perpetual members are not the fixed 20-name basket")


def _months(start: date, end: date) -> list[str]:
    months: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months


def _annotate(period: Mapping[str, Any], closes: Mapping[str, Mapping[str, float]]) -> dict[str, Any]:
    day = date.fromisoformat(str(period["day"]))
    sunday = day + timedelta(days=6)
    weights = dict(period.get("weights") or {})
    if day.weekday() != 0:
        status = "INVALID_REBALANCE"
    elif not weights:
        status = _FLAT
    elif any(float(closes.get(symbol, {}).get(sunday.isoformat()) or 0) <= 0 for symbol in weights):
        status = _INCOMPLETE
    else:
        status = _COMPLETE
    return {
        **dict(period),
        "weights": weights,
        "exit_status": status,
        "exit_day": sunday.isoformat(),
        "rebalance_weekday": "MONDAY" if day.weekday() == 0 else "OTHER",
    }
