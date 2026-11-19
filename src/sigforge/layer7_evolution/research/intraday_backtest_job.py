"""Run-once exploratory multi-timeframe intraday strategy spec checker and runner.

Mirrors ``weekly_backtest_job.py`` for intraday event/indicator strategies backed by ``minute_klines.db``
(or arbitrary ``OHLCVSeries`` in programmatic usage). Runs are strictly EXPLORATORY under Option-A accounting
and never emit formal evidence or alter locked studies.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.indicators.series import DAY_MS, OHLCVSeries, resample_ohlcv
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    InstrumentSpec,
    load_minute_klines_db,
    minute_klines_symbols,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_strategies import (
    STRATEGY_METADATA,
    build_strategy,
    normalize_strategy_params,
)
from sigforge.layer7_evolution.research.weekly_discovery import quarter_of

ENGINE = "intraday_backtest/1"
ALLOWED_EXEC_TIMEFRAMES = (1, 5, 15, 60)
DEFAULT_INSTRUMENT = {
    "tick_size": 0.01,
    "point_value": 1.0,
    "qty_step": 0.001,
    "min_qty": 0.001,
    "commission_per_unit": 0.0,
    "commission_bps": 4.0,
    "slippage_ticks": 1.0,
    "session_open_utc_minutes": None,
    "session_close_utc_minutes": None,
    "opening_avoidance_minutes": 0,
}
DEFAULT_RISK = {
    "initial_equity": 100_000.0,
    "risk_per_trade": 500.0,
    "risk_is_fraction": False,
    "max_daily_loss": 1_500.0,
    "daily_profit_target": None,
    "max_trades_per_day": 5,
    "max_total_position": 25.0,
    "slippage_limit_ticks": 8.0,
}


class SpecError(ValueError):
    """Validation failure on an intraday strategy spec; ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise SpecError("WINDOW", f"{what} must be a day YYYY-MM-DD") from exc


def _normalize_instrument(symbol: str, raw: Mapping[str, Any] | None) -> dict[str, Any]:
    data = dict(DEFAULT_INSTRUMENT)
    if raw:
        unknown = set(raw) - (set(DEFAULT_INSTRUMENT) | {"symbol"})
        if unknown:
            raise SpecError("INSTRUMENT", f"unknown instrument fields: {sorted(unknown)}")
        data.update(raw)
    data["symbol"] = symbol
    try:
        spec = InstrumentSpec(**data)
    except (TypeError, ValueError) as exc:
        raise SpecError("INSTRUMENT", str(exc)) from exc
    return {
        "symbol": spec.symbol,
        "tick_size": spec.tick_size,
        "point_value": spec.point_value,
        "qty_step": spec.qty_step,
        "min_qty": spec.min_qty,
        "commission_per_unit": spec.commission_per_unit,
        "commission_bps": spec.commission_bps,
        "slippage_ticks": spec.slippage_ticks,
        "session_open_utc_minutes": spec.session_open_utc_minutes,
        "session_close_utc_minutes": spec.session_close_utc_minutes,
        "opening_avoidance_minutes": spec.opening_avoidance_minutes,
    }


