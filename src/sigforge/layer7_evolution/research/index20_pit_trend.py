"""Point-in-time monthly index20 trend research. Exploration evidence only.

Membership is the stored ``index20`` month list from
``weekly_research_data.load_members``. A month that is not in that contract is a
data gap. It is not filled with the 2026-12 names. Weights and weekly returns
come from ``trend_weights``, ``weekly_backtest.run`` and ``funding_carry.book_period``.
This module does not reprice a week, rebuild the index, or write a simulation ledger.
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
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.research_input_manifest import file_sha256

UNIVERSE = "index20"
MEMBERSHIP = "MONTHLY_INDEX20_PIT"
LOOKBACKS = (28, 84)
MIN_COMPLETE_WEEKS = 26
DEFAULT_START = date(2024, 1, 1)
WINDOW_ANCHOR_MONTH = "2026-12"
RULE = {"kind": "trend_sign", "lookbacks_days": list(LOOKBACKS)}
_COMPLETE = "COMPLETE"
_FLAT_COST = "FLAT_COST"
_FLAT = "FLAT"
_INCOMPLETE = "INCOMPLETE_EXIT"
_DATA_GAP = "DATA_GAP"
_OK = "OK"
_ECONOMIC = frozenset({_COMPLETE, _FLAT_COST})


def last_monday_with_sunday_on_or_before(day: date) -> date:
    """Monday whose next Sunday is the last Sunday on or before ``day``."""
    sunday = day - timedelta(days=(day.weekday() - 6) % 7)
    return sunday - timedelta(days=6)


def research_identity(
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    members_by_month: Mapping[str, Sequence[str]],
    *,
    start: date,
    end: date,
    contract_fingerprint: str | None = None,
) -> dict[str, Any]:
    """The inputs that define this run, including each rebalance month's member list."""
    months = _rebalance_months(start, end)
    symbols = sorted({symbol for month in months for symbol in members_by_month.get(month, ())})
    return {
        "universe": UNIVERSE,
        "membership": MEMBERSHIP,
        "pit_universe": True,
        "rule": {"kind": "trend_sign", "lookbacks_days": list(LOOKBACKS)},
        "rebalance": "WEEKLY_MONDAY",
        "holding": "SUNDAY_CLOSE_TO_NEXT_SUNDAY_CLOSE",
        "weighting": "trend_weights",
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "contract_fingerprint": contract_fingerprint,
        "members_by_month": {month: [str(symbol) for symbol in members_by_month[month]]
                             for month in months if month in members_by_month},
        "missing_months": [month for month in months if month not in members_by_month],
        "closes": {
            symbol: sorted((day, float(price)) for day, price in closes.get(symbol, {}).items())
            for symbol in symbols
        },
        "funding": {
            symbol: sorted((int(ts), float(rate)) for ts, rate in funding.get(symbol, ()))
            for symbol in symbols
        },
    }


