"""Comparison inputs for persisted exploratory results. No re-simulation or account I/O."""
from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date, datetime, timezone
from typing import Any

from sigforge.layer7_evolution.research.pbo import PBOError
from sigforge.layer7_evolution.research.validation_diagnostics import daily_net_returns

_DAY = 86_400_000


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise PBOError("INVALID_NUMERIC_INPUT")
    return float(value)


def _day(value: str) -> int:
    """Date labels denote UTC midnight. Intraday timestamps must explicitly carry a zone."""
    if len(value) == 10:
        day = date.fromisoformat(value)
    else:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise PBOError("AMBIGUOUS_TIMEZONE")
        utc = stamp.astimezone(timezone.utc)
        if utc.hour or utc.minute or utc.second or utc.microsecond:
            raise PBOError("NOT_UTC_DAY_BOUNDARY")
        day = utc.date()
    return (day - date(1970, 1, 1)).days


def _contract(result: Mapping[str, Any]) -> tuple[str, int, tuple[Any, ...]]:
    """Engine versions bind the native fill clock and net-return convention."""
    kind = result["kind"]
    spec = result["spec"]
    if not isinstance(spec, Mapping):
        raise PBOError("MISSING_SPEC")
    engine = spec.get("engine")
    if kind == "strategy_spec" and engine == "weekly_backtest/1":
        identity = (spec["universe"], spec["data_family"], spec.get("symbols", []),
                    spec["rule"]["kind"], spec.get("signal") or {})
        shape, step, cost = "weeks", 7 * _DAY, spec["cost_bps_per_side"]
    elif kind == "model_experiment" and spec.get("protocol") == "ml_factor_walk_forward/1":
        identity = (spec["universe"], spec["model"]["family"], spec["book"]["rule"]["kind"],
                    spec["walk_forward"])
        shape, step, cost = "weeks", 7 * _DAY, spec["book"]["cost_bps_per_side"]
    elif kind == "intraday_spec" and engine == "intraday_backtest/1":
        equity = _number(result["summary"]["initial_equity"])
        if equity <= 0 or equity != _number(spec["risk"]["initial_equity"]):
            raise PBOError("INVALID_INITIAL_EQUITY")
        if (not spec["symbol"] or not spec["strategy_id"] or not spec["bar_source"]
                or type(spec["exec_timeframe_minutes"]) is not int or spec["exec_timeframe_minutes"] <= 0):
            raise PBOError("UNKNOWN_INTRADAY_IDENTITY")
        if not isinstance(spec["instrument"], dict) or not spec["instrument"]:
            raise PBOError("UNKNOWN_INSTRUMENT_COST")
        identity = (spec["symbol"], spec["strategy_id"], spec["exec_timeframe_minutes"],
                    spec["bar_source"], spec.get("research_clock", "default"),
                    result.get("strategy_version", ""), result.get("data_version", ""),
                    spec["instrument"], spec["risk"], result["summary"].get("annualization_days", 365))
        return "daily_pnl", _DAY, (kind, engine, *identity)
    elif kind in ("stat_arb_pair", "stat_arb_portfolio"):
        if kind == "stat_arb_pair" and engine == "stat_arb_pairs/1":
            funding = result.get("funding_diagnostics", {})
            schedule = funding.get("schedule_rates_sha256")
            if funding.get("funding_interval_source") == "explicit_schedule":
                if (spec["funding_modeled"] is not True or not isinstance(schedule, str)
                        or len(schedule) != 64 or any(c not in "0123456789abcdef" for c in schedule)):
                    raise PBOError("UNVERIFIED_SETTLEMENT_SCHEDULE")
            elif schedule is not None:
                raise PBOError("AMBIGUOUS_SETTLEMENT_SCHEDULE")
            identity = (spec["symbol_y"], spec["symbol_x"], schedule or "unscheduled")
        elif (kind == "stat_arb_portfolio" and engine == "stat_arb_portfolio/1"
              and result["mode"] == spec["mode"] == "rolling_walk_forward"):
            if result.get("selection_policy") != "training_only/2":
                raise PBOError("UNVERIFIED_SELECTION_POLICY")
            identity = (result["symbols_universe"], spec["mode"], spec["train_window"], spec["test_window"])
        else:
            raise PBOError("UNSUPPORTED_PERIOD_CONTRACT")
        if type(spec["funding_modeled"]) is not bool:
            raise PBOError("UNKNOWN_FUNDING_POLICY")
        identity += (spec["funding_modeled"],)
        shape, cost = "periods", spec["cost_bps_per_side"]
        step = _number(spec["bar_hours"]) * 3_600_000
        if step <= 0 or not step.is_integer():
            raise PBOError("INVALID_BAR_DURATION")
        step = int(step)
    else:
        raise PBOError("UNKNOWN_RETURN_CONTRACT")
    if any(field is None or field == "" for field in identity):
        raise PBOError("UNKNOWN_COMPARISON_FAMILY")
    if _number(cost) < 0:
        raise PBOError("INVALID_COST")
    return shape, step, (kind, engine or spec["protocol"], cost, *identity)