def _normalize_risk(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    data = dict(DEFAULT_RISK)
    if raw:
        unknown = set(raw) - set(DEFAULT_RISK)
        if unknown:
            raise SpecError("RISK", f"unknown risk fields: {sorted(unknown)}")
        data.update(raw)
    try:
        cfg = AccountRiskConfig(**data)
    except (TypeError, ValueError) as exc:
        raise SpecError("RISK", str(exc)) from exc
    return {
        "initial_equity": cfg.initial_equity,
        "risk_per_trade": cfg.risk_per_trade,
        "risk_is_fraction": cfg.risk_is_fraction,
        "max_daily_loss": cfg.max_daily_loss,
        "daily_profit_target": cfg.daily_profit_target,
        "max_trades_per_day": cfg.max_trades_per_day,
        "max_total_position": cfg.max_total_position,
        "slippage_limit_ticks": cfg.slippage_limit_ticks,
    }


def check_spec(
    payload: Mapping[str, Any],
    *,
    symbols_meta: Mapping[str, Mapping[str, Any]],
    today: date,
) -> dict[str, Any]:
    """Validate and canonicalize an exploratory intraday strategy spec without reading returns."""
    symbol = str(payload.get("symbol") or "").strip().upper()
    if not symbol or symbol not in symbols_meta:
        avail = ", ".join(sorted(symbols_meta)) or "(none)"
        raise SpecError("SYMBOL", f"symbol {symbol!r} is not in minute_klines.db; available: {avail}")

    strategy_id = str(payload.get("strategy_id") or "").strip()
    if strategy_id not in STRATEGY_METADATA:
        raise SpecError("STRATEGY", f"strategy_id must be one of {', '.join(STRATEGY_METADATA)}")

    exec_tf = int(payload.get("exec_timeframe_minutes") or 5)
    if exec_tf not in ALLOWED_EXEC_TIMEFRAMES:
        raise SpecError("TIMEFRAME", f"exec_timeframe_minutes must be one of {ALLOWED_EXEC_TIMEFRAMES}")

    start, end = _day(payload.get("start"), "start"), _day(payload.get("end"), "end")
    meta = symbols_meta[symbol]
    sym_start = date.fromisoformat(str(meta["start"]))
    sym_end = min(date.fromisoformat(str(meta["end"])), today - timedelta(days=1))
    if start < sym_start:
        raise SpecError("WINDOW", f"start {start.isoformat()} is before {symbol} coverage start {sym_start.isoformat()}")
    if end > sym_end:
        raise SpecError("WINDOW", f"end {end.isoformat()} is after {sym_end.isoformat()}")
    if (end - start).days < 1:
        raise SpecError("WINDOW", "window must span at least 2 days (start < end)")

    raw_params = dict(payload.get("params") if isinstance(payload.get("params"), Mapping) else {})
    raw_params["exec_timeframe_minutes"] = exec_tf
    try:
        params = normalize_strategy_params(strategy_id, raw_params)
    except (TypeError, ValueError) as exc:
        raise SpecError("PARAMS", str(exc)) from exc
    if strategy_id == "divergence_reversal":
        div_tf = int(params.get("divergence_timeframe_minutes") or exec_tf)
        if div_tf < exec_tf:
            raise SpecError(
                "PARAMS",
                f"divergence_timeframe_minutes ({div_tf}m) cannot be shorter than exec_timeframe_minutes ({exec_tf}m)",
            )
    elif strategy_id == "configurable_ta_rule":
        htf_mode = str(params.get("htf_filter_mode") or "none")
        htf_tf = int(params.get("htf_timeframe_minutes") or exec_tf)
        if htf_mode != "none" and htf_tf < exec_tf:
            raise SpecError(
                "PARAMS",
                f"htf_timeframe_minutes ({htf_tf}m) cannot be shorter than exec_timeframe_minutes ({exec_tf}m)",
            )

    instrument = _normalize_instrument(symbol, payload.get("instrument") if isinstance(payload.get("instrument"), Mapping) else None)
    risk = _normalize_risk(payload.get("risk") if isinstance(payload.get("risk"), Mapping) else None)

    return {
        "engine": ENGINE,
        "symbol": symbol,
        "strategy_id": strategy_id,
        "exec_timeframe_minutes": exec_tf,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "params": params,
        "instrument": instrument,
        "risk": risk,
    }


def _date_bounds_ms(start_day: str, end_day: str) -> tuple[int, int]:
    s = datetime.fromisoformat(start_day).replace(tzinfo=timezone.utc)
    e = datetime.fromisoformat(end_day).replace(tzinfo=timezone.utc)
    start_ms = int(s.timestamp() * 1000)
    end_ms = int(e.timestamp() * 1000) + DAY_MS - 1
    return start_ms, end_ms


def coverage_check(data_dir: Path | str, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    """Count available 1m bars in the chosen window (reads timestamps only, never returns)."""
    symbols_meta = minute_klines_symbols(data_dir)
    sym = spec.get("symbol")
    if sym not in symbols_meta:
        return None
    start_ms, end_ms = _date_bounds_ms(spec["start"], spec["end"])
    series = load_minute_klines_db(data_dir, str(sym), start_ts=start_ms, end_ts=end_ms)
    tf = int(spec.get("exec_timeframe_minutes") or 5)
    return {
        "bars_1m": len(series),
        "exec_bars_est": len(series) // tf,
        "days": (date.fromisoformat(spec["end"]) - date.fromisoformat(spec["start"])).days + 1,
    }


def run_spec(
    data_dir: Path | str,
    record_id: str,
    name: str,
    spec: Mapping[str, Any],
    spec_sha256: str,
    *,
    now: datetime | None = None,
    series_override: OHLCVSeries | None = None,
) -> tuple[dict[str, Any], list[ExplorationRecord], list[dict[str, Any]]]:
    """Execute an exploratory intraday strategy spec and produce result, Option-A ledger record, and trade rows."""
    now = now or datetime.now(timezone.utc)
    if spec.get("engine") != ENGINE:
        raise SpecError("ENGINE", f"spec engine {spec.get('engine')!r} is not {ENGINE}")

    start_ms, end_ms = _date_bounds_ms(spec["start"], spec["end"])
    if series_override is not None:
        raw_series = series_override
    else:
        raw_series = load_minute_klines_db(data_dir, str(spec["symbol"]), start_ts=start_ms, end_ts=end_ms)

    exec_tf = int(spec["exec_timeframe_minutes"])
    exec_series = raw_series if raw_series.timeframe_minutes == exec_tf else resample_ohlcv(raw_series, exec_tf)
    strategy = build_strategy(str(spec["strategy_id"]), spec.get("params"))
    instrument = InstrumentSpec(**spec["instrument"])
    risk_cfg = AccountRiskConfig(**spec["risk"])

    report = run_backtest(exec_series, strategy, instrument=instrument, risk_config=risk_cfg)
    trade_rows = [t.to_dict() for t in report.trades]
    summary = dict(report.summary)
    result = {
        "record_id": record_id,
        "kind": "intraday_spec",
        "name": name,
        "spec": dict(spec),
        "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(),
        "stat_kind": "EXPLORATORY",
        "symbol": report.symbol,
        "strategy_id": report.strategy_id,
        "timeframe_minutes": report.timeframe_minutes,
        "bars": report.bars,
        "summary": summary,
        "daily_pnl": list(report.daily_pnl),
        "equity_curve": list(report.equity_curve),
        "trades_preview": trade_rows[:50],
        "trades_count": len(trade_rows),
        "diagnostics": dict(report.diagnostics),
    }

    keys = (
        "trades",
        "win_rate",
        "profit_factor",
        "mean_r",
        "total_net_pnl",
        "total_return_pct",
        "max_drawdown_pct",
        "daily_sharpe",
    )
    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}",
        unit_id=record_id,
        utc_day=now.date().isoformat(),
        description=f"exploratory intraday backtest ({report.strategy_id}): {name}",
        outcome="RECORDED",
        parameters={
            "kind": "intraday_spec",
            "record_id": record_id,
            "spec_sha256": spec_sha256,
            "quarter": quarter_of(now.date()),
            "symbol": spec["symbol"],
            "strategy_id": spec["strategy_id"],
            "exec_timeframe_minutes": exec_tf,
            "start": spec["start"],
            "end": spec["end"],
        },
        exploratory_stat={"stat_kind": "EXPLORATORY", **{k: summary.get(k) for k in keys}},
    )
    return result, [record], trade_rows