def inputs_sha256(
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    members_by_month: Mapping[str, Sequence[str]],
    *,
    start: date,
    end: date,
    contract_fingerprint: str | None = None,
) -> str:
    """Hash of the research identity. Monthly members are part of the hash."""
    raw = json.dumps(
        research_identity(
            closes, funding, members_by_month,
            start=start, end=end, contract_fingerprint=contract_fingerprint,
        ),
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def inputs_match(
    result: Mapping[str, Any],
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    members_by_month: Mapping[str, Sequence[str]],
) -> bool:
    """True when ``result`` was built from these closes, funding rows, and monthly members."""
    window = result.get("window") if isinstance(result.get("window"), Mapping) else {}
    try:
        start = date.fromisoformat(str(window.get("start")))
        end = date.fromisoformat(str(window.get("end")))
    except ValueError:
        return False
    fingerprint = result.get("contract_fingerprint")
    if fingerprint is not None:
        fingerprint = str(fingerprint)
    return result.get("inputs_sha256") == inputs_sha256(
        closes, funding, members_by_month,
        start=start, end=end, contract_fingerprint=fingerprint,
    )


def run_index20_pit_trend(
    closes: Mapping[str, Mapping[str, float]],
    funding: Mapping[str, Sequence[tuple[int, float]]],
    members_by_month: Mapping[str, Sequence[str]],
    *,
    start: date,
    end: date,
    sources: Mapping[str, Any] | None = None,
    contract_fingerprint: str | None = None,
) -> dict[str, Any]:
    """One monthly-membership trend run.

    ``economic_summary`` includes ``COMPLETE`` and ``FLAT_COST`` weeks. The 26-week
    gate counts ``COMPLETE`` weeks only. ``data_quality`` is stored separately, so a
    data-gap week that flattens an open book is still one economic net.
    """
    if end < start:
        raise ValueError("end is before start")
    _require_members(members_by_month, start, end)
    if not _any_member_closes(closes, members_by_month, start, end):
        raise ValueError("none of the monthly members have closes")
    periods = wb.run(
        RULE,
        members_by_month=members_by_month,
        closes_by_symbol=closes,
        funding=funding,
        start=start,
        end=end,
        cost_bps_per_side=wb.COST_BPS_PER_SIDE,
    )
    weeks = [_annotate(period, closes, members_by_month) for period in periods]
    economic = [row for row in weeks if row["economic_status"] in _ECONOMIC]
    summary = wb.summarize(economic)
    complete_n = sum(1 for row in weeks if row["economic_status"] == _COMPLETE)
    identity = research_identity(
        closes, funding, members_by_month,
        start=start, end=end, contract_fingerprint=contract_fingerprint,
    )
    return {
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "universe": UNIVERSE,
        "membership": MEMBERSHIP,
        "pit_universe": True,
        "rule": {"kind": "trend_sign", "lookbacks_days": list(LOOKBACKS)},
        "rebalance": "WEEKLY_MONDAY",
        "holding": "SUNDAY_CLOSE_TO_NEXT_SUNDAY_CLOSE",
        "weighting": "trend_weights",
        "cost_bps_per_side": wb.COST_BPS_PER_SIDE,
        "run_status": "OK" if complete_n >= MIN_COMPLETE_WEEKS else "INSUFFICIENT_COMPLETE_WEEKS",
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "contract_fingerprint": contract_fingerprint,
        "inputs_sha256": inputs_sha256(
            closes, funding, members_by_month,
            start=start, end=end, contract_fingerprint=contract_fingerprint,
        ),
        "sources": dict(sources or {}),
        "members_by_month": identity["members_by_month"],
        "missing_months": identity["missing_months"],
        "counts": _counts(weeks),
        "economic_summary": summary,
        "weeks": weeks,
    }


def run_from_data_dir(data_dir: Path | str, *, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Run the stored monthly index on the local research stores.

    The 2026-12 names are used only to choose the same coverage end as the fixed-basket
    comparison. They are not copied into earlier months.
    """
    data_dir = Path(data_dir)
    contract_path = data_dir / "universe" / "binance_index20_v1.json"
    daily_path = data_dir / "research" / "universe100" / "perp_daily.db"
    funding_path = data_dir / "research" / "universe100" / "derivatives.db"
    members = wrd.load_members(data_dir, "index20")
    contract = load_index_contract(contract_path)
    _require_contract_agreement(contract, members)
    closes = wrd.load_closes(data_dir)
    funding = wrd.load_funding(data_dir)
    if end is None:
        end = _coverage_end(closes, members)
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
        "window_anchor_month": WINDOW_ANCHOR_MONTH,
        "window_anchor_role": "coverage_end_only",
    }
    return run_index20_pit_trend(
        closes, funding, members,
        start=start, end=end, sources=sources, contract_fingerprint=contract.fingerprint,
    )


def write_result(result: Mapping[str, Any], path: Path | str) -> None:
    """Atomically write one research result. This is not a simulation ledger."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)


def _coverage_end(closes: Mapping[str, Mapping[str, float]], members: Mapping[str, Sequence[str]]) -> date:
    anchor = list(members.get(WINDOW_ANCHOR_MONTH) or [])
    if not anchor:
        raise ValueError(f"index contract has no {WINDOW_ANCHOR_MONTH} month to anchor the comparison window")
    days = [date.fromisoformat(day) for symbol in anchor for day in closes.get(symbol, {})]
    if not days:
        raise ValueError("window anchor symbols have no daily closes")
    return last_monday_with_sunday_on_or_before(max(days))


def _require_contract_agreement(contract: Any, members: Mapping[str, Sequence[str]]) -> None:
    if WINDOW_ANCHOR_MONTH not in contract.months:
        raise ValueError(f"index contract has no {WINDOW_ANCHOR_MONTH} month")
    for month, view in contract.months.items():
        mapped = [contract.perp_symbol(symbol) for symbol in view.members]
        if members.get(month) != mapped:
            raise ValueError(f"monthly members disagree with the index contract at {month}")
        if len(mapped) != len(set(mapped)):
            raise ValueError(f"duplicate members in {month}")


def _require_members(members_by_month: Mapping[str, Sequence[str]], start: date, end: date) -> None:
    months = _rebalance_months(start, end)
    if not months:
        raise ValueError("no Monday in the window")
    if not any(month in members_by_month for month in months):
        raise ValueError("no index20 monthly members in the window")
    for month in months:
        names = members_by_month.get(month)
        if names is not None and len(list(names)) != len(set(names)):
            raise ValueError(f"duplicate members in {month}")


def _any_member_closes(
    closes: Mapping[str, Mapping[str, float]],
    members_by_month: Mapping[str, Sequence[str]],
    start: date,
    end: date,
) -> bool:
    for month in _rebalance_months(start, end):
        for symbol in members_by_month.get(month, ()):
            if closes.get(symbol):
                return True
    return False


def _rebalance_months(start: date, end: date) -> list[str]:
    return sorted({day.strftime("%Y-%m") for day in tf._mondays(start, end)})


def _counts(weeks: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    return {
        "weeks": len(weeks),
        "complete": sum(1 for row in weeks if row["economic_status"] == _COMPLETE),
        "flat_cost": sum(1 for row in weeks if row["economic_status"] == _FLAT_COST),
        "flat": sum(1 for row in weeks if row["economic_status"] == _FLAT),
        "incomplete_exit": sum(1 for row in weeks if row["economic_status"] == _INCOMPLETE),
        "data_gap": sum(1 for row in weeks if row["data_quality"] == _DATA_GAP),
        "economic": sum(1 for row in weeks if row["economic_status"] in _ECONOMIC),
    }


def _annotate(
    period: Mapping[str, Any],
    closes: Mapping[str, Mapping[str, float]],
    members_by_month: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    day = date.fromisoformat(str(period["day"]))
    sunday = day + timedelta(days=6)
    weights = dict(period.get("weights") or {})
    month = day.strftime("%Y-%m")
    listed = list(members_by_month.get(month, ()))
    if day.weekday() != 0:
        economic = "INVALID_REBALANCE"
    elif weights:
        missing_sunday = any(
            float(closes.get(symbol, {}).get(sunday.isoformat()) or 0) <= 0 for symbol in weights
        )
        economic = _INCOMPLETE if missing_sunday else _COMPLETE
    else:
        cost = float(period.get("cost") or 0)
        turnover = float(period.get("turnover") or 0)
        economic = _FLAT_COST if cost != 0 or turnover != 0 else _FLAT
    return {
        **dict(period),
        "weights": weights,
        "economic_status": economic,
        "data_quality": _data_quality(month, listed, month in members_by_month, closes),
        "exit_day": sunday.isoformat(),
        "rebalance_weekday": "MONDAY" if day.weekday() == 0 else "OTHER",
        "member_month": month,
        "month_members": listed,
    }


def _data_quality(
    month: str,
    listed: Sequence[str],
    month_known: bool,
    closes: Mapping[str, Mapping[str, float]],
) -> str:
    del month
    if not month_known:
        return _DATA_GAP
    if listed and all(not closes.get(symbol) for symbol in listed):
        return _DATA_GAP
    return _OK