def comparison_series(result: Mapping[str, Any]) -> tuple[tuple[Any, ...], dict[int, float]]:
    """Build chronological returns on the original path before intersecting windows."""
    if result["stat_kind"] != "EXPLORATORY" or result.get("authorizes_orders", False) is not False:
        raise PBOError("NON_EXPLORATORY_RECORD")
    shape, step, contract = _contract(result)
    if [k for k in ("weeks", "daily_pnl", "periods") if k in result] != [shape]:
        raise PBOError("AMBIGUOUS_RETURN_SERIES")
    rows = result[shape]
    summary = result.get("summary", {})
    if shape in ("weeks", "periods") and shape in summary and summary[shape] != len(rows):
        raise PBOError("SUMMARY_LENGTH_MISMATCH")
    if shape == "daily_pnl":
        spec = result["spec"]
        actual = result.get("config_snapshot", {})
        for field in ("symbol", "strategy_id", "engine", "exec_timeframe_minutes", "risk", "instrument",
                      "params", "research_clock", "bar_source"):
            if field in actual and actual[field] != spec.get(field):
                raise PBOError("EFFECTIVE_SPEC_MISMATCH")
        if actual.get("spec_sha256", result["spec_sha256"]) != result["spec_sha256"]:
            raise PBOError("SNAPSHOT_HASH_MISMATCH")
        for output, key in (("symbol", "symbol"), ("timeframe_minutes", "exec_timeframe_minutes")):
            if output in result and result[output] != spec[key]:
                raise PBOError("REPORTED_CLOCK_OR_SYMBOL_MISMATCH")
    if not isinstance(rows, list) or not rows:
        raise PBOError("EMPTY_RETURN_SERIES")
    daily = daily_net_returns(rows, result["summary"]["initial_equity"]) if shape == "daily_pnl" else None
    series: dict[int, float] = {}
    previous = None
    for index, row in enumerate(rows):
        if shape == "periods":
            start, end = row["ts_ms"], row["next_ts_ms"]
            if type(start) is not int or type(end) is not int or end - start != step:
                raise PBOError("INVALID_PERIOD_INTERVAL")
        else:
            day = _day(row["day" if shape == "weeks" else "date"])
            if shape == "weeks" and (day + 3) % 7 != 0:
                raise PBOError("INVALID_WEEK_ANCHOR")
            if "utc_day" in row and (type(row["utc_day"]) is not int or row["utc_day"] != day):
                raise PBOError("UTC_DAY_MISMATCH")
            start = day * _DAY
        if previous is not None and start != previous + step:
            raise PBOError("DUPLICATE_UNORDERED_OR_MISSING_PERIOD")
        previous = start
        series[start] = daily[index] if daily is not None else _number(row["net"])
    return (shape, step, contract), series

